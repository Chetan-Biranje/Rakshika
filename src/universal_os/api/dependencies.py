"""Authentication and authorization dependencies."""
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from universal_os.auth import InvalidCredentials, decode_access_token
from universal_os.core.errors import AccessDenied, AuthenticationRequired
from universal_os.db import get_session
from universal_os.models import AuthSession, RevokedAccessToken, Tenant, User

bearer = HTTPBearer(auto_error=False)

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationRequired("A bearer access token is required.")
    try:
        payload = decode_access_token(credentials.credentials)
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
    user = session.scalar(select(User).where(
        User.id == payload["sub"], User.tenant_id == payload["tenant_id"],
        User.is_active.is_(True),
    ))
    if user is None:
        raise AuthenticationRequired("The account is inactive or unavailable.")
    tenant = session.get(Tenant, user.tenant_id)
    if tenant is None or not tenant.is_active:
        raise AuthenticationRequired("The organization is inactive.")
    return user

def require_permission(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        granted = {
            item.key for role in user.roles if role.tenant_id == user.tenant_id
            for item in role.permissions
        }
        if user.is_superuser or "*" in granted or permission in granted:
            return user
        raise AccessDenied()
    return dependency
