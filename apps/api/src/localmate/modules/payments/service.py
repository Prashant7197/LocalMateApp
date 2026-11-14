import hashlib
import json
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.bookings.models import Booking, BookingStatus
from localmate.modules.guides.models import GuideProfile
from localmate.modules.payments.models import (
    GuidePayoutAccount,
    GuideWallet,
    LedgerAccount,
    LedgerDirection,
    LedgerEntry,
    LedgerTransaction,
    Payment,
    PaymentMutationRecord,
    PaymentStatus,
    PaymentWebhookEvent,
    Payout,
    PayoutStatus,
    PriceSnapshot,
    ReconciliationRun,
    Refund,
    RefundStatus,
)
from localmate.modules.payments.provider import PaymentProvider, PaymentProviderError, ProviderEvent
from localmate.modules.payments.schemas import (
    FinanceSummary,
    PaymentResponse,
    PayoutResponse,
    RefundResponse,
)


class PaymentError(ValueError):
    pass


ZERO_DECIMAL = {
    "BIF",
    "CLP",
    "DJF",
    "GNF",
    "JPY",
    "KMF",
    "KRW",
    "MGA",
    "PYG",
    "RWF",
    "UGX",
    "VND",
    "VUV",
    "XAF",
    "XOF",
    "XPF",
}


def decimal_to_minor(value: Decimal, currency: str) -> int:
    exponent = Decimal(1) if currency.upper() in ZERO_DECIMAL else Decimal("0.01")
    return int((value.quantize(exponent, rounding=ROUND_HALF_UP) / exponent).to_integral_exact())


def bps(amount: int, rate: int) -> int:
    return (amount * rate + 5000) // 10000


def validate_refund(captured: int, already_refunded: int, requested: int) -> None:
    if requested <= 0 or requested > captured - already_refunded:
        raise PaymentError("Refund exceeds refundable amount")


def ledger_balanced(lines: list[tuple[LedgerDirection, int]]) -> bool:
    return (
        sum(
            amount if direction == LedgerDirection.DEBIT else -amount for direction, amount in lines
        )
        == 0
    )


