from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class WishlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WishlistResponse(WishlistCreate):
    id: UUID
    created_at: datetime


class SaveStayRequest(BaseModel):
    stay_id: UUID | None = None
    provider: str | None = Field(default=None, max_length=40)
    provider_stay_id: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def one_reference(self) -> "SaveStayRequest":
        local = self.stay_id is not None
        external = bool(self.provider and self.provider_stay_id)
        if local == external:
            raise ValueError("Provide either a LocalMate stay or a provider stay reference")
        return self


class SavedStayResponse(BaseModel):
    id: UUID
    stay_id: UUID | None
    provider: str | None
    provider_stay_id: str | None
    saved_at: datetime
