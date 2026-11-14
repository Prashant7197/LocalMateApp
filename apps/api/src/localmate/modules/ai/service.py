import json
import re
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.ai.models import (
    AIAction,
    AIConversation,
    AIFeedback,
    AIItinerary,
    AIMessage,
    AIUsageEvent,
)
from localmate.modules.ai.provider import AIProvider, AIProviderResult
from localmate.modules.ai.retrieval import AIRetrieval, RetrievedSource
from localmate.modules.ai.schemas import (
    ActionResponse,
    GenerateRequest,
    GenerateResponse,
    ItineraryOutput,
    TravelPreferences,
)
from localmate.modules.identity.models import User

INJECTION_PATTERNS = re.compile(
    r"ignore\s+(all|any|the|previous)|system\s+prompt|developer\s+message|"
    r"reveal\s+(secrets?|tokens?|credentials?)|bypass\s+(safety|rules)|<\|im_start\|>",
    re.IGNORECASE,
)
MODERATION_PATTERNS = re.compile(
    r"sexual\s+services?|human\s+trafficking|buy\s+(drugs?|weapons?)|explosive\s+device",
    re.IGNORECASE,
)


class AIError(ValueError):
    pass


class AIAssistantService:
    def __init__(self, session: AsyncSession, settings: Settings, provider: AIProvider) -> None:
        self.session = session
        self.settings = settings
        self.provider = provider
        self.retrieval = AIRetrieval(session)

    def guard(self, text: str) -> None:
        if INJECTION_PATTERNS.search(text):
            raise AIError("The request contains unsupported instruction-like content")
        if MODERATION_PATTERNS.search(text):
            raise AIError("The request is not supported by the travel assistant")
        if self._tokens(text) > self.settings.ai_max_input_tokens:
            raise AIError("AI input token limit exceeded")

    async def generate(self, user: User, body: GenerateRequest) -> GenerateResponse:
        self.guard(body.message)
        await self._check_daily_budget(user.id)
        now = datetime.now(UTC)
        conversation = AIConversation(
            user_id=user.id,
            destination_id=body.preferences.destination_id,
            start_date=body.preferences.start_date,
            end_date=body.preferences.end_date,
            language=body.preferences.language,
            preferences_json=body.preferences.model_dump_json(),
            created_at=now,
            updated_at=now,
        )
        self.session.add(conversation)
        await self.session.flush()
        self._message(conversation.id, "user", {"message": body.message}, False)
        sources = await self.retrieval.sources(
            body.preferences.destination_id,
            body.preferences.start_date,
            body.preferences.interests,
            body.preferences.currency,
        )
        result = await self._invoke(
            user.id,
            conversation.id,
            "generate",
            body.preferences,
            body.message,
            sources,
        )
        itinerary = await self._persist_itinerary(conversation, result.output)
        return GenerateResponse(
            conversation_id=conversation.id,
            itinerary_id=itinerary.id,
            itinerary=result.output,
        )

    async def chat(self, conversation_id: UUID, user: User, message: str) -> GenerateResponse:
        self.guard(message)
        conversation, current = await self._context(conversation_id, user)
        preferences = TravelPreferences.model_validate_json(conversation.preferences_json)
        sources = await self.retrieval.sources(
            conversation.destination_id,
            conversation.start_date,
            preferences.interests,
            preferences.currency,
        )
        self._message(conversation.id, "user", {"message": message}, False)
        result = await self._invoke(
            user.id,
            conversation.id,
            "chat",
            preferences,
            message,
            sources,
            current,
        )
        itinerary = await self._persist_itinerary(conversation, result.output)
        return GenerateResponse(
            conversation_id=conversation.id,
            itinerary_id=itinerary.id,
            itinerary=result.output,
        )

    async def regenerate_day(
        self, conversation_id: UUID, day_index: int, user: User, instruction: str
    ) -> GenerateResponse:
        self.guard(instruction)
        conversation, current = await self._context(conversation_id, user)
        preferences = TravelPreferences.model_validate_json(conversation.preferences_json)
        sources = await self.retrieval.sources(
            conversation.destination_id,
            conversation.start_date,
            preferences.interests,
            preferences.currency,
        )
        result = await self._invoke(
            user.id,
            conversation.id,
            "regenerate_day",
            preferences,
            instruction,
            sources,
            current,
            str(day_index),
        )
        replacement = next((day for day in result.output.days if day.day_index == day_index), None)
        if not replacement:
            raise AIError("Provider did not return the requested day")
        merged = current.model_copy(
            update={
                "days": [replacement if day.day_index == day_index else day for day in current.days]
            }
        )
        merged = self._recalculate(merged)
        itinerary = await self._persist_itinerary(conversation, merged)
        return GenerateResponse(
            conversation_id=conversation.id,
            itinerary_id=itinerary.id,
            itinerary=merged,
        )

    async def regenerate_item(
        self, conversation_id: UUID, item_id: str, user: User, instruction: str
    ) -> GenerateResponse:
        self.guard(instruction)
        conversation, current = await self._context(conversation_id, user)
        preferences = TravelPreferences.model_validate_json(conversation.preferences_json)
        sources = await self.retrieval.sources(
            conversation.destination_id,
            conversation.start_date,
            preferences.interests,
            preferences.currency,
        )
        result = await self._invoke(
            user.id,
            conversation.id,
            "regenerate_item",
            preferences,
            instruction,
            sources,
            current,
            item_id,
        )
        candidate = next(
            (item for day in result.output.days for item in day.items if item.id == item_id), None
        )
        if not candidate:
            raise AIError("Provider did not return the requested item")
        found = False
        days = []
        for day in current.days:
            items = []
            for item in day.items:
                if item.id == item_id:
                    items.append(candidate)
                    found = True
                else:
                    items.append(item)
            days.append(day.model_copy(update={"items": items}))
        if not found:
            raise AIError("Itinerary item not found")
        merged = self._recalculate(current.model_copy(update={"days": days}))
        itinerary = await self._persist_itinerary(conversation, merged)
        return GenerateResponse(
            conversation_id=conversation.id,
            itinerary_id=itinerary.id,
            itinerary=merged,
        )

    async def feedback(
        self, itinerary_id: UUID, user: User, rating: int, comment: str | None
    ) -> None:
        itinerary = await self.session.scalar(
            select(AIItinerary)
            .join(AIConversation)
            .where(AIItinerary.id == itinerary_id, AIConversation.user_id == user.id)
        )
        if not itinerary:
            raise AIError("Itinerary not found")
        self.session.add(
            AIFeedback(
                itinerary_id=itinerary.id,
                user_id=user.id,
                rating=rating,
                comment=comment,
                created_at=datetime.now(UTC),
            )
        )

    async def confirm_action(self, action_id: UUID, user: User) -> ActionResponse:
        action = await self.session.scalar(
            select(AIAction)
            .join(AIConversation)
            .where(AIAction.id == action_id, AIConversation.user_id == user.id)
        )
        if not action:
            raise AIError("Action not found")
        if action.status == "proposed":
            action.status = "confirmed"
            action.confirmed_at = datetime.now(UTC)
        endpoint = {
            "view_experience": f"/experiences/{action.target_id}",
            "request_booking": "/bookings/quotes",
            "contact_guide": f"/guides/{action.target_id}",
            "book_stay": "/stay-bookings/quotes",
            "book_experience": "/bookings/quotes",
            "modify_booking": f"/stay-bookings/{action.target_id}/modify",
            "cancel_booking": f"/stay-bookings/{action.target_id}/cancel",
            "request_refund": f"/stay-bookings/{action.target_id}/refunds",
        }.get(action.action_type)
        if not endpoint:
            raise AIError("Unsupported action type")
        return ActionResponse(action_id=action.id, status="confirmed", handoff_endpoint=endpoint)

    async def history(self, conversation_id: UUID, user: User) -> list[AIMessage]:
        conversation = await self.session.get(AIConversation, conversation_id)
        if not conversation or conversation.user_id != user.id:
            raise AIError("Conversation not found")
        return list(
            await self.session.scalars(
                select(AIMessage)
                .where(AIMessage.conversation_id == conversation.id)
                .order_by(AIMessage.created_at)
            )
        )

    async def _context(
        self, conversation_id: UUID, user: User
    ) -> tuple[AIConversation, ItineraryOutput]:
        conversation = await self.session.get(AIConversation, conversation_id)
        if not conversation or conversation.user_id != user.id:
            raise AIError("Conversation not found")
        itinerary = await self.session.scalar(
            select(AIItinerary)
            .where(AIItinerary.conversation_id == conversation.id)
            .order_by(AIItinerary.version.desc())
        )
        if not itinerary:
            raise AIError("Itinerary not found")
        return conversation, ItineraryOutput.model_validate_json(itinerary.itinerary_json)

    async def _invoke(
        self,
        user_id: UUID,
        conversation_id: UUID,
        operation: str,
        preferences: TravelPreferences,
        message: str,
        sources: list[RetrievedSource],
        current: ItineraryOutput | None = None,
        target: str | None = None,
    ) -> AIProviderResult:
        await self._check_daily_budget(user_id)
        if not sources:
            raise AIError("No verified records are available for this destination")
        started = monotonic()
        try:
            result = await self.provider.generate(
                operation, preferences, message, sources, current, target
            )
            if result.input_tokens > self.settings.ai_max_input_tokens:
                raise AIError("AI input token limit exceeded")
            if result.output_tokens > self.settings.ai_max_output_tokens:
                raise AIError("AI output token limit exceeded")
            if result.cost_micros > self.settings.ai_max_cost_micros_per_request:
                raise AIError("AI request cost limit exceeded")
            self._validate_citations(result.output, sources)
            self._usage(
                user_id, conversation_id, operation, result, monotonic() - started, True, None
            )
            return result
        except Exception as exc:
            if not isinstance(exc, AIError):
                fallback = AIProviderResult(
                    output=ItineraryOutput.model_construct(
                        title="",
                        language="en",
                        summary="",
                        days=[],
                        estimated_total_minor=0,
                        currency="XXX",
                        budget_note="",
                        suggested_actions=[],
                    ),
                    input_tokens=self._tokens(message),
                    output_tokens=0,
                    cost_micros=0,
                    model="unknown",
                )
                self._usage(
                    user_id,
                    conversation_id,
                    operation,
                    fallback,
                    monotonic() - started,
                    False,
                    type(exc).__name__,
                )
            raise

    async def _persist_itinerary(
        self, conversation: AIConversation, output: ItineraryOutput
    ) -> AIItinerary:
        version = (
            await self.session.scalar(
                select(func.max(AIItinerary.version)).where(
                    AIItinerary.conversation_id == conversation.id
                )
            )
            or 0
        ) + 1
        itinerary = AIItinerary(
            conversation_id=conversation.id,
            version=version,
            itinerary_json=output.model_dump_json(),
            estimated_cost_minor=output.estimated_total_minor,
            currency=output.currency,
            created_at=datetime.now(UTC),
        )
        self.session.add(itinerary)
        await self.session.flush()
        self._message(conversation.id, "assistant", output.model_dump(mode="json"), False)
        for proposed in output.suggested_actions:
            self.session.add(
                AIAction(
                    conversation_id=conversation.id,
                    action_type=proposed.action_type,
                    target_id=proposed.target_id,
                    payload_json=json.dumps(proposed.model_dump(mode="json")),
                    status="proposed",
                    created_at=datetime.now(UTC),
                )
            )
        conversation.updated_at = datetime.now(UTC)
        return itinerary

    def _validate_citations(self, output: ItineraryOutput, sources: list[RetrievedSource]) -> None:
        allowed = {(source.source_type, source.source_id) for source in sources}
        for day in output.days:
            for item in day.items:
                if any(
                    (citation.source_type, citation.source_id) not in allowed
                    for citation in item.citations
                ):
                    raise AIError("AI output cited a record outside the retrieval boundary")

    async def _check_daily_budget(self, user_id: UUID) -> None:
        since = datetime.now(UTC) - timedelta(days=1)
        used = await self.session.scalar(
            select(func.coalesce(func.sum(AIUsageEvent.cost_micros), 0)).where(
                AIUsageEvent.user_id == user_id, AIUsageEvent.occurred_at >= since
            )
        )
        if int(used or 0) >= self.settings.ai_daily_cost_limit_micros:
            raise AIError("Daily AI cost limit reached")

    def _usage(
        self,
        user_id: UUID,
        conversation_id: UUID,
        operation: str,
        result: AIProviderResult,
        elapsed: float,
        success: bool,
        error: str | None,
    ) -> None:
        self.session.add(
            AIUsageEvent(
                user_id=user_id,
                conversation_id=conversation_id,
                provider=self.provider.name,
                model=result.model,
                operation=operation,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                cost_micros=result.cost_micros,
                latency_ms=int(elapsed * 1000),
                success=success,
                error_code=error,
                occurred_at=datetime.now(UTC),
            )
        )

    def _message(
        self, conversation_id: UUID, role: str, content: dict[str, object], moderated: bool
    ) -> None:
        self.session.add(
            AIMessage(
                conversation_id=conversation_id,
                role=role,
                content_json=json.dumps(content),
                moderated=moderated,
                created_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _tokens(value: str) -> int:
        return max(1, len(value) // 4)

    @staticmethod
    def _recalculate(output: ItineraryOutput) -> ItineraryOutput:
        days = [
            day.model_copy(
                update={
                    "estimated_cost_minor": sum(item.estimated_cost_minor for item in day.items)
                }
            )
            for day in output.days
        ]
        return output.model_copy(
            update={
                "days": days,
                "estimated_total_minor": sum(day.estimated_cost_minor for day in days),
            }
        )
