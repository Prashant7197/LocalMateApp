import csv
import io
import json
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.security import hash_token, new_opaque_token, verify_password
from localmate.modules.administration.models import (
    AdminAuditEvent,
    AdminGrant,
    AdminScope,
    AnalyticsEvent,
    DestinationAvailability,
    FeatureFlag,
    StepUpSession,
)
from localmate.modules.administration.schemas import (
    AnalyticsEventCreate,
    DashboardResponse,
    PageResponse,
)
from localmate.modules.bookings.models import Booking
from localmate.modules.consultations.models import Consultation
from localmate.modules.experiences.models import Experience
from localmate.modules.guides.models import GuideProfile
from localmate.modules.identity.models import AccountStatus, Role, User
from localmate.modules.payments.models import Payment, Payout, PriceSnapshot, Refund
from localmate.modules.places.models import Destination, Place
from localmate.modules.reviews.models import ReviewModerationCase
from localmate.modules.safety.models import CaseKind, SafetyCase


class AdminError(Exception):
    pass


ALL_SCOPES = set(AdminScope)
SUPPORT_DEFAULTS = {AdminScope.SUPPORT, AdminScope.SAFETY, AdminScope.MODERATION}
EVENTS = {
    "search",
    "booking_started",
    "booking_completed",
    "guide_accepted",
    "booking_cancelled",
    "consultation_completed",
    "consultation_failed",
    "retention_active",
    "revenue_captured",
}


class AdministrationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def scopes(self, user: User) -> set[AdminScope]:
        roles = {item.role for item in user.roles}
        if Role.ADMIN in roles:
            return ALL_SCOPES
        grants = set(
            (
                await self.session.scalars(
                    select(AdminGrant.scope).where(AdminGrant.user_id == user.id)
                )
            ).all()
        )
        return grants | (SUPPORT_DEFAULTS if Role.SUPPORT in roles else set())

    async def require(self, user: User, scope: AdminScope) -> None:
        if scope not in await self.scopes(user):
            raise AdminError("Admin scope is required")

    async def step_up(self, user: User, password: str) -> tuple[str, datetime]:
        if not user.password_hash or not verify_password(password, user.password_hash):
            raise AdminError("Step-up authentication failed")
        token = new_opaque_token()
        expires = datetime.now(UTC) + timedelta(minutes=10)
        self.session.add(
            StepUpSession(
                user_id=user.id,
                token_hash=hash_token(token),
                expires_at=expires,
                created_at=datetime.now(UTC),
            )
        )
        await self.audit(
            user, "step_up.created", "session", "self", "Sensitive administration authentication"
        )
        return token, expires

    async def verify_step_up(self, user: User, token: str | None) -> None:
        if not token:
            raise AdminError("Fresh step-up authentication is required")
        row = await self.session.scalar(
            select(StepUpSession).where(
                StepUpSession.user_id == user.id,
                StepUpSession.token_hash == hash_token(token),
                StepUpSession.expires_at > datetime.now(UTC),
                StepUpSession.consumed_at.is_(None),
            )
        )
        if not row:
            raise AdminError("Fresh step-up authentication is required")

    async def audit(
        self,
        actor: User,
        action: str,
        resource_type: str,
        resource_id: str,
        reason: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            AdminAuditEvent(
                actor_id=actor.id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                reason=reason,
                metadata_json=json.dumps(metadata or {}, sort_keys=True),
                occurred_at=datetime.now(UTC),
            )
        )

    async def dashboard(self, user: User) -> DashboardResponse:
        await self.require(user, AdminScope.ANALYTICS)
        models = {
            "users": User,
            "guides": GuideProfile,
            "experiences": Experience,
            "places": Place,
            "bookings": Booking,
            "consultations": Consultation,
            "payments": Payment,
            "refunds": Refund,
            "payouts": Payout,
            "moderation_cases": ReviewModerationCase,
            "safety_cases": SafetyCase,
        }
        metrics = {
            name: int(await self.session.scalar(select(func.count()).select_from(model)) or 0)
            for name, model in models.items()
        }
        names = {
            name: int(
                await self.session.scalar(
                    select(func.count())
                    .select_from(AnalyticsEvent)
                    .where(AnalyticsEvent.event_name == name)
                )
                or 0
            )
            for name in EVENTS
        }
        searches = max(names["search"], 1)
        started = max(names["booking_started"], 1)
        consult_total = max(names["consultation_completed"] + names["consultation_failed"], 1)
        rates = {
            "search_to_book": round(names["booking_completed"] / searches, 4),
            "guide_acceptance": round(names["guide_accepted"] / started, 4),
            "cancellation": round(names["booking_cancelled"] / started, 4),
            "consultation_success": round(names["consultation_completed"] / consult_total, 4),
        }
        revenue_rows = (
            await self.session.execute(
                select(
                    Payment.currency, func.sum(Payment.captured_minor - Payment.refunded_minor)
                ).group_by(Payment.currency)
            )
        ).all()
        revenue = {currency: int(value or 0) for currency, value in revenue_rows}
        commission_rows = (
            await self.session.execute(
                select(PriceSnapshot.currency, func.sum(PriceSnapshot.platform_fee_minor)).group_by(
                    PriceSnapshot.currency
                )
            )
        ).all()
        commission = {currency: int(value or 0) for currency, value in commission_rows}
        metrics.update({f"events_{key}": value for key, value in names.items()})
        return DashboardResponse(
            generated_at=datetime.now(UTC),
            metrics=metrics,
            rates=rates,
            revenue_minor_by_currency=revenue,
            commission_minor_by_currency=commission,
        )

    async def page(self, user: User, resource: str, page: int, page_size: int) -> PageResponse:
        mapping: dict[str, tuple[Any, AdminScope]] = {
            "users": (User, AdminScope.USERS),
            "guides": (GuideProfile, AdminScope.GUIDES),
            "guide-verifications": (GuideProfile, AdminScope.GUIDES),
            "experiences": (Experience, AdminScope.CONTENT),
            "places": (Place, AdminScope.CONTENT),
            "bookings": (Booking, AdminScope.OPERATIONS),
            "consultations": (Consultation, AdminScope.OPERATIONS),
            "payments": (Payment, AdminScope.FINANCE),
            "refunds": (Refund, AdminScope.FINANCE),
            "payouts": (Payout, AdminScope.FINANCE),
            "moderation": (ReviewModerationCase, AdminScope.MODERATION),
            "safety": (SafetyCase, AdminScope.SAFETY),
            "support": (SafetyCase, AdminScope.SUPPORT),
            "destinations": (Destination, AdminScope.CONTENT),
            "feature-flags": (FeatureFlag, AdminScope.CONFIGURATION),
        }
        if resource not in mapping:
            raise AdminError("Unsupported dashboard resource")
        model, scope = mapping[resource]
        await self.require(user, scope)
        filters = []
        if resource == "support":
            filters.append(SafetyCase.kind.in_([CaseKind.SUPPORT, CaseKind.BOOKING_DISPUTE]))
        if resource == "safety":
            filters.append(SafetyCase.kind.not_in([CaseKind.SUPPORT, CaseKind.BOOKING_DISPUTE]))
        total = int(
            await self.session.scalar(select(func.count()).select_from(model).where(*filters)) or 0
        )
        rows = (
            await self.session.scalars(
                select(model)
                .where(*filters)
                .order_by(*list(model.__table__.primary_key.columns))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = [self._safe_projection(resource, row) for row in rows]
        return PageResponse(items=items, page=page, page_size=page_size, total=total)

    def _safe_projection(self, resource: str, row: object) -> dict[str, object]:
        result: dict[str, object] = {"id": str(getattr(row, "id", getattr(row, "key", "")))}
        allowed = {
            "users": ("status", "email_verified", "created_at"),
            "guides": ("verification_state", "currency", "created_at"),
            "guide-verifications": ("verification_state", "submitted_at", "approved_at"),
            "experiences": ("title", "state", "currency", "created_at"),
            "places": ("name", "curation_state", "created_at"),
            "bookings": ("kind", "status", "currency", "created_at"),
            "consultations": ("status", "provider", "currency", "created_at"),
            "payments": (
                "status",
                "provider",
                "currency",
                "captured_minor",
                "refunded_minor",
                "created_at",
            ),
            "refunds": ("status", "currency", "amount_minor", "created_at"),
            "payouts": ("status", "currency", "amount_minor", "scheduled_for"),
            "moderation": ("state", "reason", "priority", "created_at"),
            "safety": ("kind", "status", "escalation_level", "created_at"),
            "support": ("kind", "status", "escalation_level", "created_at"),
            "destinations": ("name", "country_code", "published"),
            "feature-flags": ("key", "enabled", "description", "rollout_percent", "updated_at"),
        }[resource]
        for field in allowed:
            value = getattr(row, field, None)
            result[field] = value.value if isinstance(value, Enum) else value
        return result

    async def track(self, user: User, body: AnalyticsEventCreate) -> None:
        if body.event_name not in EVENTS or len(json.dumps(body.properties)) > 4000:
            raise AdminError("Invalid analytics event")
        forbidden = {"email", "phone", "name", "address", "message", "token"}
        if forbidden.intersection(key.lower() for key in body.properties):
            raise AdminError("Personal data is not allowed in analytics properties")
        self.session.add(
            AnalyticsEvent(
                event_id=body.event_id,
                event_name=body.event_name,
                actor_id=user.id,
                session_id=body.session_id,
                destination_id=body.destination_id,
                properties_json=json.dumps(body.properties, sort_keys=True),
                occurred_at=datetime.now(UTC),
            )
        )

    async def export(self, user: User, resource: str, page_size: int, reason: str) -> str:
        await self.require(user, AdminScope.EXPORT)
        page = await self.page(user, resource, 1, min(page_size, 1000))
        output = io.StringIO()
        fields = sorted({key for item in page.items for key in item})
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(page.items)
        await self.audit(
            user, "export.created", resource, "page-1", reason, {"rows": len(page.items)}
        )
        return output.getvalue()

    async def set_user_status(
        self, actor: User, target: User, status: AccountStatus, reason: str
    ) -> None:
        await self.require(actor, AdminScope.USERS)
        target.status = status
        target.updated_at = datetime.now(UTC)
        await self.audit(
            actor, "user.status_changed", "user", str(target.id), reason, {"status": status.value}
        )

    async def set_flag(
        self, actor: User, key: str, enabled: bool, description: str, rollout: int, reason: str
    ) -> FeatureFlag:
        await self.require(actor, AdminScope.CONFIGURATION)
        row = await self.session.get(FeatureFlag, key)
        if row is None:
            row = FeatureFlag(
                key=key,
                enabled=enabled,
                description=description,
                rollout_percent=rollout,
                updated_at=datetime.now(UTC),
                updated_by=actor.id,
            )
            self.session.add(row)
        else:
            row.enabled, row.description, row.rollout_percent, row.updated_at, row.updated_by = (
                enabled,
                description,
                rollout,
                datetime.now(UTC),
                actor.id,
            )
        await self.audit(
            actor,
            "feature_flag.changed",
            "feature_flag",
            key,
            reason,
            {"enabled": enabled, "rollout_percent": rollout},
        )
        return row

    async def set_destination(
        self, actor: User, destination_id: UUID, bookings: bool, consultations: bool, reason: str
    ) -> None:
        await self.require(actor, AdminScope.CONFIGURATION)
        if not await self.session.get(Destination, destination_id):
            raise AdminError("Destination not found")
        row = await self.session.get(DestinationAvailability, destination_id)
        if row is None:
            row = DestinationAvailability(
                destination_id=destination_id,
                bookings_enabled=bookings,
                consultations_enabled=consultations,
                reason=reason,
                updated_at=datetime.now(UTC),
                updated_by=actor.id,
            )
            self.session.add(row)
        else:
            (
                row.bookings_enabled,
                row.consultations_enabled,
                row.reason,
                row.updated_at,
                row.updated_by,
            ) = bookings, consultations, reason, datetime.now(UTC), actor.id
        await self.audit(
            actor,
            "destination.availability_changed",
            "destination",
            str(destination_id),
            reason,
            {"bookings": bookings, "consultations": consultations},
        )
