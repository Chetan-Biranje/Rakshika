"""Authenticated pull/ack contract for the existing external automation runner."""
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Input
from universal_os.api.dependencies import require_permission
from universal_os.automation.integration_events import visible_actions
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.models import IntegrationEvent, User, utc_now

router = APIRouter(prefix="/integrations/events", tags=["integration event delivery"])
MAX_ATTEMPTS = 5
LEASE_SECONDS = 120
consumer = require_permission("integrations:events:consume")


class Acknowledge(Input):
    lease_id: UUID


def allowed(user):
    actions = visible_actions(user)
    if not actions:
        raise AccessDenied("Department read permission is required.")
    return actions


@router.post("/claim")
def claim(user: User = Depends(consumer), session: Session = Depends(get_session)):
    actions = allowed(user)
    now = utc_now()
    event = IntegrationEvent
    scope = (event.tenant_id == user.tenant_id, event.action.in_(actions))
    expired = and_(event.status == "leased", event.lease_until <= now)
    session.execute(update(event).where(*scope, expired, event.attempts >= MAX_ATTEMPTS)
                    .values(status="blocked"))
    eligible = (*scope, event.attempts < MAX_ATTEMPTS,
                or_(event.status == "pending", expired))
    candidate = session.execute(select(event.id, event.attempts).where(*eligible)
                                .order_by(event.created_at, event.id).limit(1)).one_or_none()
    if candidate is None:
        session.commit()
        return {"event": None}
    lease_id = str(uuid4())
    changed = session.execute(update(event).where(
        *eligible, event.id == candidate.id, event.attempts == candidate.attempts,
    ).values(status="leased", attempts=candidate.attempts + 1, leased_by=user.id,
             lease_id=lease_id, lease_until=now + timedelta(seconds=LEASE_SECONDS)))
    if changed.rowcount != 1:
        session.rollback()
        return {"event": None}
    row = session.get(event, candidate.id)
    data = {"id": row.id, "action": row.action, "created_at": row.created_at.isoformat(),
            "attempt": row.attempts, "lease_id": lease_id, "lease_seconds": LEASE_SECONDS}
    session.commit()
    return {"event": data}


@router.post("/{event_id}/ack")
def acknowledge(event_id: str, body: Acknowledge, user: User = Depends(consumer),
                session: Session = Depends(get_session)):
    actions = allowed(user)
    event = IntegrationEvent
    scope = (event.id == event_id, event.tenant_id == user.tenant_id,
             event.action.in_(actions))
    row = session.scalar(select(event).where(*scope))
    if row is None:
        raise ResourceNotFound("Integration event")
    lease = str(body.lease_id)
    if row.leased_by != user.id or row.lease_id != lease:
        raise HTTPException(409, detail="Lease is no longer owned by this consumer.")
    if row.status == "acknowledged":
        return {"id": row.id, "acknowledged": True}
    now = utc_now()
    changed = session.execute(update(event).where(
        *scope, event.status == "leased", event.leased_by == user.id,
        event.lease_id == lease, event.lease_until > now,
    ).values(status="acknowledged", acknowledged_at=now).execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Lease expired or changed.")
    session.commit()
    return {"id": event_id, "acknowledged": True}


@router.get("/blocked-count")
def blocked_count(user: User = Depends(consumer), session: Session = Depends(get_session)):
    from sqlalchemy import func
    event = IntegrationEvent
    total = session.scalar(select(func.count()).select_from(event).where(
        event.tenant_id == user.tenant_id, event.action.in_(allowed(user)),
        or_(event.status == "blocked",
            and_(event.status == "leased", event.attempts >= MAX_ATTEMPTS,
                 event.lease_until <= utc_now())),
    ))
    return {"blocked": int(total)}
