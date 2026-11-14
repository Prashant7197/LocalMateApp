from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.bookings.models import Booking, BookingKind, BookingStatus
from localmate.modules.consultations.models import BillingKind, Consultation, ConsultationStatus
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.identity.models import AccountStatus, AuthSession, User
from localmate.modules.payments.models import Payment, Refund
from localmate.modules.reviews.models import (
    GuideReviewResponse,
    Review,
    ReviewAppeal,
    ReviewFraudSignal,
    ReviewModerationAudit,
    ReviewModerationCase,
    ReviewReport,
    ReviewState,
)
from localmate.modules.reviews.schemas import ReviewCreate, ReviewEdit
from localmate.modules.reviews.service import ReviewError, ReviewService


@pytest.mark.asyncio
async def test_verified_reviews_moderation_response_appeal_and_reputation() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        AuthSession.__table__,
        GuideProfile.__table__,
        Booking.__table__,
        Consultation.__table__,
        Payment.__table__,
        Refund.__table__,
        Review.__table__,
        GuideReviewResponse.__table__,
        ReviewReport.__table__,
        ReviewModerationCase.__table__,
        ReviewAppeal.__table__,
        ReviewFraudSignal.__table__,
        ReviewModerationAudit.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="reviewer@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_user = User(
        id=uuid4(),
        email="guide-review@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    reporter = User(
        id=uuid4(),
        email="reporter@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    moderator = User(
        id=uuid4(),
        email="moderator@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide = GuideProfile(
        id=uuid4(),
        user_id=guide_user.id,
        verification_state=VerificationState.APPROVED,
        created_at=now,
        updated_at=now,
    )
    completed = Booking(
        id=uuid4(),
        quote_id=uuid4(),
        traveller_id=traveller.id,
        guide_id=guide.id,
        kind=BookingKind.HOURLY,
        status=BookingStatus.COMPLETED,
        starts_at=now - timedelta(hours=3),
        ends_at=now - timedelta(hours=1),
        timezone="UTC",
        amount=Decimal("100"),
        currency="USD",
        participant_count=1,
        participants_json="[]",
        created_at=now,
        updated_at=now,
    )
    cancelled = Booking(
        id=uuid4(),
        quote_id=uuid4(),
        traveller_id=reporter.id,
        guide_id=guide.id,
        kind=BookingKind.HOURLY,
        status=BookingStatus.CANCELLED_BY_GUIDE,
        starts_at=now,
        ends_at=now + timedelta(hours=1),
        timezone="UTC",
        amount=Decimal("100"),
        currency="USD",
        participant_count=1,
        participants_json="[]",
        created_at=now,
        updated_at=now,
    )
    settings = Settings(environment="test", review_edit_window_days=14)
    async with factory() as session:
        session.add_all([traveller, guide_user, reporter, moderator, guide, completed, cancelled])
        await session.flush()
        service = ReviewService(session, settings)
        item = await service.create(
            traveller,
            ReviewCreate(
                booking_id=completed.id,
                knowledge=5,
                communication=4,
                punctuality=3,
                safety=5,
                title="Honest local insight",
                body="Excellent knowledge, but the guide arrived a little late.",
            ),
        )
        assert item.state == ReviewState.PUBLISHED
        assert item.verification_label == "Verified completed booking"
        assert item.overall == 4.25
        with pytest.raises(ReviewError, match="already been reviewed"):
            await service.create(
                traveller,
                ReviewCreate(
                    booking_id=completed.id,
                    knowledge=5,
                    communication=5,
                    punctuality=5,
                    safety=5,
                    title="Duplicate",
                    body="This second review must never be accepted.",
                ),
            )
        item = await service.respond(
            item.id, guide_user, "Thank you. I will improve meeting-time communication."
        )
        assert item.guide_response
        await service.report(
            item.id, reporter, "disagreement", "I disagree with the punctuality statement"
        )
        assert (await session.get(Review, item.id)).state == ReviewState.PUBLISHED
        reputation = await service.reputation(guide.id)
        assert reputation.review_count == 1 and reputation.cancellation_rate == 0.5
        assert "Bayesian" in reputation.formula
        edited = await service.edit(
            item.id,
            traveller,
            ReviewEdit(
                knowledge=5,
                communication=4,
                punctuality=4,
                safety=5,
                title="Updated honest insight",
                body="The guide clarified the delay and the overall tour was excellent.",
            ),
        )
        assert edited.punctuality == 4
        database_review = await session.get_one(Review, item.id)
        database_review.edit_deadline = now - timedelta(seconds=1)
        with pytest.raises(ReviewError, match="window"):
            await service.edit(
                item.id,
                traveller,
                ReviewEdit(
                    knowledge=5,
                    communication=5,
                    punctuality=5,
                    safety=5,
                    title="Too late",
                    body="This edit is outside the configured editing window.",
                ),
            )
        assert await session.scalar(select(func.count()).select_from(ReviewModerationAudit)) >= 4
    await engine.dispose()


@pytest.mark.asyncio
async def test_consultation_review_content_screening_and_manual_appeal() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        AuthSession.__table__,
        GuideProfile.__table__,
        Consultation.__table__,
        Payment.__table__,
        Refund.__table__,
        Review.__table__,
        GuideReviewResponse.__table__,
        ReviewReport.__table__,
        ReviewModerationCase.__table__,
        ReviewAppeal.__table__,
        ReviewFraudSignal.__table__,
        ReviewModerationAudit.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="consult-review@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_user = User(
        id=uuid4(),
        email="consult-guide@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    moderator = User(
        id=uuid4(),
        email="consult-mod@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide = GuideProfile(
        id=uuid4(),
        user_id=guide_user.id,
        verification_state=VerificationState.APPROVED,
        created_at=now,
        updated_at=now,
    )
    consultation = Consultation(
        id=uuid4(),
        request_id=uuid4(),
        traveller_id=traveller.id,
        guide_id=guide.id,
        status=ConsultationStatus.COMPLETED,
        provider="fake",
        provider_room_id="review-room",
        billing_kind=BillingKind.FIXED,
        currency="USD",
        rate_minor=1000,
        fixed_minutes=30,
        starts_at=now - timedelta(hours=1),
        ends_at=now,
        terminate_at=now,
        billed_minor=1000,
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add_all([traveller, guide_user, moderator, guide, consultation])
        await session.flush()
        service = ReviewService(session, Settings(environment="test"))
        item = await service.create(
            traveller,
            ReviewCreate(
                consultation_id=consultation.id,
                knowledge=4,
                communication=4,
                punctuality=5,
                safety=5,
                title="Useful consultation",
                body="Read more at https://spam.example for my copied promotion.",
            ),
        )
        assert item.state == ReviewState.UNDER_REVIEW
        case = (await service.queue())[0]
        item = await service.decide(
            case.id, moderator, "reject", "Promotional external link violates the content policy"
        )
        assert item.state == ReviewState.REJECTED
        await service.appeal(
            item.id,
            traveller,
            "The useful substantive feedback should remain visible without the link",
        )
        appeal = await session.scalar(select(ReviewAppeal).where(ReviewAppeal.review_id == item.id))
        assert appeal
        item = await service.resolve_appeal(
            appeal.id, moderator, False, "Appeal granted after contextual review"
        )
        assert item.state == ReviewState.PUBLISHED
    await engine.dispose()


def test_review_openapi_routes() -> None:
    from localmate.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/reviews" in paths
    assert "/api/v1/reviews/guides/{guide_id}/reputation" in paths
    assert "/api/v1/admin/reviews/queue" in paths
