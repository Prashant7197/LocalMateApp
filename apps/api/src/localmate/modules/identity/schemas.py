from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)
    device_name: str = Field(default="Unknown device", max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    device_name: str = Field(default="Unknown device", max_length=200)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=32)
    device_name: str = Field(default="Unknown device", max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class MessageResponse(BaseModel):
    message: str


class TokenActionRequest(BaseModel):
    token: str = Field(min_length=32)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(TokenActionRequest):
    new_password: str = Field(min_length=12, max_length=128)


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    device_name: str
    ip_address: str | None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime


class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    email_verified: bool
    status: str
    roles: list[str]


class OAuthStartResponse(BaseModel):
    provider: str
    authorization_url: str
    state: str


class OAuthCallbackRequest(BaseModel):
    code: str
    state: str
    device_name: str = Field(default="OAuth device", max_length=200)
