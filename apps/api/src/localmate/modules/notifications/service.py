import json
from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.notifications.models import (
    NotificationDeadLetter,
    NotificationDelivery,
    NotificationOutbox,
    NotificationPreference,
)
from localmate.modules.notifications.schemas import PreferenceWrite


class ChannelAdapter(Protocol):
    async def deliver(
        self, user_id: object, payload: dict[str, object], deep_link: str | None
    ) -> None: ...


class InAppAdapter:
    async def deliver(
        self, user_id: object, payload: dict[str, object], deep_link: str | None
    ) -> None:
        return


class DeferredAdapter:
    def __init__(self, channel: str) -> None:
        self.channel = channel

    async def deliver(
        self, user_id: object, payload: dict[str, object], deep_link: str | None
    ) -> None:
        raise RuntimeError(f"{self.channel} provider is not configured")


class NotificationService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def preferences(self, user_id: object) -> list[NotificationPreference]:
        return list(
            await self.session.scalars(
                select(NotificationPreference).where(NotificationPreference.user_id == user_id)
            )
        )

    async def set_preference(
        self, user_id: object, body: PreferenceWrite
    ) -> NotificationPreference:
        item = await self.session.scalar(
            select(NotificationPreference).where(
                NotificationPreference.user_id == user_id,
                NotificationPreference.event_type == body.event_type,
            )
        )
        now = datetime.now(UTC)
        if not item:
            item = NotificationPreference(
                user_id=user_id, event_type=body.event_type, updated_at=now
            )
            self.session.add(item)
        for field, value in body.model_dump(exclude={"event_type"}).items():
            setattr(item, field, value)
        item.updated_at = now
        return item

    async def expand_outbox(self, limit: int = 100) -> int:
        rows = list(
            await self.session.scalars(
                select(NotificationOutbox)
                .where(NotificationOutbox.processed_at.is_(None))
                .order_by(NotificationOutbox.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        for item in rows:
            preference = await self.session.scalar(
                select(NotificationPreference).where(
                    NotificationPreference.user_id == item.user_id,
                    NotificationPreference.event_type == item.event_type,
                )
            )
            enabled = (
                {"in_app": True, "push": True, "email": True, "sms": False}
                if not preference
                else {x: getattr(preference, x) for x in ("in_app", "push", "email", "sms")}
            )
            payload = json.loads(item.payload_json)
            deep_link = payload.get("deep_link")
            for channel, active in enabled.items():
                if active:
                    self.session.add(
                        NotificationDelivery(
                            outbox_id=item.id,
                            channel=channel,
                            status="pending",
                            attempts=0,
                            next_attempt_at=datetime.now(UTC),
                            deep_link=deep_link,
                        )
                    )
            item.processed_at = datetime.now(UTC)
        return len(rows)

    async def deliver_pending(self, limit: int = 100) -> int:
        now = datetime.now(UTC)
        rows = list(
            await self.session.scalars(
                select(NotificationDelivery)
                .where(
                    NotificationDelivery.status.in_(["pending", "retry"]),
                    or_(
                        NotificationDelivery.next_attempt_at.is_(None),
                        NotificationDelivery.next_attempt_at <= now,
                    ),
                )
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        adapters: dict[str, ChannelAdapter] = {
            "in_app": InAppAdapter(),
            "push": DeferredAdapter("push"),
            "email": DeferredAdapter("email"),
            "sms": DeferredAdapter("sms"),
        }
        for item in rows:
            outbox = await self.session.get(NotificationOutbox, item.outbox_id)
            assert outbox
            payload = json.loads(outbox.payload_json)
            try:
                await adapters[item.channel].deliver(outbox.user_id, payload, item.deep_link)
                item.status = "delivered"
                item.delivered_at = now
            except Exception as exc:
                item.attempts += 1
                item.last_error = str(exc)[:1000]
                if item.attempts >= self.settings.notification_max_attempts:
                    item.status = "dead_letter"
                    self.session.add(
                        NotificationDeadLetter(
                            delivery_id=item.id, reason=item.last_error, failed_at=now
                        )
                    )
                else:
                    item.status = "retry"
                    item.next_attempt_at = now + timedelta(
                        seconds=self.settings.notification_retry_base_seconds
                        * (2 ** (item.attempts - 1))
                    )
        return len(rows)
