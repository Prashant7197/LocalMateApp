import asyncio
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from redis.asyncio import Redis

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.core.security import decode_access_token
from localmate.db.session import async_session_factory
from localmate.modules.chat.models import Message, MessageAttachment, MessageKind
from localmate.modules.chat.schemas import (
    AttachmentResponse,
    BlockCreate,
    BookingConversationCreate,
    ConversationResponse,
    DirectConversationCreate,
    MessageCreate,
    MessageResponse,
    ReceiptUpdate,
    ReportCreate,
)
from localmate.modules.chat.service import ChatError, ChatService
from localmate.modules.guides.storage import object_store
from localmate.modules.identity.repository import IdentityRepository

router = APIRouter(prefix="/chat", tags=["Chat"])


def fail(exc: Exception, status: int = 409) -> HTTPException:
    return HTTPException(status_code=status, detail=str(exc))


@router.post("/conversations/direct", response_model=ConversationResponse, status_code=201)
async def direct(
    body: DirectConversationCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationResponse:
    try:
        return await ChatService(session, settings).direct_conversation(body.recipient_id, user)
    except ChatError as exc:
        raise fail(exc) from exc


@router.post("/conversations/booking", response_model=ConversationResponse, status_code=201)
async def booking(
    body: BookingConversationCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConversationResponse:
    try:
        return await ChatService(session, settings).booking_conversation(body.booking_id, user)
    except ChatError as exc:
        raise fail(exc) from exc


@router.get("/conversations", response_model=list[ConversationResponse])
async def conversations(
    user: CurrentUser, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[ConversationResponse]:
    return await ChatService(session, settings).list_conversations(user)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
async def messages(
    conversation_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[MessageResponse]:
    try:
        return await ChatService(session, settings).history(conversation_id, user, before, limit)
    except ChatError as exc:
        raise fail(exc, 404) from exc


@router.post(
    "/conversations/{conversation_id}/messages", response_model=MessageResponse, status_code=201
)
async def send(
    conversation_id: UUID,
    body: MessageCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    try:
        return await ChatService(session, settings).send(
            conversation_id, user, body.client_message_id, body.body
        )
    except ChatError as exc:
        raise fail(exc) from exc


@router.post("/conversations/{conversation_id}/delivered", status_code=204)
async def delivered(
    conversation_id: UUID,
    body: ReceiptUpdate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    try:
        await ChatService(session, settings).receipt(conversation_id, body.message_id, user, False)
    except ChatError as exc:
        raise fail(exc, 404) from exc


@router.post("/conversations/{conversation_id}/read", status_code=204)
async def read(
    conversation_id: UUID,
    body: ReceiptUpdate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    try:
        await ChatService(session, settings).receipt(conversation_id, body.message_id, user, True)
    except ChatError as exc:
        raise fail(exc, 404) from exc


@router.post("/blocks", status_code=204)
async def block(
    body: BlockCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    await ChatService(session, settings).block(user.id, body.user_id)


@router.delete("/blocks/{user_id}", status_code=204)
async def unblock(user_id: UUID, user: CurrentUser, session: DbSession) -> None:
    from sqlalchemy import delete

    from localmate.modules.chat.models import UserBlock

    await session.execute(
        delete(UserBlock).where(UserBlock.blocker_id == user.id, UserBlock.blocked_id == user_id)
    )


@router.post("/messages/{message_id}/reports", status_code=201)
async def report(
    message_id: UUID,
    body: ReportCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    try:
        await ChatService(session, settings).report(message_id, user, body.reason, body.details)
        return {"reported": True}
    except ChatError as exc:
        raise fail(exc, 404) from exc


@router.post(
    "/conversations/{conversation_id}/attachments",
    response_model=AttachmentResponse,
    status_code=201,
)
async def attachment(
    conversation_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File()],
) -> AttachmentResponse:
    service = ChatService(session, settings)
    try:
        await service.require_access(conversation_id, user)
    except ChatError as exc:
        raise fail(exc, 404) from exc
    allowed = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
        "text/plain",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    if file.content_type not in allowed:
        raise HTTPException(status_code=415, detail="Attachment type not allowed")
    content = await file.read(settings.max_chat_attachment_bytes + 1)
    if len(content) > settings.max_chat_attachment_bytes:
        raise HTTPException(status_code=413, detail="Attachment is too large")
    now = datetime.now(__import__("datetime").UTC)
    message = Message(
        conversation_id=conversation_id,
        sender_id=user.id,
        client_message_id=uuid4(),
        kind=MessageKind.IMAGE if file.content_type.startswith("image/") else MessageKind.DOCUMENT,
        body=None,
        created_at=now,
    )
    session.add(message)
    await session.flush()
    key = f"chat/{conversation_id}/{message.id}/{uuid4().hex}{Path(file.filename or '').suffix}"
    await object_store(settings).put(key, content, file.content_type)
    item = MessageAttachment(
        message_id=message.id,
        object_key=key,
        filename=file.filename or "attachment",
        content_type=file.content_type,
        size_bytes=len(content),
    )
    session.add(item)
    await session.flush()
    await service.publish(message)
    return AttachmentResponse(
        id=item.id,
        message_id=message.id,
        filename=item.filename,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
    )


@router.get("/attachments/{attachment_id}", response_model=AttachmentResponse)
async def attachment_url(
    attachment_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AttachmentResponse:
    item = await session.get(MessageAttachment, attachment_id)
    message = await session.get(Message, item.message_id) if item else None
    if not item or not message:
        raise HTTPException(status_code=404, detail="Attachment not found")
    try:
        await ChatService(session, settings).require_access(message.conversation_id, user)
    except ChatError as exc:
        raise fail(exc, 404) from exc
    url = await object_store(settings).signed_get_url(item.object_key, settings.signed_url_seconds)
    return AttachmentResponse(
        id=item.id,
        message_id=item.message_id,
        filename=item.filename,
        content_type=item.content_type,
        size_bytes=item.size_bytes,
        url=url,
    )


@router.websocket("/ws/{conversation_id}")
async def websocket_chat(
    websocket: WebSocket,
    conversation_id: UUID,
    token: Annotated[str, Query()],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    try:
        claims = decode_access_token(token, settings)
        user_id = UUID(str(claims["sub"]))
        async with async_session_factory() as session:
            user = await IdentityRepository(session).user_by_id(user_id)
            if not user or not await ChatService(session, settings).can_access(
                conversation_id, user
            ):
                await websocket.close(code=4403)
                return
        await websocket.accept()
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        pubsub = redis.pubsub()
        await pubsub.subscribe(f"chat:{conversation_id}")

        async def relay() -> None:
            async for event in pubsub.listen():
                if event["type"] == "message":
                    await websocket.send_text(str(event["data"]))

        async def receive() -> None:
            while True:
                data = await websocket.receive_json()
                async with async_session_factory() as session:
                    current = await IdentityRepository(session).user_by_id(user_id)
                    if not current:
                        raise WebSocketDisconnect()
                    if data.get("type") == "message":
                        await ChatService(session, settings).send(
                            conversation_id,
                            current,
                            UUID(str(data["client_message_id"])),
                            str(data["body"]),
                        )
                        await session.commit()
                    elif data.get("type") in {"delivered", "read"}:
                        await ChatService(session, settings).receipt(
                            conversation_id,
                            UUID(str(data["message_id"])),
                            current,
                            data["type"] == "read",
                        )
                        await session.commit()

        tasks = [asyncio.create_task(relay()), asyncio.create_task(receive())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
    except Exception:
        if websocket.client_state.name != "DISCONNECTED":
            await websocket.close(code=1011)
    finally:
        if "pubsub" in locals():
            await pubsub.aclose()
        if "redis" in locals():
            await redis.aclose()
