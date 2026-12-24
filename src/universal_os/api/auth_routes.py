"""Tenant-scoped authentication endpoints with optional isolated self-service signup."""
import re
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from urllib.parse import quote, urlencode
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from universal_os.auth import create_access_token, decode_access_token, hash_password, verify_password
from universal_os.api.dependencies import bearer, get_current_user, require_permission, user_permissions
from universal_os.config import get_settings
from universal_os.core.audit import write_audit_event
from universal_os.core.crypto import decrypt_secret, encrypt_secret, generate_totp_secret, verify_totp_code
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.core.rate_limit import client_ip
from universal_os.db import get_session
from universal_os.email_adapter import email_provider_status, send_email
from universal_os.google_oauth import (
    GOOGLE_AUTH_ENDPOINT,
    GoogleOAuthError,
    OAUTH_COOKIE_NAME,
    OAUTH_STATE_TTL_MINUTES,
    build_google_authorization_url,
    create_oauth_transaction,
    decode_oauth_transaction,
    exchange_code_for_tokens,
    load_google_oauth_config,
    validate_callback_state,
    verify_google_id_token,
)
from universal_os.models import (
    ApiKey,
    AuthSession,
    Permission,
    RevokedAccessToken,
    Role,
    Tenant,
    User,
    UserMfa,
    utc_now,
)
from universal_os.identity_sessions import (
    RefreshRejected, create_session, revoke_session, revoke_user_sessions, rotate_refresh,
)
from universal_os.sso import load_configured_oidc_providers

router = APIRouter(prefix="/auth", tags=["authentication"])
_dummy_hash = hash_password(token_urlsafe(32))

class LoginRequest(BaseModel):
    tenant_slug: str | None = Field(default=None, min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)
    recovery_code: str | None = Field(default=None, min_length=8, max_length=64)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str
    session_id: str

class UserProfile(BaseModel):
    id: str
    tenant_id: str
    email: EmailStr
    display_name: str
    roles: list[str]


def _enforce_rate_limit(request: Request, scope: str, identity: str = "") -> None:
    settings = get_settings()
    if not settings.auth_rate_limit_enabled:
        return
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return
    key = f"{scope}:{client_ip(request)}:{identity}"
    allowed, retry_after = limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many authentication attempts. Try again later."},
            headers={"Retry-After": str(retry_after)},
        )


class RegisterRequest(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=1024)


