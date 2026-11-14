import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

from localmate.core.config import Settings


@dataclass(frozen=True)
class Room:
    id: str
    url: str


@dataclass(frozen=True)
class RoomToken:
    token: str
    room_url: str
    expires_at: datetime


class ConsultationProvider(Protocol):
    name: str

    async def create_room(self, consultation_id: UUID, expires_at: datetime) -> Room: ...

    async def participant_token(
        self, room_id: str, user_id: UUID, expires_at: datetime
    ) -> RoomToken: ...

    async def end_room(self, room_id: str) -> None: ...

    def verify_webhook(self, payload: bytes, signature: str | None) -> bool: ...


class FakeConsultationProvider:
    name = "fake"

    def __init__(self, secret: str = "local-consultation-webhook") -> None:
        self.secret = secret
        self.ended_rooms: set[str] = set()

    async def create_room(self, consultation_id: UUID, expires_at: datetime) -> Room:
        room_id = f"fake-{consultation_id}-{uuid4().hex[:8]}"
        return Room(room_id, f"https://fake.calls.localmate.test/{room_id}")

    async def participant_token(
        self, room_id: str, user_id: UUID, expires_at: datetime
    ) -> RoomToken:
        value = hmac.new(
            self.secret.encode(),
            f"{room_id}:{user_id}:{expires_at.timestamp()}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return RoomToken(value, f"https://fake.calls.localmate.test/{room_id}", expires_at)

    async def end_room(self, room_id: str) -> None:
        self.ended_rooms.add(room_id)

    def verify_webhook(self, payload: bytes, signature: str | None) -> bool:
        expected = hmac.new(self.secret.encode(), payload, hashlib.sha256).hexdigest()
        return bool(signature and hmac.compare_digest(expected, signature))


class UnconfiguredConsultationProvider(FakeConsultationProvider):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name

    async def create_room(self, consultation_id: UUID, expires_at: datetime) -> Room:
        raise RuntimeError(f"{self.name} consultation provider is not configured")


def consultation_provider(settings: Settings) -> ConsultationProvider:
    if settings.consultation_provider == "fake":
        return FakeConsultationProvider(settings.consultation_webhook_secret)
    return UnconfiguredConsultationProvider(settings.consultation_provider)
