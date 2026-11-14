from datetime import date, time
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class TravelPreferences(BaseModel):
    destination_id: UUID
    start_date: date
    end_date: date
    budget_minor: int = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    interests: list[str] = Field(min_length=1, max_length=20)
    food_preferences: list[str] = Field(default_factory=list, max_length=20)
    group_size: int = Field(ge=1, le=50)
    mobility_needs: list[str] = Field(default_factory=list, max_length=20)
    travel_pace: Literal["relaxed", "balanced", "fast"]
    language: str = Field(default="en", min_length=2, max_length=16)

    @model_validator(mode="after")
    def valid_dates(self) -> "TravelPreferences":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        if (self.end_date - self.start_date).days > 30:
            raise ValueError("Itineraries are limited to 31 days")
        return self


class SourceCitation(BaseModel):
    source_type: Literal["place", "experience", "guide"]
    source_id: UUID
    title: str


class ItineraryItem(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    start_time: time
    duration_minutes: int = Field(ge=15, le=720)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=1000)
    recommendation_reason: str = Field(min_length=1, max_length=1000)
    opening_hours_note: str = Field(max_length=500)
    travel_minutes_from_previous: int | None = Field(default=None, ge=0, le=300)
    travel_time_verified: bool = False
    estimated_cost_minor: int = Field(ge=0)
    citations: list[SourceCitation] = Field(min_length=1, max_length=5)


class ItineraryDay(BaseModel):
    day_index: int = Field(ge=1, le=31)
    date: date
    theme: str = Field(min_length=1, max_length=160)
    items: list[ItineraryItem] = Field(min_length=1, max_length=12)
    estimated_cost_minor: int = Field(ge=0)


class SuggestedAction(BaseModel):
    action_type: Literal["view_experience", "request_booking", "contact_guide"]
    target_id: UUID
    label: str = Field(min_length=1, max_length=160)
    confirmation_required: Literal[True] = True


class ItineraryOutput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    language: str = Field(min_length=2, max_length=16)
    summary: str = Field(min_length=1, max_length=2000)
    days: list[ItineraryDay] = Field(min_length=1, max_length=31)
    estimated_total_minor: int = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    budget_note: str = Field(max_length=500)
    suggested_actions: list[SuggestedAction] = Field(default_factory=list, max_length=20)


class GenerateRequest(BaseModel):
    preferences: TravelPreferences
    message: str = Field(default="Create my itinerary", min_length=1, max_length=4000)


class GenerateResponse(BaseModel):
    conversation_id: UUID
    itinerary_id: UUID
    itinerary: ItineraryOutput


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class RegenerateRequest(BaseModel):
    instruction: str = Field(default="Improve this selection", min_length=1, max_length=1000)


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=3000)


class ActionResponse(BaseModel):
    action_id: UUID
    status: Literal["confirmation_required", "confirmed"]
    handoff_endpoint: str


class MessageResponse(BaseModel):
    message: str


class TravellerComposition(BaseModel):
    adults: int = Field(default=1, ge=1, le=50)
    children: int = Field(default=0, ge=0, le=50)
    infants: int = Field(default=0, ge=0, le=20)
    seniors: int = Field(default=0, ge=0, le=50)


class AssistantContext(BaseModel):
    destination_id: UUID | None = None
    destination: str | None = Field(default=None, max_length=160)
    start_date: date | None = None
    end_date: date | None = None
    origin_city: str | None = Field(default=None, max_length=160)
    travellers: TravellerComposition | None = None
    budget_minor: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    stay_preferences: list[str] = Field(default_factory=list, max_length=30)
    food_preferences: list[str] = Field(default_factory=list, max_length=30)
    interests: list[str] = Field(default_factory=list, max_length=30)
    mobility_needs: list[str] = Field(default_factory=list, max_length=30)
    transportation_preference: str | None = Field(default=None, max_length=80)
    travel_pace: Literal["relaxed", "balanced", "fast"] = "balanced"
    selected_place_ids: list[UUID] = Field(default_factory=list, max_length=100)
    selected_stay_ids: list[UUID] = Field(default_factory=list, max_length=20)
    selected_guide_ids: list[UUID] = Field(default_factory=list, max_length=20)
    selected_experience_ids: list[UUID] = Field(default_factory=list, max_length=50)
    language: str = Field(default="en", min_length=2, max_length=16)

    @model_validator(mode="after")
    def dates_are_paired(self) -> "AssistantContext":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        return self