@router.get("/signup/status")
def signup_status() -> dict[str, bool]:
    """Expose whether self-service workspace registration is enabled."""
    return {"enabled": bool(get_settings().allow_public_signup)}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, session: Session = Depends(get_session)) -> TokenResponse:
    """Create a brand-new isolated personal research workspace and account.

    Never joins an existing tenant by email domain or slug.
    """
    settings = get_settings()
    if not settings.allow_public_signup:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is disabled on this server.",
        )
    email = str(payload.email).strip().lower()
    display_name = " ".join(payload.display_name.split())
    if len(display_name) < 2:
        raise HTTPException(status_code=422, detail="Full name must be at least 2 characters.")
    _enforce_rate_limit(request, "register", email)

    existing = session.scalar(select(User.id).where(User.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in instead.",
        )

    raw_prefix = re.sub(r"[^a-z0-9]+", "-", email.split("@", 1)[0]).strip("-")[:24] or "researcher"
    tenant_slug = f"ws-{raw_prefix}-{uuid4().hex[:8]}"
    tenant = Tenant(name=f"{display_name}'s Workspace", slug=tenant_slug)
    session.add(tenant)
    session.flush()

    role = Role(tenant_id=tenant.id, name="Tenant Administrator")
    session.add(role)
    session.flush()
    permission = session.scalar(select(Permission).where(Permission.key == "*"))
    if permission is None:
        permission = Permission(
            key="*",
            description="Tenant administrator wildcard permission, scoped through tenant roles.",
        )
        session.add(permission)
        session.flush()
    role.permissions.append(permission)

    user = User(
        tenant_id=tenant.id,
        email=email,
        password_hash=hash_password(payload.password),
        display_name=display_name,
        is_superuser=False,
    )
    user.roles.append(role)
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in instead.",
        ) from exc

    record, raw = create_session(session, user)
    write_audit_event(
        session,
        tenant_id=tenant.id,
        actor_user_id=user.id,
        action="auth.register.succeeded",
        resource_type="user",
        resource_id=user.id,
        metadata={"ip": client_ip(request), "tenant_slug": tenant.slug},
    )
    session.commit()
    return session_tokens(record, raw)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, session: Session = Depends(get_session)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    _enforce_rate_limit(request, "login", f"{payload.tenant_slug or 'auto'}:{email}")
    if payload.tenant_slug:
        tenant = session.scalar(select(Tenant).where(
            Tenant.slug == payload.tenant_slug, Tenant.is_active.is_(True)
        ))
        user = None if tenant is None else session.scalar(select(User).where(
            User.tenant_id == tenant.id, User.email == email, User.is_active.is_(True)
        ))
    else:
        matches = session.scalars(
            select(User)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(User.email == email, User.is_active.is_(True), Tenant.is_active.is_(True))
        ).all()
        if len(matches) > 1:
            # Fail closed on ambiguous email across multiple tenants; never guess a workspace.
            verify_password(payload.password, _dummy_hash)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "WORKSPACE_CONFLICT", "message": "Multiple workspaces match this email. Contact your administrator."},
            )
        user = matches[0] if len(matches) == 1 else None
    valid_password = verify_password(payload.password, user.password_hash if user else _dummy_hash)
    if user is None or not valid_password:
        if user is not None:
            write_audit_event(
                session,
                tenant_id=user.tenant_id,
                actor_user_id=user.id,
                action="auth.login.failed",
                resource_type="user",
                resource_id=user.id,
                metadata={"ip": client_ip(request)},
            )
            session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    mfa = session.get(UserMfa, user.id)
    if mfa is not None and mfa.enabled:
        mfa_ok = False
        if payload.totp_code:
            secret = decrypt_secret(mfa.secret_ciphertext, aad=f"mfa:{user.tenant_id}:{user.id}")
            mfa_ok = verify_totp_code(secret, payload.totp_code)
        elif payload.recovery_code:
            digest = sha256(payload.recovery_code.strip().encode("utf-8")).hexdigest()
            if digest in mfa.recovery_hashes:
                mfa.recovery_hashes = [item for item in mfa.recovery_hashes if item != digest]
                mfa_ok = True
        if not mfa_ok:
            write_audit_event(
                session,
                tenant_id=user.tenant_id,
                actor_user_id=user.id,
                action="auth.mfa.failed",
                resource_type="user",
                resource_id=user.id,
                metadata={"ip": client_ip(request)},
            )
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "MFA_REQUIRED", "message": "A valid TOTP or recovery code is required."},
                headers={"WWW-Authenticate": "Bearer"},
            )
    record, raw = create_session(session, user)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.login.succeeded",
        resource_type="auth_session",
        resource_id=record.id,
        metadata={"ip": client_ip(request)},
    )
    session.commit()
    return session_tokens(record, raw)


def session_tokens(record: AuthSession, raw: str) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user_id=record.user_id, tenant_id=record.tenant_id,
            session_id=record.id),
        expires_in=get_settings().access_token_minutes * 60,
        refresh_token=raw, session_id=record.id,
    )


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=128)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, request: Request, session: Session = Depends(get_session)) -> TokenResponse:
    _enforce_rate_limit(request, "refresh")
    try:
        record, raw = rotate_refresh(session, payload.refresh_token)
    except RefreshRejected as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh credential.") from exc
    write_audit_event(
        session,
        tenant_id=record.tenant_id,
        actor_user_id=record.user_id,
        action="auth.session.refreshed",
        resource_type="auth_session",
        resource_id=record.id,
        metadata={"ip": client_ip(request)},
    )
    session.commit()
    return session_tokens(record, raw)


