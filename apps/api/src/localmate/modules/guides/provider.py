from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from localmate.core.config import Settings


@dataclass(frozen=True)
class ProviderSubmission:
    reference: str | None
    requires_manual_review: bool


class VerificationProvider(Protocol):
    name: str

    async def submit(self, guide_id: UUID, document_ids: list[UUID]) -> ProviderSubmission: ...


class ManualVerificationProvider:
    name = "manual"

    async def submit(self, guide_id: UUID, document_ids: list[UUID]) -> ProviderSubmission:
        return ProviderSubmission(reference=None, requires_manual_review=True)


def verification_provider(settings: Settings) -> VerificationProvider:
    if settings.verification_provider == "manual":
        return ManualVerificationProvider()
    raise ValueError(f"Unknown verification provider: {settings.verification_provider}")
