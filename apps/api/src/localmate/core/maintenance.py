from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.administration.models import AnalyticsEvent, StepUpSession
from localmate.modules.identity.models import (
    AccountStatus,
    AuthSession,
    OAuthIdentity,
    OneTimeToken,
    User,
    UserRole,
)


async def enforce_retention(session: AsyncSession, settings: Settings) -> int:
    now = datetime.now(UTC)
    counts = 0
    statements = (
        delete(StepUpSession).where(
            StepUpSession.expires_at < now - timedelta(days=settings.admin_step_up_retention_days)
        ),
        delete(AnalyticsEvent).where(
            AnalyticsEvent.occurred_at < now - timedelta(days=settings.analytics_retention_days)
        ),
        delete(OneTimeToken).where(OneTimeToken.expires_at < now),
        delete(AuthSession).where(AuthSession.expires_at < now),
    )
    for statement in statements:
        result = await session.execute(statement)
        counts += int(result.rowcount or 0)  # type: ignore[attr-defined]
    due = (
        await session.scalars(
            select(User).where(
                User.status == AccountStatus.DELETION_PENDING,
                User.deletion_requested_at
                <= now - timedelta(days=settings.account_deletion_grace_days),
            )
        )
    ).all()
    for user in due:
        await session.execute(delete(UserRole).where(UserRole.user_id == user.id))
        await session.execute(delete(OAuthIdentity).where(OAuthIdentity.user_id == user.id))
        user.email = f"deleted-{user.id}@redacted.invalid"
        user.password_hash = None
        user.email_verified = False
        user.status = AccountStatus.DELETED
        user.updated_at = now
        counts += 1
    return counts
