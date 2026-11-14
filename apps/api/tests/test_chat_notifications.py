from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.chat.models import (
    Conversation,
    ConversationKind,
    ConversationMember,
    Message,
    MessageReceipt,
    UserBlock,
)
from localmate.modules.chat.service import ChatService, mask_contact_details
from localmate.modules.identity.models import AccountStatus, User, UserRole
from localmate.modules.notifications.models import (
    NotificationDeadLetter,
    NotificationDelivery,
    NotificationOutbox,
    NotificationPreference,
)
from localmate.modules.notifications.service import NotificationService


def test_phone_and_email_masking() -> None:
    value = mask_contact_details("Email me at guide@example.com or +91 98765 43210")
    assert "guide@example.com" not in value and "98765" not in value
    assert value == "Email me at [email hidden] or [phone hidden]"


@pytest.mark.asyncio
async def test_membership_reconnect_and_multi_device_idempotency() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        UserRole.__table__,
        Conversation.__table__,
        ConversationMember.__table__,
        Message.__table__,
        MessageReceipt.__table__,
        UserBlock.__table__,
        NotificationOutbox.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="t@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide = User(
        id=uuid4(),
        email="g@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    outsider = User(
        id=uuid4(),
        email="o@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add_all([traveller, guide, outsider])
        conversation = Conversation(
            kind=ConversationKind.DIRECT, booking_id=None, created_by=traveller.id, created_at=now
        )
        session.add(conversation)
        await session.flush()
        session.add_all(
            [
                ConversationMember(
                    conversation_id=conversation.id,
                    user_id=traveller.id,
                    joined_at=now,
                    muted=False,
                ),
                ConversationMember(
                    conversation_id=conversation.id, user_id=guide.id, joined_at=now, muted=False
                ),
            ]
        )
        await session.commit()
        service = ChatService(session, Settings(environment="test"))
        service.publish = lambda item: _noop()  # type: ignore[method-assign]
        assert await service.can_access(conversation.id, traveller)
        assert not await service.can_access(conversation.id, outsider)
        client_id = uuid4()
        first = await service.send(conversation.id, traveller, client_id, "hello guide")
        second = await service.send(conversation.id, traveller, client_id, "hello guide")
        assert first.id == second.id
        history = await service.history(conversation.id, guide, None, 50)
        assert [x.id for x in history] == [first.id]
        await session.commit()
    await engine.dispose()


async def _noop() -> None:
    return


@pytest.mark.asyncio
async def test_notification_retry_reaches_dead_letter() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        NotificationOutbox.__table__,
        NotificationPreference.__table__,
        NotificationDelivery.__table__,
        NotificationDeadLetter.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    user = User(
        id=uuid4(),
        email="n@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add(user)
        outbox = NotificationOutbox(
            user_id=user.id,
            event_type="booking.confirmed",
            payload_json='{"deep_link":"localmate://bookings/1"}',
            created_at=now,
        )
        session.add(outbox)
        session.add(
            NotificationPreference(
                user_id=user.id,
                event_type="booking.confirmed",
                in_app=False,
                push=True,
                email=False,
                sms=False,
                updated_at=now,
            )
        )
        await session.commit()
        service = NotificationService(
            session,
            Settings(
                environment="test", notification_max_attempts=2, notification_retry_base_seconds=1
            ),
        )
        await service.expand_outbox()
        await service.deliver_pending()
        delivery = await session.scalar(__import__("sqlalchemy").select(NotificationDelivery))
        assert delivery and delivery.status == "retry"
        delivery.next_attempt_at = now - timedelta(seconds=1)
        await service.deliver_pending()
        assert delivery.status == "dead_letter"
        assert await session.scalar(__import__("sqlalchemy").select(NotificationDeadLetter))
    await engine.dispose()
