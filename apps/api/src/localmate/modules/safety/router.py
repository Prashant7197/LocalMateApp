from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.guides.storage import object_store
from localmate.modules.identity.models import Role, User
from localmate.modules.safety.models import CaseKind
from localmate.modules.safety.schemas import (
    CaseCreate,
    CaseResponse,
    CheckInCreate,
    CheckInResponse,
    DashboardItem,
    EmergencyInfoResponse,
    EscalateRequest,
    EvidenceResponse,
    MessageResponse,
    NoteCreate,
    RefundRecommendationCreate,
    SignedUrlResponse,
    SosCreate,
    SosResponse,
    TrustedContactCreate,
    TrustedContactResponse,
)
from localmate.modules.safety.service import SafetyError, SafetyService, emergency_info

router = APIRouter(prefix="/safety", tags=["Trust, safety and support"])
admin_router = APIRouter(prefix="/admin/safety", tags=["Safety agent dashboard"])
Agent = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


def app(session: DbSession, settings: Settings) -> SafetyService:
    return SafetyService(session, settings, object_store(settings))


def problem(exc: SafetyError) -> HTTPException:
    return HTTPException(status_code=404 if "not found" in str(exc) else 409, detail=str(exc))


@router.get("/emergency-info/{country_code}", response_model=EmergencyInfoResponse)
async def emergency(country_code: str) -> EmergencyInfoResponse:
    return emergency_info(country_code)


@router.post("/trusted-contacts", response_model=TrustedContactResponse, status_code=201)
async def add_contact(
    body: TrustedContactCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrustedContactResponse:
    return await app(session, settings).add_contact(user, body)


@router.get("/trusted-contacts", response_model=list[TrustedContactResponse])
async def contacts(
    user: CurrentUser, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[TrustedContactResponse]:
    return await app(session, settings).contacts(user)


@router.post("/check-ins", response_model=CheckInResponse, status_code=201)
async def schedule_check_in(
    body: CheckInCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CheckInResponse:
    try:
        return await app(session, settings).schedule_check_in(user, body.booking_id, body.due_at)
    except SafetyError as exc:
        raise problem(exc) from exc


@router.post("/check-ins/{check_id}/complete", response_model=CheckInResponse)
async def complete_check_in(
    check_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CheckInResponse:
    try:
        return await app(session, settings).check_in(check_id, user)
    except SafetyError as exc:
        raise problem(exc) from exc


@router.post("/sos", response_model=SosResponse, status_code=201)
async def sos(
    body: SosCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SosResponse:
    try:
        return await app(session, settings).sos(user, body)
    except SafetyError as exc:
        raise problem(exc) from exc


async def create_case(
    kind: CaseKind, body: CaseCreate, user: User, session: DbSession, settings: Settings
) -> CaseResponse:
    try:
        return await app(session, settings).create_case(user, kind, body)
    except SafetyError as exc:
        raise problem(exc) from exc


@router.post("/active-trip-alerts", response_model=CaseResponse, status_code=201)
async def active_alert(
    body: CaseCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    return await create_case(CaseKind.ACTIVE_TRIP_ALERT, body, user, session, settings)


@router.post("/incidents", response_model=CaseResponse, status_code=201)
async def incident(
    body: CaseCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    return await create_case(CaseKind.INCIDENT, body, user, session, settings)


@router.post("/support-tickets", response_model=CaseResponse, status_code=201)
async def support_ticket(
    body: CaseCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    return await create_case(CaseKind.SUPPORT, body, user, session, settings)


@router.post("/booking-disputes", response_model=CaseResponse, status_code=201)
async def dispute(
    body: CaseCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    if not body.booking_id:
        raise HTTPException(status_code=422, detail="Booking dispute requires booking_id")
    return await create_case(CaseKind.BOOKING_DISPUTE, body, user, session, settings)


@router.post("/blocks/{blocked_id}", response_model=MessageResponse)
async def block(
    blocked_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    try:
        await app(session, settings).block(user, blocked_id)
    except SafetyError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="User blocked")


@router.post("/cases/{case_id}/evidence", response_model=EvidenceResponse, status_code=201)
async def evidence(
    case_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    document: Annotated[UploadFile, File()],
) -> EvidenceResponse:
    content = await document.read(settings.max_safety_evidence_bytes + 1)
    try:
        item = await app(session, settings).upload_evidence(
            case_id,
            user,
            document.filename or "evidence",
            document.content_type or "application/octet-stream",
            content,
            False,
        )
    except SafetyError as exc:
        raise problem(exc) from exc
    return EvidenceResponse.model_validate(item, from_attributes=True)


@admin_router.get("/dashboard", response_model=list[DashboardItem])
async def dashboard(
    agent: Agent, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[DashboardItem]:
    return await app(session, settings).dashboard(agent)


@admin_router.post("/cases/{case_id}/escalate", response_model=CaseResponse)
async def escalate(
    case_id: UUID,
    body: EscalateRequest,
    agent: Agent,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    try:
        return await app(session, settings).escalate(case_id, agent, body.level, body.reason)
    except SafetyError as exc:
        raise problem(exc) from exc


@admin_router.post("/cases/{case_id}/notes", response_model=MessageResponse, status_code=201)
async def note(
    case_id: UUID,
    body: NoteCreate,
    agent: Agent,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    try:
        await app(session, settings).note(case_id, agent, body.body)
    except SafetyError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Internal note added")


@admin_router.post("/cases/{case_id}/refund-recommendation", response_model=CaseResponse)
async def refund_recommendation(
    case_id: UUID,
    body: RefundRecommendationCreate,
    agent: Agent,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CaseResponse:
    try:
        return await app(session, settings).recommend_refund(
            case_id, agent, body.recommendation, body.amount_minor, body.reason
        )
    except SafetyError as exc:
        raise problem(exc) from exc


@admin_router.get("/cases/{case_id}/evidence/{evidence_id}/url", response_model=SignedUrlResponse)
async def evidence_url(
    case_id: UUID,
    evidence_id: UUID,
    agent: Agent,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SignedUrlResponse:
    try:
        url = await app(session, settings).evidence_url(case_id, evidence_id, agent)
    except SafetyError as exc:
        raise problem(exc) from exc
    return SignedUrlResponse(url=url, expires_in=settings.signed_url_seconds)
