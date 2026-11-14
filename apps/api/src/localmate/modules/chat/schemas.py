from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from localmate.modules.chat.models import ConversationKind, MessageKind


class DirectConversationCreate(BaseModel):
    recipient_id: UUID


class BookingConversationCreate(BaseModel):
    booking_id: UUID


class ConversationResponse(BaseModel):
    id: UUID
    kind: ConversationKind
    booking_id: UUID | None
    member_ids: list[UUID]
    created_at: datetime
    last_message_at: datetime | None


class MessageCreate(BaseModel):
    client_message_id: UUID
    body: str = Field(min_length=1, max_length=5000)


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_id: UUID
    client_message_id: UUID
    kind: MessageKind
    body: str | None
    created_at: datetime
    delivered_at: datetime | None = None
    read_at: datetime | None = None


class ReceiptUpdate(BaseModel):
    message_id: UUID


class ReportCreate(BaseModel):
    reason: str = Field(pattern="^(harassment|spam|fraud|unsafe|personal_information|other)$")
    details: str | None = Field(default=None, max_length=2000)


class BlockCreate(BaseModel):
    user_id: UUID


class AttachmentResponse(BaseModel):
    id: UUID
    message_id: UUID
    filename: str
    content_type: str
    size_bytes: int
    url: str | None = None
