import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.identity.models import (
    AuthSession,
    OAuthIdentity,
    OneTimeToken,
    SecurityAuditEvent,
    User,
    UserRole,
)
from localmate.modules.identity.service import IdentityService, RequestContext, TokenReuseError
from localmate.modules.profiles.models import TravellerProfile


@pytest.mark.asyncio
async def test_registration_verification_login_rotation_and_reuse_detection() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as connection:
        tables = [
            User.__table__,
            UserRole.__table__,
            AuthSession.__table__,
            OneTimeToken.__table__,
            OAuthIdentity.__table__,
            SecurityAuditEvent.__table__,
            TravellerProfile.__table__,
        ]
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = Settings(environment="test", jwt_secret_key="x" * 48)
    context = RequestContext("127.0.0.1", "pytest")
    async with factory() as session:
        service = IdentityService(session, settings)
        user, verification = await service.register(
            "Traveller@Example.com", "a very secure password", "Traveller", context
        )
        assert user.password_hash and "a very secure password" not in user.password_hash
        await service.verify_email(verification, context)
        tokens = await service.login(
            "traveller@example.com", "a very secure password", "pytest", context
        )
        rotated = await service.rotate_refresh_token(tokens.refresh_token, "pytest", context)
        assert rotated.refresh_token != tokens.refresh_token
        with pytest.raises(TokenReuseError):
            await service.rotate_refresh_token(tokens.refresh_token, "pytest", context)
    await engine.dispose()
