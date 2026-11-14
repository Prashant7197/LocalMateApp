import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.ai.provider import AIProvider, ai_provider
from localmate.modules.ai.schemas import (
    ActionResponse,
    AssistantMessageRequest,
    AssistantResponse,
    ChatRequest,
    FeedbackRequest,
    GenerateRequest,
    GenerateResponse,
    MessageResponse,
    RegenerateRequest,
)
from localmate.modules.ai.service import AIAssistantService, AIError
from localmate.modules.ai.unified_service import UnifiedTravelAssistant

router = APIRouter(prefix="/ai", tags=["AI travel assistant"])


def provider(settings: Annotated[Settings, Depends(get_settings)]) -> AIProvider:
    return ai_provider(settings)


def service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    model: Annotated[AIProvider, Depends(provider)],
) -> AIAssistantService:
    return AIAssistantService(session, settings, model)


def unified_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    model: Annotated[AIProvider, Depends(provider)],
) -> UnifiedTravelAssistant:
    return UnifiedTravelAssistant(session, settings, model)


@router.post("/assistant/messages", response_model=AssistantResponse, status_code=201)
async def assistant_message(
    body: AssistantMessageRequest,
    user: CurrentUser,
    assistant: Annotated[UnifiedTravelAssistant, Depends(unified_service)],
) -> AssistantResponse:
    try:
        return await assistant.respond(user, body)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.post(
    "/assistant/conversations/{conversation_id}/messages", response_model=AssistantResponse
)
async def assistant_follow_up(
    conversation_id: UUID,
    body: AssistantMessageRequest,
    user: CurrentUser,
    assistant: Annotated[UnifiedTravelAssistant, Depends(unified_service)],
) -> AssistantResponse:
    try:
        return await assistant.respond(user, body, conversation_id)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.post("/assistant/messages/stream")
async def assistant_message_stream(
    body: AssistantMessageRequest,
    user: CurrentUser,
    assistant: Annotated[UnifiedTravelAssistant, Depends(unified_service)],
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            result = await assistant.respond(user, body)
            payload = result.model_dump_json()
            for offset in range(0, len(result.message), 80):
                yield f"event: token\ndata: {json.dumps(result.message[offset : offset + 80])}\n\n"
            yield f"event: structured\ndata: {payload}\n\n"
            yield "event: done\ndata: {}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'detail': str(exc)})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


def rejected(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


@router.post("/itineraries", response_model=GenerateResponse, status_code=201)
async def generate(
    body: GenerateRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> GenerateResponse:
    try:
        return await assistant.generate(user, body)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.post("/itineraries/stream")
async def generate_stream(
    body: GenerateRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            result = await assistant.generate(user, body)
            payload = result.model_dump_json()
            for offset in range(0, len(payload), 256):
                yield f"event: chunk\ndata: {json.dumps(payload[offset : offset + 256])}\n\n"
            yield f"event: complete\ndata: {payload}\n\n"
        except Exception as exc:
            yield f"event: error\ndata: {json.dumps({'detail': str(exc)})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@router.post("/conversations/{conversation_id}/messages", response_model=GenerateResponse)
async def chat(
    conversation_id: UUID,
    body: ChatRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> GenerateResponse:
    try:
        return await assistant.chat(conversation_id, user, body.message)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.get("/conversations/{conversation_id}/messages")
async def history(
    conversation_id: UUID,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict[str, object]]:
    try:
        items = await assistant.history(conversation_id, user)
    except AIError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [
        {
            "id": item.id,
            "role": item.role,
            "content": json.loads(item.content_json),
            "created_at": item.created_at,
        }
        for item in items[-limit:]
    ]


@router.post(
    "/conversations/{conversation_id}/days/{day_index}/regenerate",
    response_model=GenerateResponse,
)
async def regenerate_day(
    conversation_id: UUID,
    day_index: int,
    body: RegenerateRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> GenerateResponse:
    try:
        return await assistant.regenerate_day(conversation_id, day_index, user, body.instruction)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.post(
    "/conversations/{conversation_id}/items/{item_id}/regenerate",
    response_model=GenerateResponse,
)
async def regenerate_item(
    conversation_id: UUID,
    item_id: str,
    body: RegenerateRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> GenerateResponse:
    try:
        return await assistant.regenerate_item(conversation_id, item_id, user, body.instruction)
    except (AIError, ValueError, RuntimeError) as exc:
        raise rejected(exc) from exc


@router.post("/itineraries/{itinerary_id}/feedback", response_model=MessageResponse)
async def feedback(
    itinerary_id: UUID,
    body: FeedbackRequest,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> MessageResponse:
    try:
        await assistant.feedback(itinerary_id, user, body.rating, body.comment)
    except AIError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return MessageResponse(message="Feedback saved")


@router.post("/actions/{action_id}/confirm", response_model=ActionResponse)
async def confirm_action(
    action_id: UUID,
    user: CurrentUser,
    assistant: Annotated[AIAssistantService, Depends(service)],
) -> ActionResponse:
    try:
        return await assistant.confirm_action(action_id, user)
    except AIError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
