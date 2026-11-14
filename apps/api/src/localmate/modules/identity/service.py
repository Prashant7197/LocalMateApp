import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)
from localmate.modules.identity.models import (
    AccountStatus,
    AuthSession,
    OneTimeToken,
    Role,
    SecurityAuditEvent,
    TokenPurpose,
    User,
    UserRole,
)
from localmate.modules.identity.repository import IdentityRepository
from localmate.modules.identity.schemas import TokenResponse
from localmate.modules.profiles.models import TravellerProfile


class AuthenticationError(Exception):
    pass


class ConflictError(Exception):
    pass


class TokenReuseError(AuthenticationError):
    pass


@dataclass(frozen=True)
class RequestContext:
    ip_address: str | None
    user_agent: str | None


class IdentityService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = IdentityRepository(session)

    async def register(
        self, email: str, password: str, display_name: str, context: RequestContext
    ) -> tuple[User, str]:
        normalized = email.strip().lower()
        if await self.repo.user_by_email(normalized):
            raise ConflictError("An account with this email already exists")
        now = datetime.now(UTC)
        user = User(
            email=normalized,
            password_hash=hash_password(password),
            created_at=now,
            updated_at=now,
            roles=[UserRole(role=Role.TRAVELLER)],
        )
        self.session.add(user)
        await self.session.flush()
        self.session.add(TravellerProfile(user_id=user.id, display_name=display_name))
        token = await self._issue_one_time_token(
            user.id,
            TokenPurpose.EMAIL_VERIFICATION,
            timedelta(hours=self.settings.verification_token_hours),
        )
        if self.settings.environment == "development":
            print(
                f"[LOCALMATE EMAIL VERIFICATION] "
                f"Email: {user.email} | Token: {token}",
                flush=True,
            )
        self._audit(user.id, "registration", context)
        return user, token

    async def verify_email(self, raw_token: str, context: RequestContext) -> None:
        token = await self._consume_token(raw_token, TokenPurpose.EMAIL_VERIFICATION)
        user = await self.repo.user_by_id(token.user_id)
        if not user:
            raise AuthenticationError("Invalid token")
        user.email_verified = True
        user.updated_at = datetime.now(UTC)
        self._audit(user.id, "email_verified", context)

    async def resend_verification(self, email: str, context: RequestContext) -> str | None:
        user = await self.repo.user_by_email(email.strip().lower())
        if not user or user.email_verified or user.status != AccountStatus.ACTIVE:
            return None
        token = await self._issue_one_time_token(
            user.id,
            TokenPurpose.EMAIL_VERIFICATION,
            timedelta(hours=self.settings.verification_token_hours),
        )
        if self.settings.environment == "development":
            print(
                f"[LOCALMATE EMAIL VERIFICATION] "
                f"Email: {user.email} | Token: {token}",
                flush=True,
            )
        self._audit(user.id, "email_verification_resent", context)
        return token

    async def login(
        self, email: str, password: str, device_name: str, context: RequestContext
    ) -> TokenResponse:
        user = await self.repo.user_by_email(email.strip().lower())
        if not user or not user.password_hash or not verify_password(password, user.password_hash):
            self._audit(user.id if user else None, "login_failed", context)
            raise AuthenticationError("Invalid email or password")
        if not user.email_verified:
            raise AuthenticationError("Email verification required")
        if user.status != AccountStatus.ACTIVE:
            raise AuthenticationError("Account is not active")
        result = await self._create_session(user, device_name, context, uuid4())
        self._audit(user.id, "login_succeeded", context)
        return result

    async def rotate_refresh_token(
        self, raw_token: str, device_name: str, context: RequestContext
    ) -> TokenResponse:
        now = datetime.now(UTC)
        old = await self.repo.session_by_token_hash(hash_token(raw_token))
        if not old:
            raise AuthenticationError("Invalid refresh token")
        if old.revoked_at or old.replaced_by_id:
            await self.repo.revoke_family(old.family_id, now)
            self._audit(old.user_id, "refresh_token_reuse_detected", context)
            raise TokenReuseError("Refresh token reuse detected; session family revoked")
        expires_at = old.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= now:
            old.revoked_at = now
            raise AuthenticationError("Refresh token expired")
        user = await self.repo.user_by_id(old.user_id)
        if not user or user.status != AccountStatus.ACTIVE:
            raise AuthenticationError("Account is not active")
        old.revoked_at = now
        result, replacement = await self._create_session_record(
            user, device_name, context, old.family_id
        )
        old.replaced_by_id = replacement.id
        self._audit(user.id, "refresh_token_rotated", context)
        return result

    async def logout(self, session_id: UUID, user_id: UUID, context: RequestContext) -> None:
        for item in await self.repo.active_sessions(user_id):
            if item.id == session_id:
                item.revoked_at = datetime.now(UTC)
        self._audit(user_id, "logout", context)

    async def logout_all(self, user_id: UUID, context: RequestContext) -> None:
        now = datetime.now(UTC)
        for item in await self.repo.active_sessions(user_id):
            item.revoked_at = now
        self._audit(user_id, "logout_all", context)

    async def request_password_reset(self, email: str, context: RequestContext) -> str | None:
        user = await self.repo.user_by_email(email.strip().lower())
        if not user:
            return None
        token = await self._issue_one_time_token(
            user.id,
            TokenPurpose.PASSWORD_RESET,
            timedelta(minutes=self.settings.password_reset_minutes),
        )
        self._audit(user.id, "password_reset_requested", context)
        return token

    async def reset_password(
        self, raw_token: str, new_password: str, context: RequestContext
    ) -> None:
        token = await self._consume_token(raw_token, TokenPurpose.PASSWORD_RESET)
        user = await self.repo.user_by_id(token.user_id)
        if not user:
            raise AuthenticationError("Invalid token")
        user.password_hash = hash_password(new_password)
        user.updated_at = datetime.now(UTC)
        await self.logout_all(user.id, context)
        self._audit(user.id, "password_reset_completed", context)

    async def suspend(self, user_id: UUID, actor_id: UUID, context: RequestContext) -> None:
        user = await self.repo.user_by_id(user_id)
        if not user:
            raise AuthenticationError("User not found")
        user.status = AccountStatus.SUSPENDED
        await self.logout_all(user.id, context)
        self._audit(user.id, "account_suspended", context, {"actor_id": str(actor_id)})

    async def request_deletion(self, user_id: UUID, context: RequestContext) -> None:
        user = await self.repo.user_by_id(user_id)
        if not user:
            raise AuthenticationError("User not found")
        now = datetime.now(UTC)
        user.status = AccountStatus.DELETION_PENDING
        user.deletion_requested_at = now
        await self.logout_all(user.id, context)
        self._audit(user.id, "account_deletion_requested", context)

    async def _create_session(
        self, user: User, device_name: str, context: RequestContext, family_id: UUID
    ) -> TokenResponse:
        result, _ = await self._create_session_record(user, device_name, context, family_id)
        return result

    async def _create_session_record(
        self, user: User, device_name: str, context: RequestContext, family_id: UUID
    ) -> tuple[TokenResponse, AuthSession]:
        now = datetime.now(UTC)
        refresh = new_opaque_token()
        record = AuthSession(
            user_id=user.id,
            family_id=family_id,
            refresh_token_hash=hash_token(refresh),
            device_name=device_name,
            ip_address=context.ip_address,
            user_agent=context.user_agent,
            created_at=now,
            last_used_at=now,
            expires_at=now + timedelta(days=self.settings.refresh_token_days),
        )
        self.session.add(record)
        await self.session.flush()
        access, expires_in = create_access_token(
            user.id, [role.role.value for role in user.roles], self.settings
        )
        return TokenResponse(
            access_token=access, refresh_token=refresh, expires_in=expires_in
        ), record

    async def _issue_one_time_token(
        self, user_id: UUID, purpose: TokenPurpose, lifetime: timedelta
    ) -> str:
        raw = new_opaque_token()
        self.session.add(
            OneTimeToken(
                user_id=user_id,
                token_hash=hash_token(raw),
                purpose=purpose,
                expires_at=datetime.now(UTC) + lifetime,
            )
        )
        return raw

    async def _consume_token(self, raw: str, purpose: TokenPurpose) -> OneTimeToken:
        item = await self.repo.token(hash_token(raw))
        now = datetime.now(UTC)
        expires_at = item.expires_at if item else None
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if (
            not item
            or item.purpose != purpose
            or item.consumed_at
            or expires_at is None
            or expires_at <= now
        ):
            raise AuthenticationError("Invalid or expired token")
        item.consumed_at = now
        return item

    def _audit(
        self,
        user_id: UUID | None,
        event_type: str,
        context: RequestContext,
        details: dict[str, str] | None = None,
    ) -> None:
        self.session.add(
            SecurityAuditEvent(
                user_id=user_id,
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                ip_address=context.ip_address,
                user_agent=context.user_agent,
                details=json.dumps(details) if details else None,
            )
        )
