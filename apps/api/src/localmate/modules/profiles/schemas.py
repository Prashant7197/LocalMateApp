from pydantic import BaseModel, Field


class TravellerProfileUpsert(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    bio: str | None = Field(default=None, max_length=2000)
    home_city: str | None = Field(default=None, max_length=120)
    languages: list[str] = Field(default_factory=list, max_length=20)
    interests: list[str] = Field(default_factory=list, max_length=50)
    travel_style: str | None = Field(default=None, max_length=80)
    accessibility_needs: str | None = Field(default=None, max_length=1000)


class TravellerProfileResponse(TravellerProfileUpsert):
    pass


class GuideApplicationUpsert(BaseModel):
    legal_name: str = Field(min_length=2, max_length=160)
    city: str = Field(min_length=1, max_length=120)
    languages: list[str] = Field(min_length=1, max_length=20)
    expertise: list[str] = Field(min_length=1, max_length=30)
    biography: str = Field(min_length=50, max_length=5000)


class GuideApplicationResponse(GuideApplicationUpsert):
    status: str
