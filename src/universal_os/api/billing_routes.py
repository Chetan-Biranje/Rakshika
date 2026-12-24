"""Tenant subscription and trial lifecycle APIs; payment processing is not included."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.billing.plans import PLANS, list_plans
from universal_os.billing.entitlements import public_entitlements
from universal_os.core.audit import write_audit_event
from universal_os.db import get_session
from universal_os.models import AuditEvent, Subscription, User

router = APIRouter(prefix="/billing", tags=["billing and licensing"])
TRIAL_DAYS = 45


class TrialStart(BaseModel):
    plan_id: str = Field(default="enterprise", pattern="^(premium|business|enterprise)$")


def subscription_payload(item: Subscription) -> dict:
    return {
        "id": item.id, "plan_id": item.plan_id, "status": item.status,
        "trial_started_at": item.trial_started_at.isoformat() if item.trial_started_at else None,
        "trial_ends_at": item.trial_ends_at.isoformat() if item.trial_ends_at else None,
        "current_period_end": item.current_period_end.isoformat() if item.current_period_end else None,
        "created_at": item.created_at.isoformat(), "updated_at": item.updated_at.isoformat(),
    }


def write_audit(session: Session, user: User, action: str, resource_id: str, metadata: dict | None = None) -> None:
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action=action,
        resource_type="subscription",
        resource_id=resource_id,
        metadata=metadata,
    )


@router.get("/plans")
def plans() -> dict:
    return {"items": list_plans(), "count": len(PLANS), "currency": "INR"}


@router.get("/entitlements")
def entitlements(user: User = Depends(get_current_user)) -> dict:
    return public_entitlements(user.tenant_id)


@router.get("/subscription")
def current_subscription(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    item = session.scalar(select(Subscription).where(Subscription.tenant_id == user.tenant_id))
    return {"subscription": subscription_payload(item) if item else None}


@router.post("/trial", status_code=status.HTTP_201_CREATED)
def start_trial(
    payload: TrialStart,
    user: User = Depends(require_permission("billing:manage")),
    session: Session = Depends(get_session),
) -> dict:
    existing = session.scalar(select(Subscription).where(Subscription.tenant_id == user.tenant_id))
    if existing is not None:
        raise HTTPException(status_code=409, detail={"code": "SUBSCRIPTION_EXISTS", "message": "A subscription record already exists for this organization. Contact an administrator to change its billing state."})
    now = datetime.now(timezone.utc)
    item = Subscription(
        id=str(uuid4()), tenant_id=user.tenant_id, plan_id=payload.plan_id,
        status="trial", trial_started_at=now, trial_ends_at=now + timedelta(days=TRIAL_DAYS),
        current_period_end=now + timedelta(days=TRIAL_DAYS), created_by=user.id,
    )
    session.add(item)
    write_audit(session, user, "billing.trial.started", item.id, {"plan_id": payload.plan_id, "trial_days": TRIAL_DAYS})
    session.commit()
    session.refresh(item)
    return subscription_payload(item)


@router.post("/subscription/cancel")
def cancel_subscription(
    user: User = Depends(require_permission("billing:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = session.scalar(select(Subscription).where(Subscription.tenant_id == user.tenant_id))
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "SUBSCRIPTION_NOT_FOUND", "message": "No subscription exists for this organization."})
    if item.status == "cancelled":
        return subscription_payload(item)
    item.status = "cancelled"
    item.cancelled_at = datetime.now(timezone.utc)
    write_audit(session, user, "billing.subscription.cancelled", item.id, {"plan_id": item.plan_id})
    session.commit()
    session.refresh(item)
    return subscription_payload(item)


@router.get("/audit")
def list_audit_events(
    limit: int = 50,
    user: User = Depends(require_permission("audit:read")),
    session: Session = Depends(get_session),
) -> dict:
    bounded_limit = min(max(limit, 1), 200)
    items = session.scalars(
        select(AuditEvent).where(AuditEvent.tenant_id == user.tenant_id)
        .order_by(AuditEvent.created_at.desc()).limit(bounded_limit)
    ).all()
    return {"items": [{
        "id": item.id, "actor_user_id": item.actor_user_id, "action": item.action,
        "resource_type": item.resource_type, "resource_id": item.resource_id,
        "metadata": item.metadata_json, "created_at": item.created_at.isoformat(),
    } for item in items], "count": len(items)}
