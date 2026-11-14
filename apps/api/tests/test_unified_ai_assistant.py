from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.ai.models import AIAction, AIConversation, AIMessage, AIUsageEvent
from localmate.modules.ai.provider import FakeAIProvider
from localmate.modules.ai.schemas import AssistantContext, AssistantMessageRequest
from localmate.modules.ai.service import AIError
from localmate.modules.ai.unified_service import UnifiedTravelAssistant
from localmate.modules.identity.models import AccountStatus, User


@pytest.mark.asyncio
async def test_fake_assistant_collects_context_without_inventing_facts() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        AIConversation.__table__,
        AIMessage.__table__,
        AIAction.__table__,
        AIUsageEvent.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    user = User(
        id=uuid4(),
        email="assistant@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add(user)
        await session.flush()
        assistant = UnifiedTravelAssistant(
            session, Settings(environment="test", ai_provider="fake"), FakeAIProvider()
        )

        # This unit test creates only identity/AI tables (no PostGIS destinations), so
        # the destination lookups are stubbed to "nothing found".
        async def no_destination(_: str) -> None:
            return None

        async def no_names(limit: int = 3) -> list[str]:
            return []

        assistant.tools.resolve = no_destination  # type: ignore[method-assign]
        assistant.tools.destination_names = no_names  # type: ignore[method-assign]
        result = await assistant.respond(
            user,
            AssistantMessageRequest(
                message="Plan my itinerary", context=AssistantContext(language="fr")
            ),
        )
        assert result.language == "fr"
        assert len(result.follow_up_questions) == 3
        assert not result.recommendations
        assert not result.sources
        assert "inferred" in result.disclaimers[0]
        with pytest.raises(AIError, match="payment-card"):
            await assistant.respond(
                user, AssistantMessageRequest(voice_transcript="My card is 4111 1111 1111 1111")
            )
    await engine.dispose()


@pytest.mark.parametrize(
    ("question", "intent"),
    [
        ("Tell me about Uttarakhand.", "overview"),
        ("What can I do in Thailand?", "overview"),
        ("Explore Uttarakhand", "overview"),
        ("What places should I visit in London?", "place"),
        ("Suggest places to visit in Mussoorie.", "place"),
        ("Find local guides in Uttarakhand.", "guide"),
        ("Show me guides who speak English.", "guide"),
        ("Find hotels in London.", "stay"),
        ("What local experiences can I try in Bangkok?", "experience"),
        ("Plan a three-day trip to Uttarakhand.", "itinerary"),
        ("Suggest a travel plan for three days in Uttarakhand", "itinerary"),
        ("Plan my itinerary", "itinerary"),
        ("What's the weather in London?", "weather"),
    ],
)
def test_destination_questions_map_to_retrieval_intents(question: str, intent: str) -> None:
    assert UnifiedTravelAssistant._intent(question) == intent


def test_browsing_needs_no_dates_but_planning_does() -> None:
    known = AssistantContext(destination_id=uuid4())
    assert UnifiedTravelAssistant._missing(known, "stay") == []
    assert UnifiedTravelAssistant._missing(known, "overview") == []
    assert UnifiedTravelAssistant._missing(AssistantContext(), "guide") == []
    planning = UnifiedTravelAssistant._missing(known, "itinerary")
    assert "What are your trip or stay dates?" in planning
    assert UnifiedTravelAssistant._missing(AssistantContext(), "place") == [
        "Which destination are you considering?"
    ]


def test_languages_are_recognised_as_whole_words() -> None:
    from localmate.modules.destinations.repository import languages_in

    assert languages_in("guides who speak English and Thai") == ["English", "Thai"]
    assert languages_in("Thailand trip") == []


def test_voice_ready_input_requires_exactly_one_channel() -> None:
    request = AssistantMessageRequest(voice_transcript="मुझे एक शांत यात्रा चाहिए")
    assert request.input_text.startswith("मुझे")
    with pytest.raises(ValueError, match="exactly one"):
        AssistantMessageRequest(message="hello", voice_transcript="hello")
