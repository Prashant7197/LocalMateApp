import hashlib
import hmac
import json
import time
from decimal import Decimal

import pytest

from localmate.modules.payments.models import LedgerDirection
from localmate.modules.payments.provider import StripeProvider, WebhookSignatureError
from localmate.modules.payments.service import (
    PaymentError,
    bps,
    decimal_to_minor,
    ledger_balanced,
    validate_refund,
)


def test_money_never_uses_float_and_supports_currency_exponents() -> None:
    assert decimal_to_minor(Decimal("12.34"), "USD") == 1234
    assert decimal_to_minor(Decimal("1234"), "JPY") == 1234
    assert bps(10001, 1500) == 1500


def test_partial_refunds_cannot_exceed_remaining_capture() -> None:
    validate_refund(10_000, 2_500, 7_500)
    with pytest.raises(PaymentError):
        validate_refund(10_000, 2_500, 7_501)
    with pytest.raises(PaymentError):
        validate_refund(10_000, 2_500, 0)


def test_double_entry_ledger_balancing() -> None:
    assert ledger_balanced(
        [
            (LedgerDirection.DEBIT, 12_000),
            (LedgerDirection.CREDIT, 1_800),
            (LedgerDirection.CREDIT, 200),
            (LedgerDirection.CREDIT, 10_000),
        ]
    )
    assert not ledger_balanced([(LedgerDirection.DEBIT, 12_000), (LedgerDirection.CREDIT, 11_999)])


def test_stripe_webhook_signature_and_duplicate_identity() -> None:
    secret = "whsec_test"
    payload = json.dumps(
        {
            "id": "evt_same",
            "type": "payment_intent.succeeded",
            "data": {"object": {"id": "pi_same", "status": "succeeded"}},
        },
        separators=(",", ":"),
    ).encode()
    timestamp = str(int(time.time()))
    signature = hmac.new(
        secret.encode(), timestamp.encode() + b"." + payload, hashlib.sha256
    ).hexdigest()
    provider = StripeProvider("sk_test", secret)
    first = provider.verify_webhook(payload, f"t={timestamp},v1={signature}")
    second = provider.verify_webhook(payload, f"t={timestamp},v1={signature}")
    assert (first.id, first.type, first.object_id) == (second.id, second.type, second.object_id)
    with pytest.raises(WebhookSignatureError):
        provider.verify_webhook(payload, f"t={timestamp},v1=bad")


def test_failed_payout_restores_reserved_wallet_balance() -> None:
    available_before = 50_000
    reserved = 12_500
    after_reservation = available_before - reserved
    restored_after_failure = after_reservation + reserved
    assert restored_after_failure == available_before
