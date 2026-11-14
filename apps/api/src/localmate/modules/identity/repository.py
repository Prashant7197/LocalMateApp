from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.identity.models import AuthSession, OneTimeToken, User


class IdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def user_by_email(self, email: str) -> User | None:
        return cast(
            User | None, await self.session.scalar(select(User).where(User.email == email.lower()))
        )

    async def user_by_id(self, user_id: UUID) -> User | None:
        return cast(User | None, await self.session.scalar(select(User).where(User.id == user_id)))

    async def session_by_token_hash(self, token_hash: str) -> AuthSession | None:
        return cast(
            AuthSession | None,
            await self.session.scalar(
                select(AuthSession).where(AuthSession.refresh_token_hash == token_hash)
            ),
        )

    async def active_sessions(self, user_id: UUID) -> list[AuthSession]:
        result = await self.session.scalars(
            select(AuthSession).where(
                AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
            )
        )
        return list(result)

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        await self.session.execute(
            update(AuthSession)
            .where(AuthSession.family_id == family_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    async def token(self, token_hash: str) -> OneTimeToken | None:
        return cast(
            OneTimeToken | None,
            await self.session.scalar(
                select(OneTimeToken).where(OneTimeToken.token_hash == token_hash)
            ),
        )
