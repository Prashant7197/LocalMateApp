from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OAuthPrincipal:
    subject: str
    email: str
    email_verified: bool


class OAuthProvider(Protocol):
    name: str

    def authorization_url(self, state: str) -> str: ...

    async def exchange(self, code: str) -> OAuthPrincipal: ...


class GoogleOAuthProvider:
    name = "google"

    def authorization_url(self, state: str) -> str:
        return f"https://accounts.google.com/o/oauth2/v2/auth?state={state}"

    async def exchange(self, code: str) -> OAuthPrincipal:
        raise NotImplementedError("Configure a Google OAuth adapter")


class AppleOAuthProvider:
    name = "apple"

    def authorization_url(self, state: str) -> str:
        return f"https://appleid.apple.com/auth/authorize?state={state}"

    async def exchange(self, code: str) -> OAuthPrincipal:
        raise NotImplementedError("Configure an Apple OAuth adapter")
