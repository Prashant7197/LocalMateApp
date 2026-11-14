import json
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.ai.assistant_tools import (
    ToolRecord,
    TravelAssistantTools,
    knowledge_sources,
)
from localmate.modules.ai.models import AIAction, AIConversation
from localmate.modules.ai.provider import AIProvider
from localmate.modules.ai.schemas import (
    AssistantContext,
    AssistantDestination,
    AssistantImage,
    AssistantMessageRequest,
    AssistantRecommendation,
    AssistantResponse,
    AssistantSource,
    AssistantTip,
    BookingActionPreview,
    CostEstimate,
    StayComparisonItem,
    TravelPreferences,
)
from localmate.modules.ai.service import AIAssistantService, AIError
from localmate.modules.destinations.repository import languages_in
from localmate.modules.identity.models import User

# Knowledge topics attached to each kind of answer, in display order.
TIP_TOPICS: dict[str, tuple[str, ...]] = {
    "overview": ("highlights", "culture", "best_time", "getting_around", "travel_tips"),
    "place": ("highlights", "travel_tips"),
    "guide": ("culture", "languages"),
    "stay": ("getting_around", "travel_tips"),
    "experience": ("local_experiences", "culture"),
    "itinerary": ("best_time", "getting_around", "travel_tips"),
    "budget": ("travel_tips",),
    "on_trip": ("travel_tips",),
}
DEMO_DISCLAIMER = (
    "Records marked as demo are fictional sample data for development: demo guides and "
    "stays are not real, verified or bookable."
)

PRIVATE_DATA = re.compile(
    r"\b(?:\d[ -]?){13,19}\b|\b(?:cvv|cvc|passport|password|one[- ]time password|otp)\b",
    re.IGNORECASE,
)


