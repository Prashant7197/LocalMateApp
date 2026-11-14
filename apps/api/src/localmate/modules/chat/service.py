import json
import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.bookings.models import Booking
from localmate.modules.chat.models import (
    Conversation,
    ConversationKind,
    ConversationMember,
    Message,
    MessageKind,
    MessageReceipt,
    MessageReport,
    ReportStatus,
    UserBlock,
)
from localmate.modules.chat.schemas import ConversationResponse, MessageResponse
from localmate.modules.guides.models import GuideProfile
from localmate.modules.identity.models import Role, User, UserRole
from localmate.modules.notifications.models import NotificationOutbox

EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d .()-]{7,}\d)")


def mask_contact_details(value: str) -> str:
    return PHONE.sub("[phone hidden]", EMAIL.sub("[email hidden]", value))


class ChatError(ValueError):
    pass


class ChatService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def is_privileged(self, user_id: UUID) -> bool:
        return bool(
            await self.session.scalar(
                select(UserRole.user_id).where(
                    UserRole.user_id == user_id,
                    UserRole.role.in_((Role.SUPPORT, Role.ADMIN)),
                )
            )
        )

    async def can_access(self, conversation_id: UUID, user: User) -> bool:
        if await self.is_privileged(user.id):
            return True
        return bool(
            await self.session.scalar(
                select(ConversationMember.user_id).where(
                    ConversationMember.conversation_id == conversation_id,
                    ConversationMember.user_id == user.id,
                )
            )
        )

    async def require_access(self, conversation_id: UUID, user: User) -> None:
        if not await self.can_access(conversation_id, user):
            raise ChatError("Conversation not found")

    async def booking_conversation(self, booking_id: UUID, user: User) -> ConversationResponse:
        booking = await self.session.get(Booking, booking_id)
        guide = await self.session.get(GuideProfile, booking.guide_id) if booking else None
        if not booking or not guide or user.id not in {booking.traveller_id, guide.user_id}:
            raise ChatError("Booking not found")
        existing = await self.session.scalar(
            select(Conversation).where(Conversation.booking_id == booking.id)
        )
        if existing:
            return await self.response(existing)
        return await self._create(
            ConversationKind.BOOKING, user.id, [booking.traveller_id, guide.user_id], booking.id
        )

    async def direct_conversation(self, recipient: UUID, user: User) -> ConversationResponse:
        if recipient == user.id:
            raise ChatError("Cannot message yourself")
        blocked = await self.session.scalar(
            select(UserBlock.id).where(
                or_(
                    and_(UserBlock.blocker_id == user.id, UserBlock.blocked_id == recipient),
                    and_(UserBlock.blocker_id == recipient, UserBlock.blocked_id == user.id),
                )
            )
        )
        if blocked:
            raise ChatError("Messaging is blocked")
        target = await self.session.get(User, recipient)
        if not target:
            raise ChatError("Recipient not found")
        candidates = list(
            await self.session.scalars(
                select(Conversation)
                .join(ConversationMember)
                .where(
                    Conversation.kind == ConversationKind.DIRECT,
                    ConversationMember.user_id == user.id,
                )
            )
        )
        for item in candidates:
            members = set(
                await self.session.scalars(
                    select(ConversationMember.user_id).where(
                        ConversationMember.conversation_id == item.id
                    )
                )
            )
            if members == {user.id, recipient}:
                return await self.response(item)
        return await self._create(ConversationKind.DIRECT, user.id, [user.id, recipient], None)

    async def _create(
        self, kind: ConversationKind, creator: UUID, members: list[UUID], booking: UUID | None
    ) -> ConversationResponse:
        now = datetime.now(UTC)
        item = Conversation(kind=kind, booking_id=booking, created_by=creator, created_at=now)
        self.session.add(item)
        await self.session.flush()
        self.session.add_all(
            [
                ConversationMember(conversation_id=item.id, user_id=x, joined_at=now, muted=False)
                for x in set(members)
            ]
        )
        await self.session.flush()
        return await self.response(item)

    async def response(self, item: Conversation) -> ConversationResponse:
        members = list(
            await self.session.scalars(
                select(ConversationMember.user_id).where(
                    ConversationMember.conversation_id == item.id
                )
            )
        )
        return ConversationResponse(
            id=item.id,
            kind=item.kind,
            booking_id=item.booking_id,
            member_ids=members,
            created_at=item.created_at,
            last_message_at=item.last_message_at,
        )

    async def list_conversations(self, user: User) -> list[ConversationResponse]:
        statement = select(Conversation).order_by(
            Conversation.last_message_at.desc().nullslast(), Conversation.created_at.desc()
        )
        if not await self.is_privileged(user.id):
            statement = statement.join(ConversationMember).where(
                ConversationMember.user_id == user.id
            )
        return [await self.response(x) for x in await self.session.scalars(statement)]

    async def send(
        self, conversation_id: UUID, user: User, client_id: UUID, body: str
    ) -> MessageResponse:
        await self.require_access(conversation_id, user)
        if await self.is_privileged(user.id) and not await self.session.scalar(
            select(ConversationMember.user_id).where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user.id,
            )
        ):
            raise ChatError("Support access is read-only")
        existing = await self.session.scalar(
            select(Message).where(
                Message.sender_id == user.id, Message.client_message_id == client_id
            )
        )
        if existing:
            return await self.message_response(existing, user.id)
        members = list(
            await self.session.scalars(
                select(ConversationMember.user_id).where(
                    ConversationMember.conversation_id == conversation_id
                )
            )
        )
        blocked = await self.session.scalar(
            select(UserBlock.id).where(
                UserBlock.blocker_id.in_(members), UserBlock.blocked_id.in_(members)
            )
        )
        if blocked:
            raise ChatError("Messaging is blocked")
        now = datetime.now(UTC)
        item = Message(
            conversation_id=conversation_id,
            sender_id=user.id,
            client_message_id=client_id,
            kind=MessageKind.TEXT,
            body=mask_contact_details(body),
            created_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        self.session.add_all(
            [
                MessageReceipt(
                    conversation_id=conversation_id,
                    message_id=item.id,
                    user_id=x,
                    delivered_at=None,
                    read_at=None,
                )
                for x in members
                if x != user.id
            ]
        )
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation
        conversation.last_message_at = now
        for recipient in members:
            if recipient != user.id:
                self.session.add(
                    NotificationOutbox(
                        user_id=recipient,
                        event_type="chat.message",
                        payload_json=json.dumps(
                            {
                                "conversation_id": str(conversation_id),
                                "message_id": str(item.id),
                                "deep_link": f"localmate://chats/{conversation_id}",
                            }
                        ),
                        created_at=now,
                    )
                )
        await self.session.flush()
        await self.publish(item)
        return await self.message_response(item, user.id)

    async def publish(self, item: Message) -> None:
        try:
            redis = Redis.from_url(self.settings.redis_url, decode_responses=True)
            await redis.publish(
                f"chat:{item.conversation_id}",
                json.dumps(
                    {
                        "type": "message",
                        "message_id": str(item.id),
                        "conversation_id": str(item.conversation_id),
                    }
                ),
            )
            await redis.aclose()
        except Exception:
            return

    async def history(
        self, conversation_id: UUID, user: User, before: datetime | None, limit: int
    ) -> list[MessageResponse]:
        await self.require_access(conversation_id, user)
        statement = select(Message).where(
            Message.conversation_id == conversation_id, Message.deleted_at.is_(None)
        )
        if before:
            statement = statement.where(Message.created_at < before)
        rows = list(
            await self.session.scalars(
                statement.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit)
            )
        )
        return [await self.message_response(x, user.id) for x in rows]

    async def message_response(self, item: Message, user_id: UUID) -> MessageResponse:
        receipt = await self.session.get(MessageReceipt, (item.conversation_id, item.id, user_id))
        return MessageResponse(
            id=item.id,
            conversation_id=item.conversation_id,
            sender_id=item.sender_id,
            client_message_id=item.client_message_id,
            kind=item.kind,
            body=item.body,
            created_at=item.created_at,
            delivered_at=receipt.delivered_at if receipt else None,
            read_at=receipt.read_at if receipt else None,
        )

    async def receipt(
        self, conversation_id: UUID, message_id: UUID, user: User, read: bool
    ) -> None:
        await self.require_access(conversation_id, user)
        receipt = await self.session.get(MessageReceipt, (conversation_id, message_id, user.id))
        if not receipt:
            raise ChatError("Receipt not found")
        now = datetime.now(UTC)
        receipt.delivered_at = receipt.delivered_at or now
        receipt.read_at = now if read else receipt.read_at

    async def block(self, blocker: UUID, blocked: UUID) -> None:
        if blocker == blocked:
            raise ChatError("Cannot block yourself")
        existing = await self.session.scalar(
            select(UserBlock.id).where(
                UserBlock.blocker_id == blocker, UserBlock.blocked_id == blocked
            )
        )
        if not existing:
            self.session.add(
                UserBlock(blocker_id=blocker, blocked_id=blocked, created_at=datetime.now(UTC))
            )

    async def report(self, message_id: UUID, user: User, reason: str, details: str | None) -> None:
        message = await self.session.get(Message, message_id)
        if not message:
            raise ChatError("Message not found")
        await self.require_access(message.conversation_id, user)
        self.session.add(
            MessageReport(
                message_id=message.id,
                reporter_id=user.id,
                reason=reason,
                details=details,
                status=ReportStatus.OPEN,
                created_at=datetime.now(UTC),
            )
        )

    async def enforce_retention(self, now: datetime | None = None) -> int:
        cutoff = (now or datetime.now(UTC)) - timedelta(days=self.settings.message_retention_days)
        rows = list(
            await self.session.scalars(
                select(Message)
                .where(Message.created_at < cutoff, Message.deleted_at.is_(None))
                .with_for_update(skip_locked=True)
            )
        )
        for item in rows:
            item.body = None
            item.deleted_at = now or datetime.now(UTC)
        return len(rows)
