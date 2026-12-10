"""Opaque rotating refresh credentials; never persist raw refresh secrets."""
from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from universal_os.config import get_settings
from universal_os.models import AuthSession, RefreshCredential, Tenant, User, utc_now


class RefreshRejected(ValueError):
    pass


def digest_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def issue_refresh(db: Session, record: AuthSession) -> str:
    raw = token_urlsafe(48)
    db.add(RefreshCredential(digest=digest_token(raw), session_id=record.id))
    return raw


def create_session(db: Session, user: User) -> tuple[AuthSession, str]:
    record = AuthSession(user_id=user.id, tenant_id=user.tenant_id,
        expires_at=utc_now() + timedelta(days=get_settings().refresh_session_days))
    db.add(record)
    db.flush()
    raw = issue_refresh(db, record)
    db.commit()
    return record, raw


def rotate_refresh(db: Session, raw: str) -> tuple[AuthSession, str]:
    digest = digest_token(raw)
    session_id = db.scalar(select(RefreshCredential.session_id).where(
        RefreshCredential.digest == digest))
    if session_id is None:
        raise RefreshRejected()
    # A conditional write serializes refresh/revocation on PostgreSQL and SQLite.
    # Never revoke a session merely because an unknown credential was supplied.
    now = utc_now()
    lock = db.execute(update(AuthSession).where(
        AuthSession.id == session_id, AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now,
    ).values(id=AuthSession.id))
    if lock.rowcount != 1:
        db.rollback()
        raise RefreshRejected()
    record = db.get(AuthSession, session_id)
    credential = db.get(RefreshCredential, digest, populate_existing=True)
    if credential is None or record is None:
        db.rollback()
        raise RefreshRejected()
    if credential.used_at is not None:
        record.revoked_at = now
        db.commit()
        raise RefreshRejected()
    user = db.scalar(select(User).where(User.id == record.user_id,
        User.tenant_id == record.tenant_id, User.is_active.is_(True)))
    tenant = db.get(Tenant, record.tenant_id)
    if user is None or tenant is None or not tenant.is_active:
        record.revoked_at = now
        db.commit()
        raise RefreshRejected()
    credential.used_at = now
    replacement = issue_refresh(db, record)
    db.commit()
    return record, replacement


def revoke_session(db: Session, session_id: str, user_id: str, tenant_id: str) -> None:
    db.execute(update(AuthSession).where(AuthSession.id == session_id,
        AuthSession.user_id == user_id, AuthSession.tenant_id == tenant_id,
        AuthSession.revoked_at.is_(None)).values(revoked_at=utc_now()))
