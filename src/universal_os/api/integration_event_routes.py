"""Authenticated pull/ack contract, dead-letter requeue, and webhook registry."""
from datetime import timedelta
import hashlib
import hmac
from secrets import token_urlsafe
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Input
from universal_os.api.dependencies import require_permission
from universal_os.automation.integration_events import EVENT_DEPARTMENTS, visible_actions
from universal_os.config import get_settings
from universal_os.core.audit import write_audit_event
from universal_os.core.crypto import encrypt_secret
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.core.net import validate_outbound_url
from universal_os.db import get_session
from universal_os.models import IntegrationEvent, User, WebhookEndpoint, utc_now

router = APIRouter(prefix="/integrations", tags=["integration event delivery"])
MAX_ATTEMPTS = 5
LEASE_SECONDS = 120
consumer = require_permission("integrations:events:consume")
webhook_admin = require_permission("integrations:webhooks:manage")


class Acknowledge(Input):
    lease_id: UUID


class WebhookCreate(Input):
    name: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=8, max_length=512)
    events: list[str] = Field(min_length=1, max_length=32)


class WebhookUpdate(Input):
    is_active: bool | None = None
    events: list[str] | None = Field(default=None, min_length=1, max_length=32)


def validate_webhook_url(url: str) -> str:
    """Validate webhook destination URLs and block SSRF targets."""
    try:
        return validate_outbound_url(
            url,
            allow_http=(get_settings().app_env != "production"),
            allow_private_and_loopback=False,
            label="Webhook",
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def sign_webhook_payload(secret: str, raw_body: bytes) -> str:
    """Compute HMAC-SHA256 signature for outbound webhook verification."""
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def allowed(user):
    actions = visible_actions(user)
    if not actions:
        raise AccessDenied("Department read permission is required.")
    return actions


@router.get("/events")
def list_events(
    event_status: str | None = Query(default=None, alias="status", pattern="^(pending|leased|acknowledged|blocked)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(consumer),
    session: Session = Depends(get_session),
) -> dict:
    actions = allowed(user)
    query = select(IntegrationEvent).where(
        IntegrationEvent.tenant_id == user.tenant_id,
        IntegrationEvent.action.in_(actions),
    )
    if event_status:
        query = query.where(IntegrationEvent.status == event_status)
    rows = session.scalars(
        query.order_by(IntegrationEvent.created_at.desc(), IntegrationEvent.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [
        {
            "id": row.id,
            "action": row.action,
            "status": row.status,
            "attempts": row.attempts,
            "created_at": row.created_at.isoformat(),
            "acknowledged_at": row.acknowledged_at.isoformat() if row.acknowledged_at else None,
        }
        for row in rows[:limit]
    ]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/events/{event_id}/requeue")
def requeue_blocked_event(
    event_id: str,
    user: User = Depends(consumer),
    session: Session = Depends(get_session),
) -> dict:
    actions = allowed(user)
    row = session.scalar(
        select(IntegrationEvent).where(
            IntegrationEvent.id == event_id,
            IntegrationEvent.tenant_id == user.tenant_id,
            IntegrationEvent.action.in_(actions),
        )
    )
    if row is None:
        raise ResourceNotFound("Integration event")
    if row.status != "blocked":
        raise HTTPException(status_code=409, detail="Only blocked events can be requeued.")
    row.status = "pending"
    row.attempts = 0
    row.lease_id = None
    row.leased_by = None
    row.lease_until = None
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="integrations.event.requeue",
        resource_type="integration_event",
        resource_id=row.id,
    )
    session.commit()
    return {"id": row.id, "status": row.status, "attempts": row.attempts}


@router.post("/events/claim")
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


@router.post("/events/{event_id}/ack")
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


@router.get("/events/blocked-count")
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


def _webhook_payload(item: WebhookEndpoint) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "url": item.url,
        "events": item.events,
        "is_active": item.is_active,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


@router.get("/webhooks")
def list_webhooks(
    user: User = Depends(webhook_admin),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(WebhookEndpoint)
        .where(WebhookEndpoint.tenant_id == user.tenant_id)
        .order_by(WebhookEndpoint.created_at.desc())
        .limit(100)
    ).all()
    items = [_webhook_payload(row) for row in rows]
    return {"items": items, "count": len(items)}


@router.post("/webhooks", status_code=201)
def create_webhook(
    body: WebhookCreate,
    user: User = Depends(webhook_admin),
    session: Session = Depends(get_session),
) -> dict:
    url = validate_webhook_url(body.url)
    events = sorted({ev.strip() for ev in body.events if ev.strip()})
    if not events or any(ev not in EVENT_DEPARTMENTS for ev in events):
        raise HTTPException(status_code=422, detail="Webhook events must belong to the allowlisted event catalog.")
    webhook_id = str(uuid4())
    raw_secret = "whsec_" + token_urlsafe(32)
    row = WebhookEndpoint(
        id=webhook_id,
        tenant_id=user.tenant_id,
        name=body.name.strip(),
        url=url,
        events=events,
        secret_ciphertext=encrypt_secret(raw_secret, aad=f"webhook:{user.tenant_id}:{webhook_id}"),
        created_by=user.id,
    )
    session.add(row)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="integrations.webhook.create",
        resource_type="webhook_endpoint",
        resource_id=row.id,
        metadata={"events": events},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Webhook name already exists.") from exc
    session.refresh(row)
    return {**_webhook_payload(row), "signing_secret": raw_secret}


@router.patch("/webhooks/{webhook_id}")
def update_webhook(
    webhook_id: str,
    body: WebhookUpdate,
    user: User = Depends(webhook_admin),
    session: Session = Depends(get_session),
) -> dict:
    row = session.scalar(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == webhook_id, WebhookEndpoint.tenant_id == user.tenant_id
        )
    )
    if row is None:
        raise ResourceNotFound("Webhook endpoint")
    if body.is_active is not None:
        row.is_active = body.is_active
    if body.events is not None:
        events = sorted({ev.strip() for ev in body.events if ev.strip()})
        if not events or any(ev not in EVENT_DEPARTMENTS for ev in events):
            raise HTTPException(status_code=422, detail="Invalid webhook events.")
        row.events = events
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="integrations.webhook.update",
        resource_type="webhook_endpoint",
        resource_id=row.id,
        metadata={"is_active": row.is_active},
    )
    session.commit()
    session.refresh(row)
    return _webhook_payload(row)


@router.delete("/webhooks/{webhook_id}", status_code=204, response_class=Response)
def delete_webhook(
    webhook_id: str,
    user: User = Depends(webhook_admin),
    session: Session = Depends(get_session),
) -> Response:
    row = session.scalar(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == webhook_id, WebhookEndpoint.tenant_id == user.tenant_id
        )
    )
    if row is None:
        raise ResourceNotFound("Webhook endpoint")
    session.delete(row)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="integrations.webhook.delete",
        resource_type="webhook_endpoint",
        resource_id=webhook_id,
    )
    session.commit()
    return Response(status_code=204)
