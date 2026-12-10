"""Tenant-scoped authentication endpoints. Account creation is intentionally not public."""
from datetime import datetime, timezone
from secrets import token_urlsafe
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from universal_os.auth import create_access_token, decode_access_token, hash_password, verify_password
from universal_os.api.dependencies import bearer, get_current_user
from universal_os.config import get_settings
from universal_os.db import get_session
from universal_os.models import AuthSession, RevokedAccessToken, Tenant, User
from universal_os.identity_sessions import RefreshRejected, create_session, rotate_refresh, revoke_session

router = APIRouter(prefix="/auth", tags=["authentication"])
_dummy_hash = hash_password(token_urlsafe(32))

class LoginRequest(BaseModel):
    tenant_slug: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)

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

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: Session = Depends(get_session)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    tenant = session.scalar(select(Tenant).where(
        Tenant.slug == payload.tenant_slug, Tenant.is_active.is_(True)
    ))
    user = None if tenant is None else session.scalar(select(User).where(
        User.tenant_id == tenant.id, User.email == email, User.is_active.is_(True)
    ))
    valid_password = verify_password(payload.password, user.password_hash if user else _dummy_hash)
    if user is None or not valid_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid organization, email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    record, raw = create_session(session, user)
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


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, session: Session = Depends(get_session)) -> TokenResponse:
    try:
        record, raw = rotate_refresh(session, payload.refresh_token)
    except RefreshRejected as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh credential.") from exc
    return session_tokens(record, raw)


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
        session.commit()
        return Response(status_code=204)
    session.add(RevokedAccessToken(jti=payload["jti"],
        expires_at=datetime.fromtimestamp(payload["exp"], timezone.utc)))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        if session.get(RevokedAccessToken, payload["jti"]) is None:
            raise
    return Response(status_code=204)
