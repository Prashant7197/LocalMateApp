from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from sqlalchemy import select

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.modules.administration.models import AdminAuditEvent, AdminGrant, AdminScope
from localmate.modules.administration.schemas import (
    AnalyticsEventCreate,
    AuditResponse,
    DashboardResponse,
    DestinationMutation,
    FeatureFlagMutation,
    GrantMutation,
    MessageResponse,
    PageResponse,
    StepUpRequest,
    StepUpResponse,
    UserStatusMutation,
)
from localmate.modules.administration.service import AdminError, AdministrationService
from localmate.modules.identity.models import AccountStatus, Role, User

router = APIRouter(tags=["Platform administration and analytics"])
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


def problem(exc: AdminError) -> HTTPException:
    message = str(exc)
    return HTTPException(status_code=404 if "not found" in message.lower() else 403, detail=message)


@router.post("/admin/step-up", response_model=StepUpResponse)
async def step_up(body: StepUpRequest, admin: AdminUser, session: DbSession) -> StepUpResponse:
    try:
        token, expires = await AdministrationService(session).step_up(admin, body.password)
    except AdminError as exc:
        raise problem(exc) from exc
    return StepUpResponse(token=token, expires_at=expires)


@router.get("/admin/dashboard", response_model=DashboardResponse)
async def dashboard(admin: AdminUser, session: DbSession) -> DashboardResponse:
    try:
        return await AdministrationService(session).dashboard(admin)
    except AdminError as exc:
        raise problem(exc) from exc


@router.get("/admin/resources/{resource}", response_model=PageResponse)
async def resources(
    resource: str,
    admin: AdminUser,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> PageResponse:
    try:
        return await AdministrationService(session).page(admin, resource, page, page_size)
    except AdminError as exc:
        raise problem(exc) from exc


@router.get("/admin/resources/{resource}/export")
async def export(
    resource: str,
    reason: Annotated[str, Query(min_length=10, max_length=1000)],
    admin: AdminUser,
    session: DbSession,
    x_step_up_token: Annotated[str | None, Header(alias="X-Step-Up-Token")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
) -> Response:
    service = AdministrationService(session)
    try:
        await service.verify_step_up(admin, x_step_up_token)
        content = await service.export(admin, resource, limit, reason)
    except AdminError as exc:
        raise problem(exc) from exc
    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{resource}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.patch("/admin/users/{user_id}/status", response_model=MessageResponse)
async def user_status(
    user_id: UUID,
    body: UserStatusMutation,
    admin: AdminUser,
    session: DbSession,
    x_step_up_token: Annotated[str | None, Header(alias="X-Step-Up-Token")] = None,
) -> MessageResponse:
    service = AdministrationService(session)
    try:
        await service.verify_step_up(admin, x_step_up_token)
        target = await session.get(User, user_id)
        if not target:
            raise AdminError("User not found")
        await service.set_user_status(admin, target, AccountStatus(body.status), body.reason)
    except AdminError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="User status updated")


@router.put("/admin/feature-flags/{key}", response_model=MessageResponse)
async def feature_flag(
    key: str,
    body: FeatureFlagMutation,
    admin: AdminUser,
    session: DbSession,
    x_step_up_token: Annotated[str | None, Header(alias="X-Step-Up-Token")] = None,
) -> MessageResponse:
    service = AdministrationService(session)
    try:
        await service.verify_step_up(admin, x_step_up_token)
        await service.set_flag(
            admin, key, body.enabled, body.description, body.rollout_percent, body.reason
        )
    except AdminError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Feature flag updated")


@router.put("/admin/destinations/{destination_id}/availability", response_model=MessageResponse)
async def destination_availability(
    destination_id: UUID,
    body: DestinationMutation,
    admin: AdminUser,
    session: DbSession,
    x_step_up_token: Annotated[str | None, Header(alias="X-Step-Up-Token")] = None,
) -> MessageResponse:
    service = AdministrationService(session)
    try:
        await service.verify_step_up(admin, x_step_up_token)
        await service.set_destination(
            admin, destination_id, body.bookings_enabled, body.consultations_enabled, body.reason
        )
    except AdminError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Destination availability updated")


@router.post("/admin/users/{user_id}/grants", response_model=MessageResponse)
async def grant(
    user_id: UUID,
    body: GrantMutation,
    admin: Annotated[User, Depends(require_roles(Role.ADMIN))],
    session: DbSession,
    x_step_up_token: Annotated[str | None, Header(alias="X-Step-Up-Token")] = None,
) -> MessageResponse:
    service = AdministrationService(session)
    try:
        await service.verify_step_up(admin, x_step_up_token)
        if not await session.get(User, user_id):
            raise AdminError("User not found")
        if not await session.get(AdminGrant, (user_id, body.scope)):
            session.add(
                AdminGrant(
                    user_id=user_id,
                    scope=body.scope,
                    granted_by=admin.id,
                    created_at=datetime.now(UTC),
                )
            )
        await service.audit(
            admin,
            "admin_grant.created",
            "user",
            str(user_id),
            body.reason,
            {"scope": body.scope.value},
        )
    except AdminError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Admin scope granted")


@router.get("/admin/audit", response_model=list[AuditResponse])
async def audits(
    admin: AdminUser,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[AuditResponse]:
    service = AdministrationService(session)
    try:
        await service.require(admin, AdminScope.ANALYTICS)
    except AdminError as exc:
        raise problem(exc) from exc
    rows = (
        await session.scalars(
            select(AdminAuditEvent)
            .order_by(AdminAuditEvent.occurred_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return [AuditResponse.model_validate(row, from_attributes=True) for row in rows]


@router.post("/analytics/events", response_model=MessageResponse, status_code=202)
async def analytics(
    body: AnalyticsEventCreate, user: CurrentUser, session: DbSession
) -> MessageResponse:
    try:
        await AdministrationService(session).track(user, body)
    except AdminError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return MessageResponse(message="Analytics event accepted")