@router.post("/change-password", status_code=204, response_class=Response)
def change_password(
    payload: PasswordChangeRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=422, detail="New password must differ from the current password.")
    try:
        user.password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    token_payload = decode_access_token(credentials.credentials)
    current_sid = token_payload.get("sid") if isinstance(token_payload.get("sid"), str) else None
    revoked_count = revoke_user_sessions(
        session, user.id, user.tenant_id, except_session_id=current_sid
    )
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.password.changed",
        resource_type="user",
        resource_id=user.id,
        metadata={"revoked_other_sessions": revoked_count},
    )
    session.commit()
    return Response(status_code=204)


@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    items = session.scalars(select(AuthSession).where(
        AuthSession.user_id == user.id, AuthSession.tenant_id == user.tenant_id,
        AuthSession.revoked_at.is_(None), AuthSession.expires_at > datetime.now(timezone.utc),
    ).order_by(AuthSession.created_at.desc()).limit(100)).all()
    return {"items": [{"id": item.id, "created_at": item.created_at.isoformat(),
        "expires_at": item.expires_at.isoformat()} for item in items]}


@router.delete("/sessions/{session_id}", status_code=204, response_class=Response)
def revoke(session_id: str, user: User = Depends(get_current_user),
           session: Session = Depends(get_session)) -> Response:
    revoke_session(session, session_id, user.id, user.tenant_id)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.session.revoked",
        resource_type="auth_session",
        resource_id=session_id,
    )
    session.commit()
    return Response(status_code=204)

