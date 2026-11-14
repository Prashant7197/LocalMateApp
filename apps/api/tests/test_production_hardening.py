from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.core.maintenance import enforce_retention
from localmate.db.base import Base
from localmate.modules.administration.models import AnalyticsEvent, StepUpSession
from localmate.modules.identity.models import (
    AccountStatus,
    AuthSession,
    OAuthIdentity,
    OneTimeToken,
    User,
    UserRole,
)


def test_production_configuration_rejects_weak_or_unencrypted_secrets() -> None:
    with pytest.raises(ValidationError, match="externally managed secrets"):
        Settings(environment="production")
    settings = Settings(
        environment="production",
        jwt_secret_key="x" * 64,
        object_storage_secret_key="y" * 64,
        field_encryption_key="z" * 64,
        database_ssl_mode="verify-full",
        smtp_starttls=True,
        smtp_username="mailer",
        smtp_password="smtp-secret-value",
    )
    assert settings.database_ssl_mode == "verify-full"


@pytest.mark.asyncio
async def test_retention_expires_ephemeral_data_and_pseudonymizes_deleted_account() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        UserRole.__table__,
        AuthSession.__table__,
        OneTimeToken.__table__,
        OAuthIdentity.__table__,
        StepUpSession.__table__,
        AnalyticsEvent.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    user_id = uuid4()
    async with factory() as session:
        user = User(
            id=user_id,
            email="erase@example.com",
            password_hash="hash",
            status=AccountStatus.DELETION_PENDING,
            deletion_requested_at=now - timedelta(days=31),
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        session.add(
            AnalyticsEvent(
                event_id="expired-event",
                event_name="search",
                actor_id=user_id,
                properties_json="{}",
                occurred_at=now - timedelta(days=731),
            )
        )
        await session.flush()
        assert await enforce_retention(session, Settings(environment="test")) == 2
        assert user.status == AccountStatus.DELETED and user.password_hash is None
        assert user.email.endswith("@redacted.invalid")
    await engine.dispose()


def test_metrics_and_security_headers() -> None:
    from fastapi.testclient import TestClient

    from localmate.main import app

    with TestClient(app) as client:
        metrics = client.get("/metrics")
        assert metrics.status_code == 200 and "localmate_http_requests_total" in metrics.text
        response = client.get("/health/live")
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
