from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.security import hash_password
from localmate.db.base import Base
from localmate.modules.administration.models import (
    AdminAuditEvent,
    AdminGrant,
    AnalyticsEvent,
    FeatureFlag,
    StepUpSession,
)
from localmate.modules.administration.schemas import AnalyticsEventCreate
from localmate.modules.administration.service import AdminError, AdministrationService
from localmate.modules.identity.models import AccountStatus, Role, User, UserRole


@pytest.mark.asyncio
async def test_least_privilege_step_up_reason_audit_and_privacy_safe_analytics() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        UserRole.__table__,
        AdminGrant.__table__,
        StepUpSession.__table__,
        FeatureFlag.__table__,
        AdminAuditEvent.__table__,
        AnalyticsEvent.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    admin = User(
        id=uuid4(),
        email="admin@example.com",
        password_hash=hash_password("safe-password-123"),
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    support = User(
        id=uuid4(),
        email="support@example.com",
        password_hash=hash_password("safe-password-456"),
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    target = User(
        id=uuid4(),
        email="private@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    admin.roles = [UserRole(role=Role.ADMIN)]
    support.roles = [UserRole(role=Role.SUPPORT)]
    async with factory() as session:
        session.add_all([admin, support, target])
        await session.flush()
        service = AdministrationService(session)
        with pytest.raises(AdminError, match="scope"):
            await service.page(support, "payments", 1, 25)
        with pytest.raises(AdminError, match="step-up"):
            await service.verify_step_up(admin, None)
        token, _ = await service.step_up(admin, "safe-password-123")
        await service.verify_step_up(admin, token)
        await service.set_user_status(
            admin, target, AccountStatus.SUSPENDED, "Confirmed policy violation case SAF-42"
        )
        await service.set_flag(
            admin,
            "instant-consultations",
            True,
            "Controlled launch",
            25,
            "Launch approved in change request OPS-12",
        )
        page = await service.page(admin, "users", 1, 10)
        serialized = str(page.model_dump()).lower()
        assert "private@example.com" not in serialized and "password" not in serialized
        assert target.status == AccountStatus.SUSPENDED
        assert await session.scalar(select(func.count()).select_from(AdminAuditEvent)) == 3
        await service.track(
            admin,
            AnalyticsEventCreate(
                event_id="event-0001", event_name="search", properties={"result_count": 12}
            ),
        )
        with pytest.raises(AdminError, match="Personal data"):
            await service.track(
                admin,
                AnalyticsEventCreate(
                    event_id="event-0002",
                    event_name="search",
                    properties={"email": "no@example.com"},
                ),
            )
    await engine.dispose()


def test_phase_15_openapi_contract() -> None:
    from localmate.main import app

    paths = app.openapi()["paths"]
    for path in (
        "/api/v1/admin/dashboard",
        "/api/v1/admin/step-up",
        "/api/v1/admin/resources/{resource}",
        "/api/v1/admin/feature-flags/{key}",
        "/api/v1/analytics/events",
    ):
        assert path in paths
    assert "X-Step-Up-Token" in str(paths["/api/v1/admin/feature-flags/{key}"])