@router.get("/me", response_model=UserProfile)
def me(user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile(
        id=user.id, tenant_id=user.tenant_id, email=user.email,
        display_name=user.display_name,
        roles=sorted(role.name for role in user.roles if role.tenant_id == user.tenant_id),
    )


@router.post("/logout", status_code=204, response_class=Response)
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    payload = decode_access_token(credentials.credentials)
    if "sid" in payload:
        revoke_session(session, payload["sid"], _user.id, _user.tenant_id)
        write_audit_event(
            session,
            tenant_id=_user.tenant_id,
            actor_user_id=_user.id,
            action="auth.logout",
            resource_type="auth_session",
            resource_id=str(payload["sid"]),
        )
        session.commit()
        return Response(status_code=204)
    session.add(RevokedAccessToken(jti=payload["jti"],
        expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc)))
    write_audit_event(
        session,
        tenant_id=_user.tenant_id,
        actor_user_id=_user.id,
        action="auth.logout",
        resource_type="access_token",
        resource_id=str(payload["jti"]),
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.get(RevokedAccessToken, payload["jti"]) is None:
            raise
    return Response(status_code=204)


class MfaVerifyRequest(BaseModel):
    totp_code: str = Field(min_length=6, max_length=12)


class MfaDisableRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    totp_code: str | None = Field(default=None, min_length=6, max_length=12)


@router.get("/mfa")
def mfa_status(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    mfa = session.get(UserMfa, user.id)
    if mfa is None:
        return {"enabled": False, "configured": False, "recovery_codes_remaining": 0, "verified_at": None}
    return {
        "enabled": mfa.enabled,
        "configured": True,
        "recovery_codes_remaining": len(mfa.recovery_hashes),
        "verified_at": mfa.verified_at.isoformat() if mfa.verified_at else None,
    }


@router.post("/mfa/enroll")
def enroll_mfa(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    existing = session.get(UserMfa, user.id)
    if existing is not None and existing.enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled. Disable it before re-enrolling.")
    secret = generate_totp_secret()
    recovery_codes = [token_urlsafe(9) for _ in range(8)]
    recovery_hashes = [sha256(code.encode("utf-8")).hexdigest() for code in recovery_codes]
    encrypted = encrypt_secret(secret, aad=f"mfa:{user.tenant_id}:{user.id}")
    if existing is None:
        existing = UserMfa(
            user_id=user.id,
            tenant_id=user.tenant_id,
            secret_ciphertext=encrypted,
            enabled=False,
            recovery_hashes=recovery_hashes,
        )
        session.add(existing)
    else:
        existing.secret_ciphertext = encrypted
        existing.enabled = False
        existing.recovery_hashes = recovery_hashes
        existing.verified_at = None
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.mfa.enrolled",
        resource_type="user_mfa",
        resource_id=user.id,
    )
    session.commit()
    issuer = quote(get_settings().app_name, safe="")
    account = quote(user.email, safe="")
    return {
        "secret": secret,
        "otpauth_uri": f"otpauth://totp/{issuer}:{account}?secret={secret}&issuer={issuer}",
        "recovery_codes": recovery_codes,
    }


@router.post("/mfa/verify")
def verify_mfa_enrollment(
    payload: MfaVerifyRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    _enforce_rate_limit(request, "mfa_verify", user.id)
    mfa = session.get(UserMfa, user.id)
    if mfa is None:
        raise HTTPException(status_code=404, detail="MFA enrollment was not started.")
    secret = decrypt_secret(mfa.secret_ciphertext, aad=f"mfa:{user.tenant_id}:{user.id}")
    if not verify_totp_code(secret, payload.totp_code):
        raise HTTPException(status_code=422, detail="Invalid TOTP verification code.")
    mfa.enabled = True
    mfa.verified_at = utc_now()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.mfa.enabled",
        resource_type="user_mfa",
        resource_id=user.id,
    )
    session.commit()
    return {"enabled": True, "verified_at": mfa.verified_at.isoformat()}


@router.post("/mfa/disable", status_code=204, response_class=Response)
def disable_mfa(
    payload: MfaDisableRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    _enforce_rate_limit(request, "mfa_disable", user.id)
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    mfa = session.get(UserMfa, user.id)
    if mfa is None or not mfa.enabled:
        return Response(status_code=204)
    secret = decrypt_secret(mfa.secret_ciphertext, aad=f"mfa:{user.tenant_id}:{user.id}")
    if not payload.totp_code or not verify_totp_code(secret, payload.totp_code):
        raise HTTPException(status_code=422, detail="A valid TOTP code is required to disable MFA.")
    session.delete(mfa)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.mfa.disabled",
        resource_type="user_mfa",
        resource_id=user.id,
    )
    session.commit()
    return Response(status_code=204)


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    scopes: list[str] = Field(min_length=1, max_length=50)
    expires_days: int | None = Field(default=90, ge=1, le=365)


def _api_key_payload(item: ApiKey) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "key_prefix": item.key_prefix,
        "scopes": item.scopes,
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        "revoked_at": item.revoked_at.isoformat() if item.revoked_at else None,
        "created_at": item.created_at.isoformat(),
    }


@router.get("/api-keys")
def list_api_keys(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(ApiKey)
        .where(ApiKey.tenant_id == user.tenant_id, ApiKey.user_id == user.id)
        .order_by(ApiKey.created_at.desc())
        .limit(100)
    ).all()
    return {"items": [_api_key_payload(item) for item in rows], "count": len(rows)}


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreate,
    user: User = Depends(require_permission("api_keys:manage")),
    session: Session = Depends(get_session),
) -> dict:
    granted = user_permissions(user)
    cleaned_scopes = sorted({scope.strip() for scope in payload.scopes if scope.strip()})
    if not cleaned_scopes:
        raise HTTPException(status_code=422, detail="At least one non-empty scope is required.")
    if not user.is_superuser and "*" not in granted and not set(cleaned_scopes) <= granted:
        raise AccessDenied("API key scopes cannot exceed your granted permissions.")
    raw_secret = "uosk_" + token_urlsafe(32)
    expires_at = utc_now() + timedelta(days=payload.expires_days) if payload.expires_days else None
    item = ApiKey(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        user_id=user.id,
        name=payload.name.strip(),
        key_prefix=raw_secret[:12],
        key_hash=sha256(raw_secret.encode("utf-8")).hexdigest(),
        scopes=cleaned_scopes,
        expires_at=expires_at,
    )
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.api_key.created",
        resource_type="api_key",
        resource_id=item.id,
        metadata={"name": item.name, "scopes": cleaned_scopes},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="An API key with this name already exists.") from exc
    session.refresh(item)
    return {**_api_key_payload(item), "api_key": raw_secret}