class PaymentService:
    def __init__(
        self, session: AsyncSession, settings: Settings, provider: PaymentProvider
    ) -> None:
        self.session = session
        self.settings = settings
        self.provider = provider

    async def authorize(self, actor: UUID, booking_id: UUID, key: str) -> PaymentResponse:
        replay = await self._replay(actor, "authorize", key, {"booking_id": str(booking_id)})
        if replay:
            item = await self.session.get(Payment, replay.resource_id)
            assert item
            return self.response(item)
        booking = await self.session.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )
        if (
            not booking
            or booking.traveller_id != actor
            or booking.status != BookingStatus.CONFIRMED
        ):
            raise PaymentError("Confirmed booking not found")
        existing = await self.session.scalar(
            select(Payment).where(Payment.booking_id == booking.id)
        )
        if existing:
            return self.response(existing)
        subtotal = decimal_to_minor(booking.amount, booking.currency)
        tax = bps(subtotal, self.settings.default_tax_bps)
        fee = bps(subtotal, self.settings.platform_commission_bps)
        total = subtotal + tax
        now = datetime.now(UTC)
        snapshot = PriceSnapshot(
            booking_id=booking.id,
            currency=booking.currency,
            subtotal_minor=subtotal,
            tax_minor=tax,
            platform_fee_minor=fee,
            provider_fee_minor=0,
            cancellation_charge_minor=0,
            total_minor=total,
            commission_bps=self.settings.platform_commission_bps,
            tax_bps=self.settings.default_tax_bps,
            created_at=now,
        )
        self.session.add(snapshot)
        await self.session.flush()
        item = Payment(
            booking_id=booking.id,
            snapshot_id=snapshot.id,
            provider=self.provider.name,
            status=PaymentStatus.AUTHORIZATION_PENDING,
            currency=booking.currency,
            created_at=now,
            updated_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        result = await self.provider.authorize(total, booking.currency, str(item.id), key)
        item.provider_payment_id = result.id
        item.status = (
            PaymentStatus.AUTHORIZED
            if result.status in {"requires_capture", "authorized"}
            else PaymentStatus.AUTHORIZATION_PENDING
        )
        item.authorized_minor = total if item.status == PaymentStatus.AUTHORIZED else 0
        await self._remember(
            actor, "authorize", key, {"booking_id": str(booking_id)}, "payment", item.id
        )
        response = self.response(item)
        response.client_secret = result.client_secret
        return response

    async def capture(
        self, actor: UUID, payment_id: UUID, amount: int | None, key: str
    ) -> PaymentResponse:
        item = await self._owned_payment(actor, payment_id, guide_allowed=True, lock=True)
        if item.status == PaymentStatus.CAPTURED:
            return self.response(item)
        if item.status != PaymentStatus.AUTHORIZED or not item.provider_payment_id:
            raise PaymentError("Payment is not authorized")
        value = amount or item.authorized_minor
        if value > item.authorized_minor:
            raise PaymentError("Capture exceeds authorization")
        result = await self.provider.capture(item.provider_payment_id, value, key)
        if result.status not in {"succeeded", "captured"}:
            raise PaymentError("Provider capture did not succeed")
        item.captured_minor = value
        item.status = PaymentStatus.CAPTURED
        item.updated_at = datetime.now(UTC)
        await self._record_capture(item, value)
        return self.response(item)

    async def refund(
        self, actor: UUID, payment_id: UUID, amount: int, reason: str, key: str
    ) -> RefundResponse:
        item = await self._owned_payment(actor, payment_id, guide_allowed=False, lock=True)
        existing = await self.session.scalar(
            select(Refund).where(Refund.payment_id == item.id, Refund.idempotency_key == key)
        )
        if existing:
            return RefundResponse.model_validate(existing, from_attributes=True)
        if item.status not in {PaymentStatus.CAPTURED, PaymentStatus.PARTIALLY_REFUNDED}:
            raise PaymentError("Payment is not refundable")
        validate_refund(item.captured_minor, item.refunded_minor, amount)
        assert item.provider_payment_id
        now = datetime.now(UTC)
        refund = Refund(
            payment_id=item.id,
            amount_minor=amount,
            currency=item.currency,
            reason=reason,
            status=RefundStatus.PENDING,
            idempotency_key=key,
            created_at=now,
            updated_at=now,
        )
        self.session.add(refund)
        await self.session.flush()
        result = await self.provider.refund(item.provider_payment_id, amount, key)
        refund.provider_refund_id = result.id
        if result.status not in {"succeeded", "pending"}:
            refund.status = RefundStatus.FAILED
            raise PaymentError("Refund failed")
        refund.status = RefundStatus.SUCCEEDED
        item.refunded_minor += amount
        item.status = (
            PaymentStatus.REFUNDED
            if item.refunded_minor == item.captured_minor
            else PaymentStatus.PARTIALLY_REFUNDED
        )
        await self._record_refund(item, refund)
        return RefundResponse.model_validate(refund, from_attributes=True)

    async def cancellation_refund(
        self, actor: UUID, payment_id: UUID, charge_minor: int, key: str
    ) -> RefundResponse:
        item = await self._owned_payment(actor, payment_id, guide_allowed=False, lock=True)
        if charge_minor < 0 or charge_minor > item.captured_minor:
            raise PaymentError("Invalid cancellation charge")
        snapshot = await self.session.get(PriceSnapshot, item.snapshot_id)
        assert snapshot
        snapshot.cancellation_charge_minor = charge_minor
        return await self.refund(
            actor, payment_id, item.captured_minor - charge_minor, "Booking cancellation", key
        )

    async def webhook(self, event: ProviderEvent, payload: bytes) -> bool:
        digest = hashlib.sha256(payload).hexdigest()
        now = datetime.now(UTC)
        duplicate = await self.session.scalar(
            select(PaymentWebhookEvent.id).where(
                PaymentWebhookEvent.provider == self.provider.name,
                PaymentWebhookEvent.event_id == event.id,
            )
        )
        if duplicate:
            return True
        record = PaymentWebhookEvent(
            provider=self.provider.name,
            event_id=event.id,
            event_type=event.type,
            object_id=event.object_id,
            payload_hash=digest,
            processed=False,
            received_at=now,
        )
        self.session.add(record)
        try:
            async with self.session.begin_nested():
                await self.session.flush()
        except IntegrityError:
            return True
        payment = await self.session.scalar(
            select(Payment).where(Payment.provider_payment_id == event.object_id).with_for_update()
        )
        if payment:
            if event.type in {"payment_intent.payment_failed"}:
                payment.status = PaymentStatus.FAILED
                payment.failure_code = "provider_failed"
                payment.recovery_attempts += 1
            elif event.type == "payment_intent.amount_capturable_updated":
                payment.status = PaymentStatus.AUTHORIZED
            elif event.type == "payment_intent.succeeded":
                payment.status = PaymentStatus.CAPTURED
        record.processed = True
        record.processed_at = now
        return False

    async def create_payout(
        self,
        actor: UUID,
        wallet_id: UUID,
        account_id: UUID,
        amount: int,
        scheduled: datetime,
        key: str,
    ) -> PayoutResponse:
        wallet = await self.session.scalar(
            select(GuideWallet).where(GuideWallet.id == wallet_id).with_for_update()
        )
        account = await self.session.get(GuidePayoutAccount, account_id)
        guide = await self.session.get(GuideProfile, wallet.guide_id) if wallet else None
        if (
            not wallet
            or not guide
            or guide.user_id != actor
            or not account
            or account.guide_id != guide.id
            or not account.payouts_enabled
        ):
            raise PaymentError("Eligible payout account not found")
        if amount > wallet.available_minor:
            raise PaymentError("Insufficient wallet balance")
        now = datetime.now(UTC)
        item = Payout(
            wallet_id=wallet.id,
            payout_account_id=account.id,
            amount_minor=amount,
            currency=wallet.currency,
            status=PayoutStatus.SCHEDULED,
            scheduled_for=scheduled,
            failure_code=None,
            created_at=now,
            updated_at=now,
        )
        wallet.available_minor -= amount
        self.session.add(item)
        await self.session.flush()
        return PayoutResponse.model_validate(item, from_attributes=True)

    async def process_payout(self, item: Payout, key: str) -> None:
        account = await self.session.get(GuidePayoutAccount, item.payout_account_id)
        wallet = await self.session.get(GuideWallet, item.wallet_id)
        assert account and wallet
        try:
            result = await self.provider.payout(
                account.provider_account_id, item.amount_minor, item.currency, key
            )
        except PaymentProviderError:
            item.status = PayoutStatus.FAILED
            item.failure_code = "provider_error"
            wallet.available_minor += item.amount_minor
            return
        item.provider_payout_id = result.id
        item.status = (
            PayoutStatus.PAID if result.status in {"paid", "succeeded"} else PayoutStatus.PROCESSING
        )

    async def process_due_payouts(self, now: datetime | None = None) -> int:
        current = now or datetime.now(UTC)
        rows = list(
            await self.session.scalars(
                select(Payout)
                .where(Payout.status == PayoutStatus.SCHEDULED, Payout.scheduled_for <= current)
                .with_for_update(skip_locked=True)
            )
        )
        for item in rows:
            item.status = PayoutStatus.PROCESSING
            await self.process_payout(item, f"payout:{item.id}")
            item.updated_at = current
        return len(rows)

    async def finance_summary(self) -> FinanceSummary:
        async def total(column: object) -> int:
            return int(await self.session.scalar(select(func.coalesce(func.sum(column), 0))) or 0)

        return FinanceSummary(
            authorized_minor=await total(Payment.authorized_minor),
            captured_minor=await total(Payment.captured_minor),
            refunded_minor=await total(Payment.refunded_minor),
            scheduled_payout_minor=int(
                await self.session.scalar(
                    select(func.coalesce(func.sum(Payout.amount_minor), 0)).where(
                        Payout.status == PayoutStatus.SCHEDULED
                    )
                )
                or 0
            ),
            failed_payments=int(
                await self.session.scalar(
                    select(func.count()).where(Payment.status == PaymentStatus.FAILED)
                )
                or 0
            ),
            failed_payouts=int(
                await self.session.scalar(
                    select(func.count()).where(Payout.status == PayoutStatus.FAILED)
                )
                or 0
            ),
        )

    async def recover(self, actor: UUID, payment_id: UUID, key: str) -> PaymentResponse:
        item = await self._owned_payment(actor, payment_id, guide_allowed=False, lock=True)
        if item.status != PaymentStatus.FAILED:
            raise PaymentError("Only failed payments can be recovered")
        snapshot = await self.session.get(PriceSnapshot, item.snapshot_id)
        assert snapshot
        result = await self.provider.authorize(
            snapshot.total_minor, item.currency, str(item.id), key
        )
        item.provider_payment_id = result.id
        item.status = (
            PaymentStatus.AUTHORIZED
            if result.status == "requires_capture"
            else PaymentStatus.AUTHORIZATION_PENDING
        )
        item.authorized_minor = (
            snapshot.total_minor if item.status == PaymentStatus.AUTHORIZED else 0
        )
        item.recovery_attempts += 1
        item.failure_code = None
        item.failure_message = None
        item.updated_at = datetime.now(UTC)
        response = self.response(item)
        response.client_secret = result.client_secret
        return response

    async def reconcile(self) -> ReconciliationRun:
        now = datetime.now(UTC)
        run = ReconciliationRun(
            provider=self.provider.name,
            started_at=now,
            checked_count=0,
            mismatch_count=0,
            details_json="[]",
        )
        self.session.add(run)
        details: list[dict[str, str]] = []
        payments = list(
            await self.session.scalars(
                select(Payment).where(
                    Payment.provider == self.provider.name, Payment.provider_payment_id.is_not(None)
                )
            )
        )
        for item in payments:
            assert item.provider_payment_id
            remote = await self.provider.retrieve(item.provider_payment_id)
            run.checked_count += 1
            expected = {
                PaymentStatus.AUTHORIZED: "requires_capture",
                PaymentStatus.CAPTURED: "succeeded",
            }.get(PaymentStatus(item.status))
            if expected and remote.status != expected:
                run.mismatch_count += 1
                details.append(
                    {
                        "payment_id": str(item.id),
                        "local": item.status.value,
                        "provider": remote.status,
                    }
                )
        run.details_json = json.dumps(details)
        run.completed_at = datetime.now(UTC)
        return run

    async def _record_capture(self, item: Payment, amount: int) -> None:
        snap = await self.session.get(PriceSnapshot, item.snapshot_id)
        booking = await self.session.get(Booking, item.booking_id)
        assert snap and booking
        guide = await self.session.get(GuideProfile, booking.guide_id)
        assert guide
        tax = min(snap.tax_minor, (snap.tax_minor * amount) // snap.total_minor)
        captured_subtotal = amount - tax
        fee = min(snap.platform_fee_minor, bps(captured_subtotal, snap.commission_bps))
        guide_amount = captured_subtotal - fee
        await self._ledger(
            "payment_capture",
            item.id,
            item.currency,
            [
                ("provider_clearing", LedgerDirection.DEBIT, amount, None),
                ("platform_revenue", LedgerDirection.CREDIT, fee, None),
                ("tax_payable", LedgerDirection.CREDIT, tax, None),
                (f"guide:{guide.id}:payable", LedgerDirection.CREDIT, guide_amount, guide.id),
            ],
        )
        wallet = await self._wallet(guide.id, item.currency)
        wallet.pending_minor += guide_amount

    async def _record_refund(self, item: Payment, refund: Refund) -> None:
        amount = refund.amount_minor
        snapshot = await self.session.get(PriceSnapshot, item.snapshot_id)
        booking = await self.session.get(Booking, item.booking_id)
        assert snapshot and booking
        guide = await self.session.get(GuideProfile, booking.guide_id)
        assert guide
        before = item.refunded_minor - amount
        after = item.refunded_minor
        captured = item.captured_minor

        captured_tax = min(
            snapshot.tax_minor,
            (snapshot.tax_minor * captured) // snapshot.total_minor,
        )
        captured_fee = min(
            snapshot.platform_fee_minor,
            bps(captured - captured_tax, snapshot.commission_bps),
        )

        def allocated(component: int, refunded: int) -> int:
            return min(component, (component * refunded) // captured)

        fee = allocated(captured_fee, after) - allocated(captured_fee, before)
        tax = allocated(captured_tax, after) - allocated(captured_tax, before)
        guide_amount = amount - fee - tax
        await self._ledger(
            "payment_refund",
            refund.id,
            item.currency,
            [
                ("platform_revenue", LedgerDirection.DEBIT, fee, None),
                ("tax_payable", LedgerDirection.DEBIT, tax, None),
                (
                    f"guide:{guide.id}:payable",
                    LedgerDirection.DEBIT,
                    guide_amount,
                    guide.id,
                ),
                ("provider_clearing", LedgerDirection.CREDIT, amount, None),
            ],
        )
        wallet = await self._wallet(guide.id, item.currency)
        from_pending = min(wallet.pending_minor, guide_amount)
        wallet.pending_minor -= from_pending
        wallet.available_minor -= guide_amount - from_pending

    async def _ledger(
        self,
        event: str,
        ref: UUID,
        currency: str,
        lines: list[tuple[str, LedgerDirection, int, UUID | None]],
    ) -> None:
        lines = [x for x in lines if x[2] > 0]
        if not ledger_balanced([(line[1], line[2]) for line in lines]):
            raise PaymentError("Unbalanced ledger transaction")
        txn = LedgerTransaction(
            event_type=event,
            reference_type="payment",
            reference_id=ref,
            currency=currency,
            created_at=datetime.now(UTC),
        )
        self.session.add(txn)
        await self.session.flush()
        for code, direction, amount, guide in lines:
            account = await self.session.scalar(
                select(LedgerAccount).where(
                    LedgerAccount.code == code, LedgerAccount.currency == currency
                )
            )
            if not account:
                account = LedgerAccount(code=code, currency=currency, guide_id=guide)
                self.session.add(account)
                await self.session.flush()
            self.session.add(
                LedgerEntry(
                    transaction_id=txn.id,
                    account_id=account.id,
                    direction=direction,
                    amount_minor=amount,
                )
            )

    async def _wallet(self, guide: UUID, currency: str) -> GuideWallet:
        item = await self.session.scalar(
            select(GuideWallet)
            .where(GuideWallet.guide_id == guide, GuideWallet.currency == currency)
            .with_for_update()
        )
        if not item:
            item = GuideWallet(
                guide_id=guide,
                currency=currency,
                pending_minor=0,
                available_minor=0,
                updated_at=datetime.now(UTC),
            )
            self.session.add(item)
            await self.session.flush()
        return item

    async def _owned_payment(
        self, actor: UUID, payment_id: UUID, guide_allowed: bool, lock: bool
    ) -> Payment:
        stmt = select(Payment).where(Payment.id == payment_id)
        stmt = stmt.with_for_update() if lock else stmt
        item = await self.session.scalar(stmt)
        if not item:
            raise PaymentError("Payment not found")
        booking = await self.session.get(Booking, item.booking_id)
        guide = await self.session.get(GuideProfile, booking.guide_id) if booking else None
        if not booking or (
            booking.traveller_id != actor
            and not (guide_allowed and guide and guide.user_id == actor)
        ):
            raise PaymentError("Payment not found")
        return item

    def response(self, item: Payment) -> PaymentResponse:
        return PaymentResponse.model_validate(item, from_attributes=True)

    async def _replay(
        self, actor: UUID, operation: str, key: str, payload: object
    ) -> PaymentMutationRecord | None:
        scope = f"{actor}:{operation}:{key}"
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:scope))"), {"scope": scope}
        )
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        record = await self.session.scalar(
            select(PaymentMutationRecord).where(
                PaymentMutationRecord.actor_id == actor,
                PaymentMutationRecord.operation == operation,
                PaymentMutationRecord.idempotency_key == key,
            )
        )
        if record and record.request_hash != digest:
            raise PaymentError("Idempotency key reused with different request")
        return record

    async def _remember(
        self, actor: UUID, operation: str, key: str, payload: object, kind: str, resource: UUID
    ) -> None:
        self.session.add(
            PaymentMutationRecord(
                actor_id=actor,
                operation=operation,
                idempotency_key=key,
                request_hash=hashlib.sha256(
                    json.dumps(payload, sort_keys=True).encode()
                ).hexdigest(),
                resource_type=kind,
                resource_id=resource,
                created_at=datetime.now(UTC),
            )
        )
