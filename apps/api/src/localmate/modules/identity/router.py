from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from localmate.api.dependencies import CurrentUser, DbSession, request_ip, require_roles
from localmate.core.config import Settings, get_settings
from localmate.core.email import EmailDeliveryError, send_action_email
from localmate.core.rate_limit import AuthRateLimited
from localmate.modules.identity.models import Role, User
from localmate.modules.identity.oauth import AppleOAuthProvider, GoogleOAuthProvider, OAuthProvider
from localmate.modules.identity.repository import IdentityRepository
from localmate.modules.identity.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    OAuthCallbackRequest,
    OAuthStartResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
    TokenActionRequest,
    TokenResponse,
    UserResponse,
)
from localmate.modules.identity.service import (
    AuthenticationError,
    ConflictError,
    IdentityService,
    RequestContext,
    TokenReuseError,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def context(request: Request) -> RequestContext:
    return RequestContext(request_ip(request), request.headers.get("user-agent"))


def user_response(user: CurrentUser) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        email_verified=user.email_verified,
        status=user.status.value,
        roles=[item.role.value for item in user.roles],
    )


@router.post(
    "/register",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Register with email and password",
)
async def register(
    body: RegisterRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> MessageResponse:
    try:
        user, token = await IdentityService(session, settings).register(
            str(body.email), body.password, body.display_name, context(request)
        )
        await send_action_email(
            settings,
            user.email,
            "Verify your LocalMate AI email",
            "verify-email",
            token,
        )
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return MessageResponse(message="Check your email to verify your account")


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    body: TokenActionRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> MessageResponse:
    try:
        await IdentityService(session, settings).verify_email(body.token, context(request))
    except AuthenticationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MessageResponse(message="Email verified")


@router.post("/resend-verification", response_model=MessageResponse, status_code=202)
async def resend_verification(
    body: ForgotPasswordRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> MessageResponse:
    token = await IdentityService(session, settings).resend_verification(
        str(body.email), context(request)
    )
    if token:
        try:
            await send_action_email(
                settings,
                str(body.email),
                "Verify your LocalMate AI email",
                "verify-email",
                token,
            )
        except EmailDeliveryError:
            pass
    return MessageResponse(
        message="If an unverified account exists, a verification email has been sent"
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> TokenResponse:
    try:
        return await IdentityService(session, settings).login(
            str(body.email), body.password, body.device_name, context(request)
        )
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> TokenResponse:
    try:
        return await IdentityService(session, settings).rotate_refresh_token(
            body.refresh_token, body.device_name, context(request)
        )
    except TokenReuseError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/forgot-password", response_model=MessageResponse, status_code=202)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> MessageResponse:
    token = await IdentityService(session, settings).request_password_reset(
        str(body.email), context(request)
    )
    if token:
        try:
            await send_action_email(
                settings,
                str(body.email),
                "Reset your LocalMate AI password",
                "reset-password",
                token,
            )
        except EmailDeliveryError:
            # Preserve account-enumeration resistance.
            pass
    return MessageResponse(message="If the account exists, reset instructions were sent")


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    body: ResetPasswordRequest,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: AuthRateLimited,
) -> MessageResponse:
    try:
        await IdentityService(session, settings).reset_password(
            body.token, body.new_password, context(request)
        )
    except AuthenticationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MessageResponse(message="Password reset; all sessions revoked")


@router.get("/me", response_model=UserResponse)
async def me(user: CurrentUser) -> UserResponse:
    return user_response(user)


@router.get("/sessions", response_model=list[SessionResponse])
async def sessions(user: CurrentUser, session: DbSession) -> list[SessionResponse]:
    records = await IdentityRepository(session).active_sessions(user.id)
    return [SessionResponse.model_validate(item) for item in records]


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def logout_device(
    session_id: UUID,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    await IdentityService(session, settings).logout(session_id, user.id, context(request))
    return MessageResponse(message="Session revoked")


@router.delete("/sessions", response_model=MessageResponse)
async def logout_all(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    await IdentityService(session, settings).logout_all(user.id, context(request))
    return MessageResponse(message="All sessions revoked")


@router.delete("/account", response_model=MessageResponse, status_code=202)
async def request_deletion(
    request: Request,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    await IdentityService(session, settings).request_deletion(user.id, context(request))
    return MessageResponse(message="Account deletion scheduled")


@router.post("/admin/users/{user_id}/suspend", response_model=MessageResponse)
async def suspend_user(
    user_id: UUID,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    actor: Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))],
) -> MessageResponse:
    await IdentityService(session, settings).suspend(user_id, actor.id, context(request))
    return MessageResponse(message="Account suspended")


@router.get("/oauth/{provider}/start", response_model=OAuthStartResponse)
async def oauth_start(provider: str, state: str) -> OAuthStartResponse:
    adapters: dict[str, OAuthProvider] = {
        "google": GoogleOAuthProvider(),
        "apple": AppleOAuthProvider(),
    }
    adapter = adapters.get(provider)
    if not adapter:
        raise HTTPException(status_code=404, detail="Unsupported OAuth provider")
    return OAuthStartResponse(
        provider=provider, authorization_url=adapter.authorization_url(state), state=state
    )


@router.post("/oauth/{provider}/callback", status_code=501)
async def oauth_callback(provider: str, _: OAuthCallbackRequest) -> None:
    if provider not in {"google", "apple"}:
        raise HTTPException(status_code=404, detail="Unsupported OAuth provider")
    raise HTTPException(status_code=501, detail="OAuth credential adapter is not configured")
