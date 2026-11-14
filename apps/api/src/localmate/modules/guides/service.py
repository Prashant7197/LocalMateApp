import json
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.guides.models import (
    AdminAuditLog,
    City,
    GuideCity,
    GuideProfile,
    GuideServiceArea,
    VerificationAuditLog,
    VerificationDocument,
    VerificationReview,
    VerificationState,
)
from localmate.modules.guides.provider import VerificationProvider
from localmate.modules.guides.schemas import CityCreate, GuideProfileUpdate, QueueItem
from localmate.modules.guides.storage import PrivateObjectStore
from localmate.modules.identity.models import Role, User, UserRole


class GuideWorkflowError(Exception):
    pass


def polygon_wkt(coordinates: list[list[list[float]]]) -> str:
    rings = []
    for ring in coordinates:
        rings.append(", ".join(f"{point[0]} {point[1]}" for point in ring))
    return f"POLYGON(({rings[0]}))"


class GuideService:
    def __init__(
        self,
        session: AsyncSession,
        store: PrivateObjectStore,
        provider: VerificationProvider,
    ) -> None:
        self.session = session
        self.store = store
        self.provider = provider

    async def profile_for_user(self, user_id: UUID, create: bool = False) -> GuideProfile | None:
        profile = cast(
            GuideProfile | None,
            await self.session.scalar(select(GuideProfile).where(GuideProfile.user_id == user_id)),
        )
        if not profile and create:
            now = datetime.now(UTC)
            profile = GuideProfile(user_id=user_id, created_at=now, updated_at=now)
            self.session.add(profile)
            await self.session.flush()
            roles = await self.session.scalars(select(UserRole).where(UserRole.user_id == user_id))
            if Role.GUIDE_APPLICANT not in {item.role for item in roles}:
                self.session.add(UserRole(user_id=user_id, role=Role.GUIDE_APPLICANT))
        return profile

    async def update_profile(self, user_id: UUID, data: GuideProfileUpdate) -> GuideProfile:
        profile = await self.profile_for_user(user_id, create=True)
        assert profile
        self._ensure_editable(profile)
        existing = set(
            await self.session.scalars(select(City.id).where(City.id.in_(data.city_ids)))
        )
        if existing != set(data.city_ids):
            raise GuideWorkflowError("One or more cities do not exist")
        profile.bio = data.bio
        profile.languages = json.dumps(data.languages)
        profile.specialities = json.dumps(data.specialities)
        profile.experience_years = data.experience_years
        profile.hourly_price = data.hourly_price
        profile.currency = data.currency
        profile.updated_at = datetime.now(UTC)
        await self.session.execute(delete(GuideCity).where(GuideCity.guide_id == profile.id))
        await self.session.execute(
            delete(GuideServiceArea).where(GuideServiceArea.guide_id == profile.id)
        )
        self.session.add_all(
            [GuideCity(guide_id=profile.id, city_id=city_id) for city_id in data.city_ids]
        )
        self.session.add_all(
            [
                GuideServiceArea(
                    guide_id=profile.id,
                    label=area.label,
                    boundary=WKTElement(polygon_wkt(area.coordinates), srid=4326),
                )
                for area in data.service_areas
            ]
        )
        await self.session.flush()
        return profile

    async def upload_profile_photo(
        self, user_id: UUID, content: bytes, content_type: str, extension: str
    ) -> GuideProfile:
        profile = await self.profile_for_user(user_id, create=True)
        assert profile
        self._ensure_editable(profile)
        if content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise GuideWorkflowError("Profile photo must be JPEG, PNG, or WebP")
        key = f"guide-photos/{user_id}/{uuid4()}.{extension.lower().strip('.')}"
        await self.store.put(key, content, content_type)
        old_key = profile.profile_photo_key
        profile.profile_photo_key = key
        profile.updated_at = datetime.now(UTC)
        if old_key:
            await self.store.delete(old_key)
        return profile

    async def upload_document(
        self,
        user_id: UUID,
        document_type: str,
        filename: str,
        content_type: str,
        content: bytes,
    ) -> VerificationDocument:
        profile = await self.profile_for_user(user_id, create=True)
        assert profile
        self._ensure_editable(profile)
        if document_type not in {"government_id", "proof_of_address", "guide_license"}:
            raise GuideWorkflowError("Unsupported document type")
        if content_type not in {"application/pdf", "image/jpeg", "image/png"}:
            raise GuideWorkflowError("Documents must be PDF, JPEG, or PNG")
        key = f"verification/{user_id}/{uuid4()}"
        await self.store.put(key, content, content_type)
        document = VerificationDocument(
            guide_id=profile.id,
            document_type=document_type,
            object_key=key,
            original_filename=filename,
            content_type=content_type,
            size_bytes=len(content),
            uploaded_at=datetime.now(UTC),
        )
        self.session.add(document)
        self._audit(profile.id, user_id, profile.verification_state, "document_uploaded")
        await self.session.flush()
        return document

    async def submit(self, user_id: UUID) -> GuideProfile:
        profile = await self.profile_for_user(user_id)
        if not profile or profile.verification_state not in {
            VerificationState.DRAFT,
            VerificationState.REJECTED,
        }:
            raise GuideWorkflowError("Application cannot be submitted in its current state")
        city_count = await self.session.scalar(
            select(func.count()).select_from(GuideCity).where(GuideCity.guide_id == profile.id)
        )
        area_count = await self.session.scalar(
            select(func.count())
            .select_from(GuideServiceArea)
            .where(GuideServiceArea.guide_id == profile.id)
        )
        documents = list(
            await self.session.scalars(
                select(VerificationDocument).where(VerificationDocument.guide_id == profile.id)
            )
        )
        if not all(
            [
                profile.bio,
                profile.profile_photo_key,
                profile.hourly_price,
                city_count,
                area_count,
                documents,
            ]
        ):
            raise GuideWorkflowError("Complete the profile, service area, photo, and documents")
        old = profile.verification_state
        profile.verification_state = VerificationState.SUBMITTED
        profile.submitted_at = datetime.now(UTC)
        provider_result = await self.provider.submit(profile.id, [item.id for item in documents])
        self._audit(
            profile.id,
            user_id,
            old,
            "application_submitted",
            {"provider": self.provider.name, "reference": provider_result.reference},
        )
        return profile

    async def queue(self) -> list[QueueItem]:
        profiles = list(
            await self.session.scalars(
                select(GuideProfile)
                .where(
                    GuideProfile.verification_state.in_(
                        [VerificationState.SUBMITTED, VerificationState.UNDER_REVIEW]
                    )
                )
                .order_by(GuideProfile.submitted_at)
            )
        )
        result = []
        for profile in profiles:
            count = await self.session.scalar(
                select(func.count())
                .select_from(VerificationDocument)
                .where(VerificationDocument.guide_id == profile.id)
            )
            result.append(
                QueueItem(
                    guide_id=profile.id,
                    user_id=profile.user_id,
                    state=profile.verification_state.value,
                    submitted_at=profile.submitted_at,
                    bio=profile.bio,
                    document_count=count or 0,
                )
            )
        return result

    async def begin_review(self, guide_id: UUID, reviewer: User) -> GuideProfile:
        profile = await self._profile(guide_id)
        if profile.verification_state != VerificationState.SUBMITTED:
            raise GuideWorkflowError("Only submitted applications can enter review")
        old = profile.verification_state
        profile.verification_state = VerificationState.UNDER_REVIEW
        self._audit(profile.id, reviewer.id, old, "review_started")
        self._admin_audit(reviewer.id, "guide_review_started", profile.id)
        return profile

    async def decide(
        self,
        guide_id: UUID,
        reviewer: User,
        decision: VerificationState,
        comments: str | None,
        rejection_reason: str | None,
    ) -> GuideProfile:
        profile = await self._profile(guide_id)
        valid = profile.verification_state == VerificationState.UNDER_REVIEW or (
            decision == VerificationState.SUSPENDED
            and profile.verification_state == VerificationState.APPROVED
        )
        if not valid or decision not in {
            VerificationState.APPROVED,
            VerificationState.REJECTED,
            VerificationState.SUSPENDED,
        }:
            raise GuideWorkflowError("Invalid review transition")
        if decision == VerificationState.REJECTED and not rejection_reason:
            raise GuideWorkflowError("A rejection reason is required")
        old = profile.verification_state
        profile.verification_state = decision
        if decision == VerificationState.APPROVED:
            profile.approved_at = datetime.now(UTC)
            roles = await self.session.scalars(
                select(UserRole).where(UserRole.user_id == profile.user_id)
            )
            if Role.GUIDE not in {item.role for item in roles}:
                self.session.add(UserRole(user_id=profile.user_id, role=Role.GUIDE))
        self.session.add(
            VerificationReview(
                guide_id=profile.id,
                reviewer_id=reviewer.id,
                decision=decision,
                comments=comments,
                rejection_reason=rejection_reason,
                created_at=datetime.now(UTC),
            )
        )
        self._audit(
            profile.id,
            reviewer.id,
            old,
            f"application_{decision.value}",
            {"comments": comments, "rejection_reason": rejection_reason},
        )
        self._admin_audit(reviewer.id, f"guide_{decision.value}", profile.id)
        return profile

    async def public_profile(self, guide_id: UUID) -> GuideProfile:
        profile = await self._profile(guide_id)
        if profile.verification_state != VerificationState.APPROVED:
            raise GuideWorkflowError("Guide profile is not published")
        return profile

    async def documents(self, guide_id: UUID) -> list[VerificationDocument]:
        return list(
            await self.session.scalars(
                select(VerificationDocument).where(VerificationDocument.guide_id == guide_id)
            )
        )

    async def create_city(self, data: CityCreate) -> City:
        city = City(
            name=data.name,
            country_code=data.country_code,
            slug=data.slug,
            location=WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326),
        )
        self.session.add(city)
        await self.session.flush()
        return city

    async def city_ids(self, guide_id: UUID) -> list[UUID]:
        return list(
            await self.session.scalars(
                select(GuideCity.city_id).where(GuideCity.guide_id == guide_id)
            )
        )

    async def _profile(self, guide_id: UUID) -> GuideProfile:
        profile = cast(
            GuideProfile | None,
            await self.session.scalar(select(GuideProfile).where(GuideProfile.id == guide_id)),
        )
        if not profile:
            raise GuideWorkflowError("Guide profile not found")
        return profile

    @staticmethod
    def _ensure_editable(profile: GuideProfile) -> None:
        if profile.verification_state not in {
            VerificationState.DRAFT,
            VerificationState.REJECTED,
        }:
            raise GuideWorkflowError("Application is locked during or after review")

    def _audit(
        self,
        guide_id: UUID,
        actor_id: UUID | None,
        old: VerificationState | None,
        event: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        to_state = old or VerificationState.DRAFT
        self.session.add(
            VerificationAuditLog(
                guide_id=guide_id,
                actor_id=actor_id,
                from_state=old,
                to_state=self._event_state(event, to_state),
                event_type=event,
                metadata_json=json.dumps(metadata, default=str) if metadata else None,
                occurred_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _event_state(event: str, fallback: VerificationState) -> VerificationState:
        mapping = {
            "application_submitted": VerificationState.SUBMITTED,
            "review_started": VerificationState.UNDER_REVIEW,
            "application_approved": VerificationState.APPROVED,
            "application_rejected": VerificationState.REJECTED,
            "application_suspended": VerificationState.SUSPENDED,
        }
        return mapping.get(event, fallback)

    def _admin_audit(self, actor_id: UUID, action: str, target_id: UUID) -> None:
        self.session.add(
            AdminAuditLog(
                actor_id=actor_id,
                action=action,
                target_type="guide_profile",
                target_id=target_id,
                occurred_at=datetime.now(UTC),
            )
        )