@router.delete("/api-keys/{key_id}", status_code=204, response_class=Response)
def revoke_api_key(
    key_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    item = session.scalar(
        select(ApiKey).where(
            ApiKey.id == key_id,
            ApiKey.tenant_id == user.tenant_id,
            ApiKey.user_id == user.id,
        )
    )
    if item is None:
        raise ResourceNotFound("API key")
    if item.revoked_at is None:
        item.revoked_at = utc_now()
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="auth.api_key.revoked",
            resource_type="api_key",
            resource_id=item.id,
        )
        session.commit()
    return Response(status_code=204)


@router.get("/sso/providers")
def list_sso_providers() -> dict:
    """List configured external OIDC providers; returns empty when SSO is disabled."""
    try:
        providers = load_configured_oidc_providers()
    except ValueError:
        return {"enabled": False, "providers": [], "status": "misconfigured"}
    return {
        "enabled": bool(providers),
        "providers": [
            {
                "provider_id": p.provider_id,
                "display_name": p.display_name,
                "scopes": list(p.scopes),
            }
            for p in providers
        ],
        "status": "configured" if providers else "not_configured",
    }


def _google_error_redirect(frontend_url: str, code: str) -> RedirectResponse:
    target = f"{frontend_url}/#google_error={quote(code, safe='')}"
    resp = RedirectResponse(url=target, status_code=302)
    resp.delete_cookie(OAUTH_COOKIE_NAME, path="/api/v1/auth/google")
    return resp


@router.get("/google/status")
def google_oauth_status() -> dict:
    """Report whether Google Sign-In is configured on the server (never exposes secrets)."""
    try:
        config = load_google_oauth_config()
    except GoogleOAuthError as exc:
        return {"enabled": False, "status": "misconfigured", "message": exc.message}
    if config is None:
        return {
            "enabled": False,
            "status": "not_configured",
            "message": "Google Sign-In is not configured on this server.",
        }
    return {
        "enabled": True,
        "status": "configured",
        "authorization_endpoint": GOOGLE_AUTH_ENDPOINT,
        "pkce": "S256",
    }


@router.get("/email/status")
def get_email_status() -> dict:
    """Expose whether outbound transactional email (Resend / SMTP) is configured."""
    return email_provider_status()


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(payload: ForgotPasswordRequest, request: Request, session: Session = Depends(get_session)) -> dict:
    """Non-enumerating password reset request endpoint using Resend/SMTP when configured."""
    email = str(payload.email).strip().lower()
    _enforce_rate_limit(request, "forgot_password", email)
    status_info = email_provider_status()
    if status_info["configured"]:
        user = session.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
        if user is not None:
            send_email(
                to_email=user.email,
                subject="Rakshika Password Reset Request",
                text_body=(
                    "A password reset was requested for your Rakshika account.\n\n"
                    "If you did not request this, you can safely ignore this email.\n"
                    "Please contact your workspace administrator to complete verification."
                ),
            )
        return {
            "status": "accepted",
            "message": "If an active account matches that email, password recovery instructions have been sent.",
        }
    return {
        "status": "accepted",
        "message": "If an active account matches that email, contact your workspace administrator to reset your password (email delivery is not configured on this server).",
    }


