"""Authentication and authorization dependencies."""
from datetime import datetime, timezone
from hashlib import sha256

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.auth import InvalidCredentials, decode_access_token
from universal_os.core.errors import AccessDenied, AuthenticationRequired
from universal_os.db import get_session
from universal_os.models import ApiKey, AuthSession, RevokedAccessToken, Tenant, User

bearer = HTTPBearer(auto_error=False)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationRequired("A bearer access token is required.")
    token = credentials.credentials
    api_scopes: set[str] | None = None
    if token.startswith("uosk_"):
        digest = sha256(token.encode("utf-8")).hexdigest()
        key_row = session.scalar(select(ApiKey).where(ApiKey.key_hash == digest))
        now = datetime.now(timezone.utc)
        if (
            key_row is None
            or key_row.revoked_at is not None
            or (key_row.expires_at is not None and _as_utc(key_row.expires_at) <= now)
        ):
            raise AuthenticationRequired("The API key is invalid, revoked, or expired.")
        user_id, tenant_id = key_row.user_id, key_row.tenant_id
        api_scopes = set(key_row.scopes)
    else:
        try:
            payload = decode_access_token(token)
        except InvalidCredentials as exc:
            raise AuthenticationRequired("The access token is invalid or expired.") from exc
        if session.get(RevokedAccessToken, payload["jti"]) is not None:
            raise AuthenticationRequired("The access token was revoked.")
        if "sid" in payload:
            if not isinstance(payload["sid"], str):
                raise AuthenticationRequired("Invalid session.")
            active = session.scalar(select(AuthSession.id).where(
                AuthSession.id == payload["sid"], AuthSession.user_id == payload["sub"],
                AuthSession.tenant_id == payload["tenant_id"], AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(timezone.utc),
            ))
            if active is None:
                raise AuthenticationRequired("The session is expired or revoked.")
        user_id, tenant_id = payload["sub"], payload["tenant_id"]

    user = session.scalar(select(User).where(
        User.id == user_id, User.tenant_id == tenant_id,
        User.is_active.is_(True),
    ))
    if user is None:
        raise AuthenticationRequired("The account is inactive or unavailable.")
    tenant = session.get(Tenant, user.tenant_id)
    if tenant is None or not tenant.is_active:
        raise AuthenticationRequired("The organization is inactive.")
    if api_scopes is not None:
        user._api_key_scopes = api_scopes  # type: ignore[attr-defined]
    return user


def user_permissions(user: User) -> set[str]:
    """Return effective tenant-scoped permission keys for the authenticated user."""
    granted = {
        item.key
        for role in user.roles
        if role.tenant_id == user.tenant_id
        for item in role.permissions
    }
    api_scopes: set[str] | None = getattr(user, "_api_key_scopes", None)
    if api_scopes is None:
        return granted
    if "*" in granted:
        return set(api_scopes)
    if "*" in api_scopes:
        return granted
    return granted & api_scopes


def has_any_permission(user: User, *permissions: str) -> bool:
    api_scopes: set[str] | None = getattr(user, "_api_key_scopes", None)
    if api_scopes is not None and "*" not in api_scopes and not any(p in api_scopes for p in permissions):
        return False
    if user.is_superuser:
        return True
    granted = user_permissions(user)
    return "*" in granted or any(permission in granted for permission in permissions)


def require_permission(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if has_any_permission(user, permission):
            return user
        raise AccessDenied()
    return dependency


def require_any_permission(*permissions: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if has_any_permission(user, *permissions):
            return user
        raise AccessDenied()
    return dependency
