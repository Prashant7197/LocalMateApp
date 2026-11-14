import json
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.bookings.models import Booking, BookingStatus
from localmate.modules.consultations.models import Consultation, ConsultationStatus
from localmate.modules.guides.models import GuideProfile
from localmate.modules.identity.models import AuthSession, User
from localmate.modules.payments.models import Payment, PaymentStatus, Refund, RefundStatus
from localmate.modules.reviews.models import (
    GuideReviewResponse,
    ModerationState,
    Review,
    ReviewAppeal,
    ReviewFraudSignal,
    ReviewModerationAudit,
    ReviewModerationCase,
    ReviewReport,
    ReviewState,
)
from localmate.modules.reviews.schemas import (
    ModerationCaseResponse,
    ReputationResponse,
    ReviewCreate,
    ReviewEdit,
    ReviewResponse,
)


class ReviewError(ValueError):
    pass


class ReviewService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def create(self, user: User, body: ReviewCreate) -> ReviewResponse:
        guide_id, label = await self._eligibility(user.id, body.booking_id, body.consultation_id)
        await self._ensure_unique(user.id, body.booking_id, body.consultation_id)
        now = datetime.now(UTC)
        state, reason = self._moderate(body.title, body.body)
        item = Review(
            reviewer_id=user.id,
            guide_id=guide_id,
            booking_id=body.booking_id,
            consultation_id=body.consultation_id,
            knowledge=body.knowledge,
            communication=body.communication,
            punctuality=body.punctuality,
            safety=body.safety,
            title=body.title,
            body=body.body,
            state=state,
            verification_label=label,
            edit_deadline=now + timedelta(days=self.settings.review_edit_window_days),
            created_at=now,
            updated_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        await self._audit(
            item, user.id, "review.created", None, state, "Verified completed service"
        )
        if reason:
            await self._case(item.id, reason, 80)
        await self._fraud_signals(item)
        return await self.response(item)

    async def edit(self, review_id: UUID, user: User, body: ReviewEdit) -> ReviewResponse:
        item = await self.session.get(Review, review_id)
        if not item or item.reviewer_id != user.id:
            raise ReviewError("Review not found")
        if self._utc(item.edit_deadline) <= datetime.now(UTC):
            raise ReviewError("Review editing window has closed")
        old = str(item.state)
        state, reason = self._moderate(body.title, body.body)
        item.knowledge, item.communication, item.punctuality, item.safety = (
            body.knowledge,
            body.communication,
            body.punctuality,
            body.safety,
        )
        item.title, item.body, item.state, item.updated_at = (
            body.title,
            body.body,
            state,
            datetime.now(UTC),
        )
        await self._audit(
            item, user.id, "review.edited", old, state, "Reviewer edit within configured window"
        )
        if reason:
            await self._case(item.id, reason, 80)
        return await self.response(item)

    async def respond(self, review_id: UUID, user: User, body: str) -> ReviewResponse:
        item = await self.session.get(Review, review_id)
        guide = await self.session.get(GuideProfile, item.guide_id) if item else None
        if not item or not guide or guide.user_id != user.id:
            raise ReviewError("Review not found")
        state, reason = self._moderate("Guide response", body)
        if state != ReviewState.PUBLISHED:
            raise ReviewError(f"Response requires moderation: {reason}")
        existing = await self.session.scalar(
            select(GuideReviewResponse).where(GuideReviewResponse.review_id == item.id)
        )
        now = datetime.now(UTC)
        if existing:
            existing.body, existing.updated_at = body, now
        else:
            self.session.add(
                GuideReviewResponse(
                    review_id=item.id,
                    guide_user_id=user.id,
                    body=body,
                    created_at=now,
                    updated_at=now,
                )
            )
        await self._audit(
            item, user.id, "guide_response.saved", None, None, "Guide exercised right of reply"
        )
        await self.session.flush()
        return await self.response(item)

    async def report(self, review_id: UUID, user: User, category: str, details: str) -> None:
        item = await self.session.get(Review, review_id)
        if not item:
            raise ReviewError("Review not found")
        existing = await self.session.scalar(
            select(ReviewReport).where(
                ReviewReport.review_id == review_id, ReviewReport.reporter_id == user.id
            )
        )
        if existing:
            raise ReviewError("Review already reported")
        self.session.add(
            ReviewReport(
                review_id=review_id,
                reporter_id=user.id,
                category=category,
                details=details,
                created_at=datetime.now(UTC),
            )
        )
        await self._case(review_id, f"User report: {category}", 50)
        await self._audit(
            item,
            user.id,
            "review.reported",
            str(item.state),
            str(item.state),
            "Report does not automatically hide review",
        )

    async def appeal(self, review_id: UUID, user: User, reason: str) -> None:
        item = await self.session.get(Review, review_id)
        guide = await self.session.get(GuideProfile, item.guide_id) if item else None
        if not item or (item.reviewer_id != user.id and (not guide or guide.user_id != user.id)):
            raise ReviewError("Review not found")
        self.session.add(
            ReviewAppeal(
                review_id=item.id, appellant_id=user.id, reason=reason, created_at=datetime.now(UTC)
            )
        )
        await self._case(item.id, "Appeal submitted", 70)
        await self._audit(
            item, user.id, "appeal.submitted", str(item.state), str(item.state), reason
        )

    async def queue(self) -> list[ModerationCaseResponse]:
        rows = list(
            await self.session.scalars(
                select(ReviewModerationCase)
                .where(ReviewModerationCase.state == ModerationState.OPEN)
                .order_by(ReviewModerationCase.priority.desc(), ReviewModerationCase.created_at)
            )
        )
        return [
            ModerationCaseResponse(
                id=x.id,
                review_id=x.review_id,
                reason=x.reason,
                state=x.state,
                priority=x.priority,
                created_at=x.created_at,
            )
            for x in rows
        ]

    async def published(self, guide_id: UUID) -> list[ReviewResponse]:
        rows = list(
            await self.session.scalars(
                select(Review)
                .where(Review.guide_id == guide_id, Review.state == ReviewState.PUBLISHED)
                .order_by(Review.created_at.desc())
                .limit(100)
            )
        )
        return [await self.response(item) for item in rows]

    async def decide(
        self, case_id: UUID, moderator: User, action: str, reason: str
    ) -> ReviewResponse:
        case = await self.session.scalar(
            select(ReviewModerationCase).where(ReviewModerationCase.id == case_id).with_for_update()
        )
        if not case or case.state != ModerationState.OPEN:
            raise ReviewError("Moderation case not found")
        item = await self.session.get(Review, case.review_id)
        if not item:
            raise ReviewError("Review not found")
        old = str(item.state)
        if action == "publish":
            item.state = ReviewState.PUBLISHED
        elif action == "reject":
            item.state = ReviewState.REJECTED
        case.state = ModerationState.DISMISSED if action == "dismiss" else ModerationState.ACTIONED
        case.assigned_to, case.resolution, case.resolved_at = (
            moderator.id,
            reason,
            datetime.now(UTC),
        )
        await self._audit(item, moderator.id, f"moderation.{action}", old, str(item.state), reason)
        return await self.response(item)

    async def resolve_appeal(
        self, appeal_id: UUID, moderator: User, uphold: bool, reason: str
    ) -> ReviewResponse:
        appeal = await self.session.scalar(
            select(ReviewAppeal).where(ReviewAppeal.id == appeal_id).with_for_update()
        )
        if not appeal or appeal.status != "open":
            raise ReviewError("Appeal not found")
        item = await self.session.get(Review, appeal.review_id)
        if not item:
            raise ReviewError("Review not found")
        old = str(item.state)
        if not uphold:
            item.state = ReviewState.PUBLISHED
        appeal.status, appeal.resolution, appeal.resolved_at = (
            "upheld" if uphold else "granted",
            reason,
            datetime.now(UTC),
        )
        await self._audit(item, moderator.id, "appeal.resolved", old, str(item.state), reason)
        return await self.response(item)

    async def reputation(self, guide_id: UUID) -> ReputationResponse:
        ratings = list(
            (
                await self.session.execute(
                    select(
                        Review.knowledge, Review.communication, Review.punctuality, Review.safety
                    ).where(Review.guide_id == guide_id, Review.state == ReviewState.PUBLISHED)
                )
            ).all()
        )
        n = len(ratings)
        averages = [sum(row[i] for row in ratings) / n if n else 0.0 for i in range(4)]
        bookings = list(
            await self.session.scalars(select(Booking).where(Booking.guide_id == guide_id))
        )
        decided = [
            x for x in bookings if x.status not in {BookingStatus.REQUESTED, BookingStatus.EXPIRED}
        ]
        response_rate = len(decided) / len(bookings) if bookings else 1.0
        cancellations = sum(x.status == BookingStatus.CANCELLED_BY_GUIDE for x in bookings)
        cancellation_rate = cancellations / len(bookings) if bookings else 0.0
        raw = sum(averages) / 4 if n else 4.0
        adjusted = (raw * n + 4.0 * 5) / (n + 5)
        score = 0.70 * adjusted + 0.15 * 5 * response_rate + 0.15 * 5 * (1 - cancellation_rate)
        return ReputationResponse(
            guide_id=guide_id,
            score=round(score, 2),
            review_count=n,
            knowledge=round(averages[0], 2),
            communication=round(averages[1], 2),
            punctuality=round(averages[2], 2),
            safety=round(averages[3], 2),
            cancellation_rate=round(cancellation_rate, 4),
            response_rate=round(response_rate, 4),
            formula=(
                "70% Bayesian-adjusted equal-weight rating (prior 4.0, weight 5) "
                "+ 15% response rate + 15% non-cancellation rate"
            ),
        )

    async def response(self, item: Review) -> ReviewResponse:
        reply = await self.session.scalar(
            select(GuideReviewResponse).where(GuideReviewResponse.review_id == item.id)
        )
        return ReviewResponse(
            id=item.id,
            reviewer_id=item.reviewer_id,
            guide_id=item.guide_id,
            booking_id=item.booking_id,
            consultation_id=item.consultation_id,
            knowledge=item.knowledge,
            communication=item.communication,
            punctuality=item.punctuality,
            safety=item.safety,
            overall=round(
                (item.knowledge + item.communication + item.punctuality + item.safety) / 4, 2
            ),
            title=item.title,
            body=item.body,
            state=item.state,
            verification_label=item.verification_label,
            edit_deadline=item.edit_deadline,
            guide_response=reply.body if reply else None,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    async def _eligibility(
        self, reviewer: UUID, booking_id: UUID | None, consultation_id: UUID | None
    ) -> tuple[UUID, str]:
        if booking_id:
            booking = await self.session.get(Booking, booking_id)
            if (
                not booking
                or booking.traveller_id != reviewer
                or booking.status != BookingStatus.COMPLETED
            ):
                raise ReviewError("Only the traveller can review a completed booking")
            return booking.guide_id, "Verified completed booking"
        consultation = (
            await self.session.get(Consultation, consultation_id) if consultation_id else None
        )
        if (
            not consultation
            or consultation.traveller_id != reviewer
            or consultation.status != ConsultationStatus.COMPLETED
        ):
            raise ReviewError("Only the traveller can review a completed consultation")
        return consultation.guide_id, "Verified completed consultation"

    async def _ensure_unique(
        self, reviewer: UUID, booking_id: UUID | None, consultation_id: UUID | None
    ) -> None:
        clauses = [Review.reviewer_id == reviewer]
        clauses.append(
            Review.booking_id == booking_id
            if booking_id
            else Review.consultation_id == consultation_id
        )
        if await self.session.scalar(select(Review.id).where(*clauses)):
            raise ReviewError("Service has already been reviewed")

    @staticmethod
    def _moderate(title: str, body: str) -> tuple[ReviewState, str | None]:
        text = f"{title} {body}".lower()
        if re.search(r"https?://|www\.", text):
            return ReviewState.UNDER_REVIEW, "External link or promotional content"
        if any(term in text for term in ("kill yourself", "credit card number", "phone number is")):
            return ReviewState.UNDER_REVIEW, "Potential abuse or sensitive personal data"
        if len(set(re.findall(r"\w+", text))) < 4:
            return ReviewState.UNDER_REVIEW, "Low-information repetitive content"
        return ReviewState.PUBLISHED, None

    async def _fraud_signals(self, item: Review) -> None:
        normalized = re.sub(r"\W+", "", item.body.lower())
        peers = list(
            await self.session.scalars(
                select(Review).where(Review.guide_id == item.guide_id, Review.id != item.id)
            )
        )
        if any(re.sub(r"\W+", "", x.body.lower()) == normalized for x in peers):
            await self._signal(
                item, "review_manipulation", "medium", {"reason": "duplicate_review_text"}
            )
        recent_count = await self.session.scalar(
            select(func.count())
            .select_from(Review)
            .where(
                Review.guide_id == item.guide_id,
                Review.created_at >= datetime.now(UTC) - timedelta(hours=1),
            )
        )
        if recent_count and recent_count >= 4:
            await self._signal(
                item,
                "review_manipulation",
                "low",
                {"reason": "unusual_review_velocity", "reviews_last_hour": recent_count},
            )
        ips = list(
            await self.session.scalars(
                select(AuthSession.ip_address).where(
                    AuthSession.user_id == item.reviewer_id, AuthSession.ip_address.is_not(None)
                )
            )
        )
        if ips:
            shared = await self.session.scalar(
                select(func.count(func.distinct(AuthSession.user_id))).where(
                    AuthSession.ip_address.in_(ips)
                )
            )
            if shared and shared > 1:
                await self._signal(
                    item, "duplicate_accounts", "low", {"shared_network_accounts": shared}
                )
        if item.booking_id:
            payment = await self.session.scalar(
                select(Payment).where(Payment.booking_id == item.booking_id)
            )
            if payment and payment.status in {
                PaymentStatus.REFUNDED,
                PaymentStatus.PARTIALLY_REFUNDED,
                PaymentStatus.FAILED,
            }:
                refunds = await self.session.scalar(
                    select(func.coalesce(func.sum(Refund.amount_minor), 0)).where(
                        Refund.payment_id == payment.id, Refund.status == RefundStatus.SUCCEEDED
                    )
                )
                await self._signal(
                    item,
                    "payment_abuse",
                    "low",
                    {"payment_status": str(payment.status), "refunded_minor": int(refunds or 0)},
                )

    async def _signal(
        self, item: Review, kind: str, confidence: str, evidence: dict[str, object]
    ) -> None:
        self.session.add(
            ReviewFraudSignal(
                review_id=item.id,
                signal_type=kind,
                confidence=confidence,
                evidence_json=json.dumps(evidence),
                created_at=datetime.now(UTC),
            )
        )
        await self._case(item.id, f"Fraud indicator: {kind}", 60)

    async def _case(self, review_id: UUID, reason: str, priority: int) -> None:
        self.session.add(
            ReviewModerationCase(
                review_id=review_id,
                reason=reason,
                state=ModerationState.OPEN,
                priority=priority,
                created_at=datetime.now(UTC),
            )
        )

    async def _audit(
        self,
        item: Review,
        actor: UUID | None,
        action: str,
        old: str | None,
        new: str | None,
        reason: str,
    ) -> None:
        self.session.add(
            ReviewModerationAudit(
                review_id=item.id,
                actor_id=actor,
                action=action,
                from_state=old,
                to_state=new,
                reason=reason,
                occurred_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
