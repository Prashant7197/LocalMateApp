from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings, get_settings
from localmate.core.security import decode_access_token
from localmate.db.session import async_session_factory
from localmate.modules.identity.models import AccountStatus, Role, User
from localmate.modules.identity.repository import IdentityRepository

bearer = HTTPBearer(auto_error=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not credentials:
        raise unauthorized
    try:
        claims = decode_access_token(credentials.credentials, settings)
        if claims.get("type") != "access":
            raise unauthorized
        user_id = UUID(str(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise unauthorized from exc
    user = await IdentityRepository(session).user_by_id(user_id)
    if not user or user.status != AccountStatus.ACTIVE:
        raise unauthorized
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(*allowed: Role) -> Callable[[CurrentUser], Awaitable[User]]:
    async def dependency(user: CurrentUser) -> User:
        actual = {item.role for item in user.roles}
        if not actual.intersection(allowed):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return dependency


def require_owner_or_roles(owner_id: UUID, user: User, *allowed: Role) -> None:
    roles = {item.role for item in user.roles}
    if user.id != owner_id and not roles.intersection(allowed):
        raise HTTPException(status_code=403, detail="Resource ownership required")


def request_ip(request: Request) -> str:
    # Caller-controlled forwarding headers are unsafe for rate-limit identity.
    # A trusted production ingress must normalize the peer address instead.
    return request.client.host if request.client else "unknown"
