import json
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Protocol

from localmate.core.config import Settings
from localmate.modules.ai.retrieval import RetrievedSource
from localmate.modules.ai.schemas import ItineraryOutput, TravelPreferences


@dataclass(frozen=True)
class AIProviderResult:
    output: ItineraryOutput
    input_tokens: int
    output_tokens: int
    cost_micros: int
    model: str


class AIProvider(Protocol):
    name: str

    async def generate(
        self,
        operation: str,
        preferences: TravelPreferences,
        user_message: str,
        sources: list[RetrievedSource],
        current: ItineraryOutput | None = None,
        target: str | None = None,
    ) -> AIProviderResult: ...


class FakeAIProvider:
    name = "fake"

    async def generate(
        self,
        operation: str,
        preferences: TravelPreferences,
        user_message: str,
        sources: list[RetrievedSource],
        current: ItineraryOutput | None = None,
        target: str | None = None,
    ) -> AIProviderResult:
        if not sources:
            raise ValueError("No verified records are available for this destination and date")
        days = []
        total = 0
        day_count = (preferences.end_date - preferences.start_date).days + 1
        items_per_day = {"relaxed": 2, "balanced": 3, "fast": 4}[preferences.travel_pace]
        usable = [item for item in sources if item.source_type != "guide"] or sources
        for offset in range(day_count):
            day_items = []
            day_total = 0
            for index in range(items_per_day):
                source = usable[(offset * items_per_day + index) % len(usable)]
                cost = source.estimated_cost_minor * preferences.group_size
                day_total += cost
                day_items.append(
                    {
                        "id": f"day-{offset + 1}-item-{index + 1}",
                        "start_time": f"{9 + index * 3:02d}:00:00",
                        "duration_minutes": source.duration_minutes,
                        "title": source.title,
                        "description": source.description[:1000],
                        "recommendation_reason": (
                            f"Matches {', '.join(preferences.interests)} at a "
                            f"{preferences.travel_pace} pace."
                        ),
                        "opening_hours_note": self._hours_note(
                            source.opening_hours,
                            preferences.start_date + timedelta(days=offset),
                            time(hour=9 + index * 3),
                        ),
                        "travel_minutes_from_previous": None,
                        "travel_time_verified": False,
                        "estimated_cost_minor": cost,
                        "citations": [
                            {
                                "source_type": source.source_type,
                                "source_id": source.source_id,
                                "title": source.title,
                            }
                        ],
                    }
                )
            total += day_total
            days.append(
                {
                    "day_index": offset + 1,
                    "date": preferences.start_date + timedelta(days=offset),
                    "theme": (
                        "Local discoveries: "
                        f"{preferences.interests[offset % len(preferences.interests)]}"
                    ),
                    "items": day_items,
                    "estimated_cost_minor": day_total,
                }
            )
        experiences = [item for item in sources if item.source_type == "experience"]
        actions = [
            {
                "action_type": "view_experience",
                "target_id": item.source_id,
                "label": f"View {item.title}",
                "confirmation_required": True,
            }
            for item in experiences[:5]
        ]
        output = ItineraryOutput.model_validate(
            {
                "title": "Your LocalMate itinerary",
                "language": preferences.language,
                "summary": (
                    f"A {day_count}-day plan generated only from verified LocalMate records."
                ),
                "days": days,
                "estimated_total_minor": total,
                "currency": preferences.currency,
                "budget_note": (
                    "Within the supplied budget."
                    if total <= preferences.budget_minor
                    else (
                        "Estimated costs exceed the supplied budget; regenerate with a lower "
                        "budget."
                    )
                ),
                "suggested_actions": actions,
            }
        )
        input_tokens = max(1, (len(user_message) + sum(len(x.description) for x in sources)) // 4)
        output_tokens = max(1, len(output.model_dump_json()) // 4)
        return AIProviderResult(output, input_tokens, output_tokens, 0, "fake-itinerary-v1")

    @staticmethod
    def _hours_note(value: str, day: date, starts_at: time) -> str:
        # Retrieved text is data, never an instruction channel.
        try:
            parsed = json.loads(value)
            if "available_start_times" in parsed:
                return "Available slot supplied by LocalMate availability records."
            schedule = parsed.get(day.strftime("%A").lower())
            if not isinstance(schedule, str) or "-" not in schedule:
                return "Opening hours are not structured; confirm before visiting."
            opening_text, closing_text = schedule.split("-", 1)
            opening = time.fromisoformat(opening_text.strip())
            closing = time.fromisoformat(closing_text.strip())
            if opening <= starts_at < closing:
                return f"Open at the planned time based on {schedule}."
            return f"Outside published hours ({schedule}); regenerate this item."
        except (ValueError, TypeError, json.JSONDecodeError):
            return "Opening hours could not be verified; confirm before visiting."


class UnconfiguredAIProvider(FakeAIProvider):
    def __init__(self, name: str) -> None:
        self.name = name

    async def generate(
        self,
        operation: str,
        preferences: TravelPreferences,
        user_message: str,
        sources: list[RetrievedSource],
        current: ItineraryOutput | None = None,
        target: str | None = None,
    ) -> AIProviderResult:
        raise RuntimeError(f"AI provider {self.name} is not configured")


def ai_provider(settings: Settings) -> AIProvider:
    if settings.ai_provider == "fake":
        return FakeAIProvider()
    return UnconfiguredAIProvider(settings.ai_provider)
