import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from localmate.core.config import Settings


class PaymentProviderError(RuntimeError):
    pass


class WebhookSignatureError(PaymentProviderError):
    pass


@dataclass(frozen=True)
class ProviderResult:
    id: str
    status: str
    client_secret: str | None = None
    failure_code: str | None = None


@dataclass(frozen=True)
class ProviderEvent:
    id: str
    type: str
    object_id: str
    object_status: str
    payload: dict[str, object]


class PaymentProvider(Protocol):
    name: str

    async def authorize(
        self, amount_minor: int, currency: str, reference: str, idempotency_key: str
    ) -> ProviderResult: ...
    async def capture(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult: ...
    async def refund(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult: ...
    async def payout(
        self, account_id: str, amount_minor: int, currency: str, idempotency_key: str
    ) -> ProviderResult: ...
    async def retrieve(self, payment_id: str) -> ProviderResult: ...
    def verify_webhook(self, payload: bytes, signature: str) -> ProviderEvent: ...


class StripeProvider:
    name = "stripe"

    def __init__(self, secret_key: str, webhook_secret: str) -> None:
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret

    async def _post(self, path: str, data: dict[str, object], key: str) -> dict[str, object]:
        async with httpx.AsyncClient(base_url="https://api.stripe.com/v1", timeout=20) as client:
            response = await client.post(
                path, data=data, auth=(self.secret_key, ""), headers={"Idempotency-Key": key}
            )
        if response.is_error:
            raise PaymentProviderError("Stripe request failed")
        return response.json()  # type: ignore[no-any-return]

    async def authorize(
        self, amount_minor: int, currency: str, reference: str, idempotency_key: str
    ) -> ProviderResult:
        value = await self._post(
            "/payment_intents",
            {
                "amount": amount_minor,
                "currency": currency.lower(),
                "capture_method": "manual",
                "metadata[localmate_reference]": reference,
            },
            idempotency_key,
        )
        return ProviderResult(
            str(value["id"]),
            str(value["status"]),
            str(value.get("client_secret")) if value.get("client_secret") else None,
        )

    async def capture(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult:
        value = await self._post(
            f"/payment_intents/{payment_id}/capture",
            {"amount_to_capture": amount_minor},
            idempotency_key,
        )
        return ProviderResult(str(value["id"]), str(value["status"]))

    async def refund(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult:
        value = await self._post(
            "/refunds", {"payment_intent": payment_id, "amount": amount_minor}, idempotency_key
        )
        return ProviderResult(str(value["id"]), str(value["status"]))

    async def payout(
        self, account_id: str, amount_minor: int, currency: str, idempotency_key: str
    ) -> ProviderResult:
        async with httpx.AsyncClient(base_url="https://api.stripe.com/v1", timeout=20) as client:
            response = await client.post(
                "/payouts",
                data={"amount": amount_minor, "currency": currency.lower()},
                auth=(self.secret_key, ""),
                headers={"Idempotency-Key": idempotency_key, "Stripe-Account": account_id},
            )
        if response.is_error:
            raise PaymentProviderError("Stripe payout failed")
        value = response.json()
        return ProviderResult(str(value["id"]), str(value["status"]))

    async def retrieve(self, payment_id: str) -> ProviderResult:
        async with httpx.AsyncClient(base_url="https://api.stripe.com/v1", timeout=20) as client:
            response = await client.get(
                f"/payment_intents/{payment_id}", auth=(self.secret_key, "")
            )
        if response.is_error:
            raise PaymentProviderError("Stripe reconciliation request failed")
        value = response.json()
        return ProviderResult(str(value["id"]), str(value["status"]))

    def verify_webhook(self, payload: bytes, signature: str) -> ProviderEvent:
        parts = dict(part.split("=", 1) for part in signature.split(",") if "=" in part)
        timestamp = parts.get("t")
        received = parts.get("v1")
        if not timestamp or not received or abs(time.time() - int(timestamp)) > 300:
            raise WebhookSignatureError("Invalid or stale Stripe signature")
        expected = hmac.new(
            self.webhook_secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, received):
            raise WebhookSignatureError("Invalid Stripe signature")
        value = json.loads(payload)
        obj = value["data"]["object"]
        return ProviderEvent(
            str(value["id"]), str(value["type"]), str(obj["id"]), str(obj.get("status", "")), value
        )


class RazorpayProvider:
    name = "razorpay"

    def __getattribute__(self, name: str) -> object:
        if name in {"authorize", "capture", "refund", "payout", "retrieve", "verify_webhook"}:
            raise PaymentProviderError("Razorpay adapter is not configured")
        return super().__getattribute__(name)


class LocalPaymentProvider:
    name = "local"

    def __init__(self) -> None:
        self.results: dict[str, str] = {}

    async def authorize(
        self, amount_minor: int, currency: str, reference: str, idempotency_key: str
    ) -> ProviderResult:
        value = f"local_pi_{hashlib.sha256(idempotency_key.encode()).hexdigest()[:20]}"
        self.results[value] = "requires_capture"
        return ProviderResult(value, "requires_capture", f"{value}_secret")

    async def capture(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult:
        self.results[payment_id] = "succeeded"
        return ProviderResult(payment_id, "succeeded")

    async def refund(
        self, payment_id: str, amount_minor: int, idempotency_key: str
    ) -> ProviderResult:
        return ProviderResult(
            f"local_re_{hashlib.sha256(idempotency_key.encode()).hexdigest()[:20]}", "succeeded"
        )

    async def payout(
        self, account_id: str, amount_minor: int, currency: str, idempotency_key: str
    ) -> ProviderResult:
        return ProviderResult(
            f"local_po_{hashlib.sha256(idempotency_key.encode()).hexdigest()[:20]}", "paid"
        )

    async def retrieve(self, payment_id: str) -> ProviderResult:
        return ProviderResult(payment_id, self.results.get(payment_id, "requires_payment_method"))

    def verify_webhook(self, payload: bytes, signature: str) -> ProviderEvent:
        if signature != "local-development-signature":
            raise WebhookSignatureError("Invalid local signature")
        value = json.loads(payload)
        obj = value["data"]["object"]
        return ProviderEvent(
            str(value["id"]), str(value["type"]), str(obj["id"]), str(obj.get("status", "")), value
        )


def payment_provider(settings: Settings) -> PaymentProvider:
    if settings.payment_provider == "stripe":
        if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
            raise PaymentProviderError("Stripe credentials are required")
        return StripeProvider(settings.stripe_secret_key, settings.stripe_webhook_secret)
    if settings.payment_provider == "razorpay":
        return RazorpayProvider()  # type: ignore[return-value]
    return LocalPaymentProvider()