class AssistantMessageRequest(BaseModel):
    message: str | None = Field(default=None, max_length=4000)
    voice_transcript: str | None = Field(default=None, max_length=4000)
    context: AssistantContext = Field(default_factory=AssistantContext)

    @model_validator(mode="after")
    def has_input(self) -> "AssistantMessageRequest":
        if bool(self.message) == bool(self.voice_transcript):
            raise ValueError("provide exactly one of message or voice_transcript")
        return self

    @property
    def input_text(self) -> str:
        return self.message or self.voice_transcript or ""


class AssistantSource(BaseModel):
    source_type: Literal[
        "destination", "place", "stay", "guide", "experience", "weather", "booking"
    ]
    source_id: str
    title: str
    provider: str = "LocalMate"
    retrieved_at: str
    real_time: bool = False


class AssistantImage(BaseModel):
    url: str
    alt: str
    attribution: str | None = None
    attribution_url: str | None = None


class AssistantRecommendation(BaseModel):
    kind: Literal["destination", "place", "stay", "guide", "experience"]
    id: UUID
    title: str
    explanation: str
    price_minor: int | None = Field(default=None, ge=0)
    currency: str | None = None
    rating: str | None = None
    availability: Literal["available", "unavailable", "not_checked"] = "not_checked"
    source_id: str
    # Optional presentation fields (additive; older clients can ignore them).
    subtitle: str | None = None
    description: str | None = None
    category: str | None = None
    image: AssistantImage | None = None
    languages: list[str] = Field(default_factory=list)
    specialities: list[str] = Field(default_factory=list)
    destination_slug: str | None = None
    is_demo: bool = False


class AssistantDestination(BaseModel):
    id: UUID
    slug: str
    name: str
    country: str
    summary: str | None = None
    area: str | None = None
    image: AssistantImage | None = None
    is_demo: bool = False


class AssistantTip(BaseModel):
    topic: str
    title: str
    content: str
    verification_status: str
    sources: list[dict[str, str]] = Field(default_factory=list)


class CostEstimate(BaseModel):
    stay_minor: int | None = Field(default=None, ge=0)
    food_minor: int | None = Field(default=None, ge=0)
    activities_minor: int | None = Field(default=None, ge=0)
    transportation_minor: int | None = Field(default=None, ge=0)
    total_minor: int | None = Field(default=None, ge=0)
    currency: str
    is_estimate: Literal[True] = True
    assumptions: list[str]
    unavailable_components: list[str] = Field(default_factory=list)


class StayComparisonItem(BaseModel):
    property_id: UUID
    name: str
    category: str
    rating: str
    amenities: list[str]
    price_minor: int | None = Field(default=None, ge=0)
    currency: str | None = None
    availability: Literal["available", "unavailable", "not_checked"]


class BookingActionPreview(BaseModel):
    action_id: UUID
    action_type: Literal[
        "book_stay", "book_experience", "modify_booking", "cancel_booking", "request_refund"
    ]
    target_id: UUID
    summary: str
    payload: dict[str, Any]
    confirmation_required: Literal[True] = True
    executes_record_change: Literal[False] = False
    handoff_endpoint: str


class AssistantResponse(BaseModel):
    conversation_id: UUID
    language: str
    intent: str
    message: str
    follow_up_questions: list[str] = Field(default_factory=list)
    recommendations: list[AssistantRecommendation] = Field(default_factory=list)
    stay_comparison: list[StayComparisonItem] = Field(default_factory=list)
    itinerary: ItineraryOutput | None = None
    budget: CostEstimate | None = None
    action_previews: list[BookingActionPreview] = Field(default_factory=list)
    sources: list[AssistantSource] = Field(default_factory=list)
    unavailable_real_time_information: list[str] = Field(default_factory=list)
    disclaimers: list[str] = Field(default_factory=list)
    destination: AssistantDestination | None = None
    travel_tips: list[AssistantTip] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