class UnifiedTravelAssistant:
    """One conversational facade over specialized, read-only travel tools."""

    def __init__(self, session: AsyncSession, settings: Settings, provider: AIProvider) -> None:
        self.session = session
        self.base = AIAssistantService(session, settings, provider)
        self.tools = TravelAssistantTools(session)

    async def respond(
        self, user: User, body: AssistantMessageRequest, conversation_id: UUID | None = None
    ) -> AssistantResponse:
        text = body.input_text
        self.base.guard(text)
        if PRIVATE_DATA.search(text):
            raise AIError("Do not send payment-card, password, one-time-code, or passport data")
        await self.base._check_daily_budget(user.id)
        conversation, context = await self._conversation(user, body.context, conversation_id)
        # Identify the destination (and town) named in the question. A newly named
        # destination replaces the conversation's previous one.
        area: str | None = None
        resolution = await self.tools.resolve(text)
        if resolution:
            area = resolution.area
            if context.destination_id != resolution.destination.id:
                context = context.model_copy(
                    update={
                        "destination_id": resolution.destination.id,
                        "destination": resolution.destination.name,
                    }
                )
                conversation.destination_id = context.destination_id
                conversation.preferences_json = context.model_dump_json()
        intent = self._intent(text)
        languages = languages_in(text)
        missing = self._missing(context, intent)
        destination = await self._destination(context, area)
        if missing:
            highlights: list[ToolRecord] = []
            if destination and intent in {"itinerary", "budget"}:
                # Dates are still needed, but the destination is known: show real highlights.
                highlights = await self._retrieve("overview", context, text, area, languages)
            available = await self.tools.destination_names(limit=12) if destination is None else []
            response = AssistantResponse(
                conversation_id=conversation.id,
                language=context.language,
                intent=intent,
                message=self._missing_message(intent, destination, bool(highlights), available),
                follow_up_questions=missing,
                recommendations=[self._recommendation(item, context) for item in highlights],
                sources=[
                    AssistantSource.model_validate(self.tools.source(item)) for item in highlights
                ],
                destination=destination,
                travel_tips=await self._tips(intent, context) if destination else [],
                suggested_questions=await self._suggestions(intent, destination),
                disclaimers=[
                    "No price, availability, opening hours, review, weather, or safety "
                    "facts were inferred."
                ]
                + ([DEMO_DISCLAIMER] if self._has_demo(highlights, destination) else []),
            )
            self._persist_messages(conversation, text, response)
            return response

        records = await self._retrieve(intent, context, text, area, languages)
        itinerary = None
        if intent == "itinerary":
            assert context.destination_id and context.start_date and context.end_date
            travellers = context.travellers
            preferences = TravelPreferences(
                destination_id=context.destination_id,
                start_date=context.start_date,
                end_date=context.end_date,
                budget_minor=context.budget_minor or 0,
                currency=context.currency or "XXX",
                interests=context.interests or ["local culture"],
                food_preferences=context.food_preferences,
                group_size=(travellers.adults + travellers.children) if travellers else 1,
                mobility_needs=context.mobility_needs,
                travel_pace=context.travel_pace,
                language=context.language,
            )
            itinerary_sources = await self.base.retrieval.sources(
                context.destination_id,
                context.start_date,
                preferences.interests,
                preferences.currency,
            )
            generated = await self.base._invoke(
                user.id,
                conversation.id,
                "assistant_itinerary",
                preferences,
                text,
                itinerary_sources,
            )
            await self.base._persist_itinerary(conversation, generated.output)
            itinerary = generated.output
        recommendations = [self._recommendation(item, context) for item in records]
        sources = [AssistantSource.model_validate(self.tools.source(item)) for item in records]
        comparison = [self._comparison(item) for item in records if item.kind == "stay"][:5]
        budget = (
            self._budget(records, context) if intent in {"budget", "itinerary", "stay"} else None
        )
        previews = await self._action_previews(conversation, intent, context, text)
        unavailable = []
        if intent == "weather":
            unavailable.append(
                "A real-time weather provider is unavailable; no forecast was invented."
            )
        if any(item.kind == "stay" and item.availability == "not_checked" for item in records):
            unavailable.append("Stay availability requires a fresh inventory quote before booking.")
        if itinerary:
            unavailable.append(
                "Travel times are unavailable until a routing provider validates each leg."
            )
        if any(item.kind == "stay" and item.is_demo for item in records):
            unavailable.append("Demo stays have no inventory and cannot be booked.")
        disclaimers = [
            "Costs marked as estimates use only retrieved platform prices; missing "
            "categories remain unavailable.",
            "Booking actions are previews. Only deterministic booking/payment services "
            "can execute them after explicit confirmation.",
        ]
        if self._has_demo(records, destination):
            disclaimers.insert(0, DEMO_DISCLAIMER)
        response = AssistantResponse(
            conversation_id=conversation.id,
            language=context.language,
            intent=intent,
            message=self._compose(intent, records, destination, languages, context.language),
            recommendations=recommendations,
            stay_comparison=comparison,
            itinerary=itinerary,
            budget=budget,
            action_previews=previews,
            sources=sources,
            unavailable_real_time_information=unavailable,
            disclaimers=disclaimers,
            destination=destination,
            travel_tips=await self._tips(intent, context) if destination else [],
            suggested_questions=await self._suggestions(intent, destination),
        )
        self._persist_messages(conversation, text, response)
        return response

    async def _conversation(
        self, user: User, patch: AssistantContext, conversation_id: UUID | None
    ) -> tuple[AIConversation, AssistantContext]:
        now = datetime.now(UTC)
        if conversation_id:
            conversation = await self.session.get(AIConversation, conversation_id)
            if not conversation or conversation.user_id != user.id:
                raise AIError("Conversation not found")
            prior = AssistantContext.model_validate_json(conversation.preferences_json)
            values = prior.model_dump()
            values.update(patch.model_dump(exclude_unset=True))
            context = AssistantContext.model_validate(values)
        else:
            context = patch
            conversation = AIConversation(
                user_id=user.id,
                language=context.language,
                preferences_json=context.model_dump_json(),
                created_at=now,
                updated_at=now,
            )
            self.session.add(conversation)
            await self.session.flush()
        # A client may submit a destination name from autocomplete. Resolve only an
        # exact published LocalMate destination; ambiguous text remains a follow-up.
        if context.destination_id is None and context.destination:
            candidates = await self.tools.destinations(context.destination, limit=3)
            match = next(
                (
                    item
                    for item in candidates
                    if item.title.casefold() == context.destination.casefold()
                ),
                None,
            )
            if match:
                context = context.model_copy(update={"destination_id": match.id})
        conversation.destination_id = context.destination_id
        conversation.start_date = context.start_date
        conversation.end_date = context.end_date
        conversation.language = context.language
        conversation.preferences_json = context.model_dump_json()
        conversation.updated_at = now
        return conversation, context

    async def _retrieve(
        self,
        intent: str,
        context: AssistantContext,
        text: str,
        area: str | None = None,
        languages: list[str] | None = None,
    ) -> list[ToolRecord]:
        if intent == "destination":
            return await self.tools.destinations(None)
        if intent == "weather":
            return []
        if intent == "guide":
            guides = await self.tools.guides(10, context.destination_id, languages or [])
            if area:
                local = [
                    g for g in guides if g.subtitle and area.casefold() in g.subtitle.casefold()
                ]
                guides = local or guides
            return guides
        assert context.destination_id is not None
        destination_id = context.destination_id
        if intent in {"stay", "booking"}:
            stays = await self.tools.stays(destination_id, area=area)
            return stays or (await self.tools.stays(destination_id) if area else [])
        if intent == "experience":
            return await self.tools.experiences(destination_id, area=area)
        if intent in {"itinerary", "budget", "on_trip"}:
            places = await self.tools.places(destination_id, None, 8, area=area)
            experiences = await self.tools.experiences(destination_id, 6, area=area)
            stays = await self.tools.stays(destination_id, 4)
            return places + experiences + stays
        if intent == "overview":
            places = await self.tools.places(destination_id, None, 6, area=area)
            guides = await self.tools.guides(4, destination_id)
            stays = await self.tools.stays(destination_id, 4, area=area)
            experiences = await self.tools.experiences(destination_id, 4, area=area)
            return places + guides + stays + experiences
        places = await self.tools.places(destination_id, None, 40, area=area)
        named = [p for p in places if p.title.casefold() in text.casefold()]
        return named or places[:10]

    @staticmethod
    def _intent(text: str) -> str:
        value = text.casefold()
        rules = (
            ("booking", ("book", "cancel", "modify", "refund")),
            ("weather", ("weather", "forecast")),
            (
                "itinerary",
                (
                    "itinerary", "day-by-day", "plan my trip", "travel plan", "trip plan",
                    "plan a ", "day trip", "-day", "days in", "weekend trip",
                ),
            ),
            ("budget", ("budget", "cost")),
            ("stay", ("hotel", "hostel", "stay", "accommodation", "compare", "resort", "homestay")),
            ("guide", ("guide",)),
            ("experience", ("tour", "experience", "activity")),
            ("on_trip", ("near me", "on trip", "right now")),
            ("destination", ("where should", "destination")),
            (
                "overview",
                (
                    "tell me about", "what can i do", "things to do", "discover", "explore",
                    "overview", "introduce", "about ",
                ),
            ),
        )  # fmt: skip
        return next(
            (intent for intent, words in rules if any(word in value for word in words)), "place"
        )

    @staticmethod
    def _missing(context: AssistantContext, intent: str) -> list[str]:
        questions = []
        # Guides can be searched across all destinations (e.g. by language alone).
        if not context.destination_id and intent not in {"destination", "guide"}:
            questions.append("Which destination are you considering?")
        # Browsing stays needs no dates; quoting, budgets and itineraries do.
        if intent in {"itinerary", "budget", "booking", "weather"} and not (
            context.start_date and context.end_date
        ):
            questions.append("What are your trip or stay dates?")
        if intent in {"itinerary", "budget", "booking"} and not context.travellers:
            questions.append("How many adults, children, infants, and seniors are travelling?")
        if intent == "budget" and not context.currency:
            questions.append("Which currency should I use for the estimate?")
        return questions

    @staticmethod
    def _recommendation(item: ToolRecord, context: AssistantContext) -> AssistantRecommendation:
        matches = context.interests + context.stay_preferences + context.food_preferences
        if item.is_demo:
            reason = "Fictional demo record from LocalMate sample data"
            if item.kind == "place":
                reason = "Real place, stored as LocalMate sample data with a sourced image"
        else:
            reason = "Retrieved from verified LocalMate records"
        if matches:
            reason += f" and considered your preferences: {', '.join(matches[:4])}"
        image = item.image
        return AssistantRecommendation(
            kind=item.kind,
            id=item.id,
            title=item.title,
            explanation=reason + ".",
            price_minor=item.price_minor,
            currency=item.currency,
            rating=item.rating,
            availability=item.availability,
            source_id=str(item.id),
            subtitle=item.subtitle,
            description=item.description or None,
            category=item.category,
            image=AssistantImage(**image.model_dump()) if image else None,
            languages=list(item.languages),
            specialities=list(item.specialities),
            destination_slug=item.destination_slug,
            is_demo=item.is_demo,
        )

    # --------------------------------------------------------- composition

    async def _destination(
        self, context: AssistantContext, area: str | None
    ) -> AssistantDestination | None:
        if context.destination_id is None:
            return None
        summary = await self.tools.destination_summary(context.destination_id)
        if summary is None:
            return None
        cover = summary.cover
        return AssistantDestination(
            id=summary.id,
            slug=summary.slug,
            name=summary.name,
            country=summary.country,
            summary=summary.summary,
            area=area,
            image=AssistantImage(**cover.model_dump()) if cover else None,
            is_demo=summary.is_demo,
        )

    async def _tips(self, intent: str, context: AssistantContext) -> list[AssistantTip]:
        topics = TIP_TOPICS.get(intent)
        if not topics or context.destination_id is None:
            return []
        items = await self.tools.knowledge(context.destination_id, topics)
        return [
            AssistantTip(
                topic=item.topic,
                title=item.title,
                content=item.content,
                verification_status=item.verification_status,
                sources=knowledge_sources(item),
            )
            for item in items
        ]

    async def _suggestions(
        self, intent: str, destination: AssistantDestination | None
    ) -> list[str]:
        if destination is None:
            names = await self.tools.destination_names()
            return [f"Tell me about {name}" for name in names] + ["Find guides who speak English"]
        name = destination.area or destination.name
        options = {
            "overview": f"Tell me about {destination.name}",
            "place": f"What places should I visit in {name}?",
            "guide": f"Find local guides in {destination.name}",
            "stay": f"Show stays in {name}",
            "experience": f"What local experiences can I try in {name}?",
            "itinerary": f"Plan a three-day trip to {destination.name}",
        }
        return [question for key, question in options.items() if key != intent][:4]

    @staticmethod
    def _has_demo(records: list[ToolRecord], destination: AssistantDestination | None) -> bool:
        return any(item.is_demo for item in records) or bool(destination and destination.is_demo)

    @staticmethod
    def _missing_message(
        intent: str,
        destination: AssistantDestination | None,
        has_highlights: bool,
        available: list[str] | None = None,
    ) -> str:
        if destination is None and intent != "destination" and available is not None:
            if not available:
                return (
                    "No LocalMate destinations are published yet, so I can't use platform records."
                )
            names = (
                ", ".join(available[:-1]) + f" and {available[-1]}"
                if len(available) > 1
                else available[0]
            )
            return (
                "I couldn't match a LocalMate destination in your question. "
                f"Destinations currently available: {names}."
            )
        if destination and has_highlights:
            return (
                f"To plan this for {destination.name} I need your dates and group size. "
                "Meanwhile, here are highlights from LocalMate records."
            )
        return "I need a few trip details before I can use live platform records."

    def _compose(
        self,
        intent: str,
        records: list[ToolRecord],
        destination: AssistantDestination | None,
        languages: list[str],
        language: str,
    ) -> str:
        if language != "en":
            return self._message(intent, len(records), language)
        count: dict[str, int] = {}
        for item in records:
            count[item.kind] = count.get(item.kind, 0) + 1
        where = (destination.area or destination.name) if destination else None
        speaking = f" who speak {' and '.join(languages)}" if languages else ""
        if not records:
            subject = {
                "guide": f"local guides{speaking}",
                "stay": "stays",
                "experience": "experiences",
                "place": "places",
            }.get(intent, "records")
            scope = f" for {where}" if where else ""
            if intent == "weather":
                return "I can't provide a forecast: no real-time weather provider is connected."
            return (
                f"No matching sample or verified {subject}{scope} are currently available in "
                "LocalMate."
            )
        parts: list[str] = []
        if intent == "overview" and destination:
            heading = (
                destination.name
                if destination.name == destination.country
                else f"{destination.name}, {destination.country}"
            )
            parts.append(f"{heading}. {destination.summary or ''}".strip())
        labels = {
            "place": ("place to visit", "places to visit"),
            "guide": (f"local guide{speaking}", f"local guides{speaking}"),
            "stay": ("stay", "stays"),
            "experience": ("experience", "experiences"),
            "destination": ("destination", "destinations"),
        }
        found = [
            f"{count[kind]} {labels[kind][0] if count[kind] == 1 else labels[kind][1]}"
            for kind in ("place", "guide", "stay", "experience", "destination")
            if count.get(kind)
        ]
        summary = ", ".join(found[:-1]) + f" and {found[-1]}" if len(found) > 1 else found[0]
        parts.append(f"I found {summary}{f' in {where}' if where else ''} in LocalMate records.")
        if any(item.is_demo for item in records):
            parts.append("Some results are demo sample data and are labelled as such.")
        return " ".join(parts)

    @staticmethod
    def _comparison(item: ToolRecord) -> StayComparisonItem:
        return StayComparisonItem(
            property_id=item.id,
            name=item.title,
            category=item.category or "other",
            rating=item.rating or "unrated",
            amenities=list(item.amenities),
            price_minor=item.price_minor,
            currency=item.currency,
            availability=item.availability,
        )

    @staticmethod
    def _budget(records: list[ToolRecord], context: AssistantContext) -> CostEstimate:
        travellers = (
            context.travellers.adults + context.travellers.children if context.travellers else 1
        )
        nights = (
            (context.end_date - context.start_date).days
            if context.start_date and context.end_date
            else 0
        )
        stay_prices = [
            x.price_minor for x in records if x.kind == "stay" and x.price_minor is not None
        ]
        activity_prices = [
            x.price_minor for x in records if x.kind == "experience" and x.price_minor is not None
        ]
        stay = min(stay_prices) * nights if stay_prices and nights else None
        activities = sum(activity_prices[:3]) * travellers if activity_prices else None
        known = [x for x in (stay, activities) if x is not None]
        return CostEstimate(
            stay_minor=stay,
            activities_minor=activities,
            total_minor=sum(known) if known else None,
            currency=context.currency or (next((x.currency for x in records if x.currency), "XXX")),
            assumptions=[
                "Lowest retrieved nightly stay price was used",
                "Up to three retrieved experiences were included",
            ],
            unavailable_components=["food", "transportation"],
        )

    async def _action_previews(
        self, conversation: AIConversation, intent: str, context: AssistantContext, text: str
    ) -> list[BookingActionPreview]:
        if intent != "booking":
            return []
        target = context.selected_stay_ids + context.selected_experience_ids
        if not target:
            return []
        action_type = (
            "cancel_booking"
            if "cancel" in text.casefold()
            else "modify_booking"
            if "modify" in text.casefold()
            else "book_stay"
        )
        action = AIAction(
            conversation_id=conversation.id,
            action_type=action_type,
            target_id=target[0],
            payload_json=json.dumps(
                {
                    "target_id": str(target[0]),
                    "dates": [str(context.start_date), str(context.end_date)],
                }
            ),
            status="proposed",
            created_at=datetime.now(UTC),
        )
        self.session.add(action)
        await self.session.flush()
        endpoint = (
            "/stay-bookings/quotes"
            if action_type == "book_stay"
            else f"/stay-bookings/{target[0]}/{action_type.split('_')[0]}"
        )
        return [
            BookingActionPreview(
                action_id=action.id,
                action_type=action_type,
                target_id=target[0],
                summary=f"Preview {action_type.replace('_', ' ')}; no record has been changed.",
                payload=json.loads(action.payload_json),
                handoff_endpoint=endpoint,
            )
        ]

    def _persist_messages(
        self, conversation: AIConversation, text: str, response: AssistantResponse
    ) -> None:
        self.base._message(conversation.id, "user", {"message": text}, False)
        self.base._message(conversation.id, "assistant", response.model_dump(mode="json"), False)

    @staticmethod
    def _message(intent: str, count: int, language: str) -> str:
        messages = {
            "fr": f"J’ai trouvé {count} résultats vérifiés.",
            "hi": f"मुझे {count} सत्यापित परिणाम मिले।",
        }
        return messages.get(
            language, f"I found {count} verified result{'s' if count != 1 else ''}."
        )