@router.get("/google/login")
def google_oauth_login(
    request: Request,
    tenant_slug: str | None = None,
) -> RedirectResponse:
    """Start Google OAuth 2.0 / OIDC Authorization Code Flow with PKCE S256."""
    _enforce_rate_limit(request, "google_login")
    clean_slug = (tenant_slug or "").strip().lower()
    if clean_slug and (len(clean_slug) < 3 or len(clean_slug) > 80):
        raise HTTPException(status_code=422, detail="A valid workspace slug is required.")
    try:
        config = load_google_oauth_config()
    except GoogleOAuthError as exc:
        raise HTTPException(status_code=503, detail={"code": exc.code, "message": exc.message}) from exc
    if config is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "GOOGLE_NOT_CONFIGURED", "message": "Google Sign-In is not configured."},
        )
    state, _nonce, _verifier, challenge, cookie_token = create_oauth_transaction(tenant_slug=clean_slug)
    auth_url = build_google_authorization_url(
        config,
        state=state,
        nonce=_nonce,
        code_challenge=challenge,
    )
    settings = get_settings()
    response = RedirectResponse(url=auth_url, status_code=302)
    response.set_cookie(
        key=OAUTH_COOKIE_NAME,
        value=cookie_token,
        max_age=OAUTH_STATE_TTL_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=settings.app_env.lower() == "production",
        path="/api/v1/auth/google",
    )
    return response


@router.get("/google/callback")
def google_oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    session: Session = Depends(get_session),
) -> RedirectResponse:
    """Validate Google OAuth callback, ID token, state, nonce, and explicit tenant membership."""
    _enforce_rate_limit(request, "google_callback")
    try:
        config = load_google_oauth_config()
    except GoogleOAuthError as exc:
        raise HTTPException(status_code=503, detail={"code": exc.code, "message": exc.message}) from exc
    if config is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "GOOGLE_NOT_CONFIGURED", "message": "Google Sign-In is not configured."},
        )
    if error:
        safe_err = "cancelled" if error == "access_denied" else "oauth_error"
        return _google_error_redirect(config.frontend_url, safe_err)
    if not code:
        return _google_error_redirect(config.frontend_url, "missing_code")
    try:
        tx = decode_oauth_transaction(request.cookies.get(OAUTH_COOKIE_NAME))
        validate_callback_state(str(tx["state"]), state)
        token_data = exchange_code_for_tokens(
            config,
            code=code,
            code_verifier=str(tx["code_verifier"]),
        )
        claims = verify_google_id_token(
            token_data["id_token"],
            config=config,
            expected_nonce=str(tx["nonce"]),
        )
    except GoogleOAuthError as exc:
        return _google_error_redirect(config.frontend_url, exc.code)

    email = str(claims["email"]).strip().lower()
    tenant_slug = str(tx.get("tenant_slug") or "").strip().lower()
    if tenant_slug:
        tenant = session.scalar(
            select(Tenant).where(Tenant.slug == tenant_slug, Tenant.is_active.is_(True))
        )
        user = (
            None
            if tenant is None
            else session.scalar(
                select(User).where(
                    User.tenant_id == tenant.id,
                    User.email == email,
                    User.is_active.is_(True),
                )
            )
        )
    else:
        matches = session.scalars(
            select(User)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(User.email == email, User.is_active.is_(True), Tenant.is_active.is_(True))
        ).all()
        if len(matches) > 1:
            return _google_error_redirect(config.frontend_url, "workspace_conflict")
        user = matches[0] if len(matches) == 1 else None
    # Explicit account-linking policy: never auto-provision or grant tenant access by email domain.
    if user is None:
        return _google_error_redirect(config.frontend_url, "account_not_linked")
    record, raw_refresh = create_session(session, user)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="auth.google.login.succeeded",
        resource_type="auth_session",
        resource_id=record.id,
        metadata={"ip": client_ip(request), "provider": "google"},
    )
    session.commit()
    tokens = session_tokens(record, raw_refresh)
    fragment = urlencode({
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "session_id": tokens.session_id,
    })
    response = RedirectResponse(url=f"{config.frontend_url}/#google_auth={quote(fragment, safe='=&')}", status_code=302)
    response.delete_cookie(OAUTH_COOKIE_NAME, path="/api/v1/auth/google")
    return response
