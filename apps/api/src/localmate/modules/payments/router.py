from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.guides.models import GuideProfile
from localmate.modules.identity.models import Role, User
from localmate.modules.payments.models import GuidePayoutAccount, GuideWallet
from localmate.modules.payments.provider import WebhookSignatureError, payment_provider
from localmate.modules.payments.schemas import (
    AuthorizeRequest,
    CaptureRequest,
    FinanceSummary,
    PaymentResponse,
    PayoutAccountCreate,
    PayoutRequest,
    PayoutResponse,
    RefundRequest,
    RefundResponse,
    WebhookResponse,
)
from localmate.modules.payments.service import PaymentError, PaymentService

router = APIRouter(prefix="/payments", tags=["Payments"])
admin_router = APIRouter(prefix="/admin/finance", tags=["Admin finance"])
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=200)]
Admin = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


def app(session: DbSession, settings: Settings) -> PaymentService:
    return PaymentService(session, settings, payment_provider(settings))


def failure(exc: Exception) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


@router.post("/authorize", response_model=PaymentResponse, status_code=201)
async def authorize(
    body: AuthorizeRequest,
    key: Key,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentResponse:
    try:
        return await app(session, settings).authorize(user.id, body.booking_id, key)
    except PaymentError as exc:
        raise failure(exc) from exc


@router.post("/{payment_id}/capture", response_model=PaymentResponse)
async def capture(
    payment_id: UUID,
    body: CaptureRequest,
    key: Key,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentResponse:
    try:
        return await app(session, settings).capture(user.id, payment_id, body.amount_minor, key)
    except PaymentError as exc:
        raise failure(exc) from exc


@router.post("/{payment_id}/refunds", response_model=RefundResponse, status_code=201)
async def refund(
    payment_id: UUID,
    body: RefundRequest,
    key: Key,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RefundResponse:
    try:
        return await app(session, settings).refund(
            user.id, payment_id, body.amount_minor, body.reason, key
        )
    except PaymentError as exc:
        raise failure(exc) from exc


@router.post("/{payment_id}/recover", response_model=PaymentResponse)
async def recover(
    payment_id: UUID,
    key: Key,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentResponse:
    try:
        return await app(session, settings).recover(user.id, payment_id, key)
    except PaymentError as exc:
        raise failure(exc) from exc


@router.post("/webhooks/{provider_name}", response_model=WebhookResponse)
async def webhook(
    provider_name: str,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WebhookResponse:
    provider = payment_provider(settings)
    if provider.name != provider_name:
        raise HTTPException(status_code=404, detail="Provider not configured")
    payload = await request.body()
    signature = request.headers.get("stripe-signature") or request.headers.get(
        "x-localmate-signature", ""
    )
    try:
        event = provider.verify_webhook(payload, signature)
    except WebhookSignatureError as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc
    duplicate = await PaymentService(session, settings, provider).webhook(event, payload)
    return WebhookResponse(accepted=True, duplicate=duplicate)


@router.get("/wallets/me")
async def wallets(user: CurrentUser, session: DbSession) -> list[dict[str, object]]:
    guide = await session.scalar(select(GuideProfile).where(GuideProfile.user_id == user.id))
    if not guide:
        return []
    rows = list(await session.scalars(select(GuideWallet).where(GuideWallet.guide_id == guide.id)))
    return [
        {
            "id": str(x.id),
            "currency": x.currency,
            "pending_minor": x.pending_minor,
            "available_minor": x.available_minor,
        }
        for x in rows
    ]


@router.post("/payout-accounts", status_code=201)
async def payout_account(
    body: PayoutAccountCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    guide = await session.scalar(select(GuideProfile).where(GuideProfile.user_id == user.id))
    if not guide:
        raise HTTPException(status_code=409, detail="Guide profile required")
    item = GuidePayoutAccount(
        guide_id=guide.id,
        provider=payment_provider(settings).name,
        provider_account_id=body.provider_account_id,
        display_label=body.display_label,
        payouts_enabled=False,
        created_at=__import__("datetime").datetime.now(__import__("datetime").UTC),
    )
    session.add(item)
    await session.flush()
    return {"id": str(item.id), "payouts_enabled": False}


@router.post("/payouts", response_model=PayoutResponse, status_code=201)
async def payout(
    body: PayoutRequest,
    key: Key,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PayoutResponse:
    try:
        return await app(session, settings).create_payout(
            user.id,
            body.wallet_id,
            body.payout_account_id,
            body.amount_minor,
            body.scheduled_for,
            key,
        )
    except PaymentError as exc:
        raise failure(exc) from exc


@admin_router.get("/summary", response_model=FinanceSummary)
async def summary(
    _: Admin, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> FinanceSummary:
    return await app(session, settings).finance_summary()


@admin_router.post("/reconcile")
async def reconcile(
    _: Admin, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> dict[str, object]:
    run = await app(session, settings).reconcile()
    return {"id": str(run.id), "checked": run.checked_count, "mismatches": run.mismatch_count}
