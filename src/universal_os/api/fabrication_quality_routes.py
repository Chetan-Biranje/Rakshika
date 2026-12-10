"""Quantity inspection and independent quality review for completed fabrication orders."""
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.api.fabrication_order_routes import Versioned, claim_order, payload
from universal_os.catalog.department_work import department_access
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.core.site_scope import find_site_order
from universal_os.db import get_session
from universal_os.models import FabricationQualityInspection, User, utc_now

router = APIRouter(prefix="/fabrication/work-orders", tags=["fabrication quality"])


class InspectionCreate(Versioned):
    reference: Code
    checked_quantity: int = Field(strict=True, ge=1, le=1000000)
    defect_quantity: int = Field(strict=True, ge=0, le=1000000)
    findings: str = Field(min_length=1, max_length=4000)
    corrective_action: str = Field(default="", max_length=4000)


class InspectionDecision(Versioned):
    decision: Literal["accepted", "rejected"]
    note: str = Field(min_length=1, max_length=2000)


def inspection_payload(row):
    return {
        "id": row.id, "order_id": row.order_id, "reference": row.reference,
        "attempt": row.attempt, "checked_quantity": row.checked_quantity,
        "defect_quantity": row.defect_quantity, "findings": row.findings,
        "corrective_action": row.corrective_action, "status": row.status,
        "result": "pass" if row.defect_quantity == 0 else "fail",
        "created_by": row.created_by, "decided_by": row.decided_by,
        "decision_note": row.decision_note, "created_at": row.created_at.isoformat(),
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }


def scope(user, order):
    return (FabricationQualityInspection.tenant_id == user.tenant_id,
            FabricationQualityInspection.order_id == order.id)


def latest_inspection(session, user, order):
    return session.scalar(select(FabricationQualityInspection).where(*scope(user, order))
                          .order_by(FabricationQualityInspection.attempt.desc()).limit(1))


def quality_status(row):
    if row is None:
        return "not_inspected"
    if row.status == "submitted":
        return "awaiting_review"
    if row.status == "accepted" and row.defect_quantity == 0:
        return "quality_accepted"
    return "reinspection_required"


def result(order, inspection):
    return {"order": payload(order), "inspection": inspection_payload(inspection),
            "quality_status": quality_status(inspection)}


@router.get("/{order_id}/quality")
def list_inspections(order_id: str, limit: int = Query(50, ge=1, le=100),
                     offset: int = Query(0, ge=0, le=10000),
                     user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    require_department(user, "D11", "read")
    order = find_site_order(order_id, user, session)
    rows = session.scalars(select(FabricationQualityInspection).where(*scope(user, order))
                           .order_by(FabricationQualityInspection.attempt.desc())
                           .offset(offset).limit(limit + 1)).all()
    return {"order": payload(order), "items": [inspection_payload(row) for row in rows[:limit]],
            "quality_status": quality_status(latest_inspection(session, user, order)),
            "access": department_access(user, "D11"),
            "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/{order_id}/quality", status_code=201)
def submit_inspection(order_id: str, body: InspectionCreate, user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    require_department(user, "D11", "manage")
    order = find_site_order(order_id, user, session)
    if order.created_by == user.id:
        raise AccessDenied("Work order creator cannot inspect their own order.")
    if order.status != "completed" or order.version != body.expected_version:
        raise HTTPException(409, detail="Inspection requires a completed order at the current version.")
    if body.checked_quantity != order.completed_quantity or body.defect_quantity > body.checked_quantity:
        raise HTTPException(422, detail="Inspect the entire completed quantity; defects cannot exceed it.")
    if not body.findings.strip():
        raise HTTPException(422, detail="Inspection findings are required.")
    claim_order(session, user, order, body.expected_version, {})
    previous = latest_inspection(session, user, order)
    if previous is not None:
        if quality_status(previous) != "reinspection_required":
            session.rollback()
            raise HTTPException(409, detail="Previous inspection is pending or quality is already accepted.")
        if not body.corrective_action.strip():
            session.rollback()
            raise HTTPException(422, detail="Document corrective action before reinspection.")
    row = FabricationQualityInspection(
        id=str(uuid4()), tenant_id=user.tenant_id, order_id=order.id,
        attempt=previous.attempt + 1 if previous else 1, created_by=user.id,
        **body.model_dump(exclude={"expected_version"}),
    )
    session.add(row)
    record_audit(session, user, "fabrication.quality.submit", row.__tablename__, row.id,
                 {"order_id": order.id, "attempt": row.attempt, "defect_quantity": row.defect_quantity})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Inspection reference or attempt already exists.") from exc
    session.refresh(row)
    session.refresh(order)
    return result(order, row)


@router.post("/{order_id}/quality/{inspection_id}/decision")
def decide_inspection(order_id: str, inspection_id: str, body: InspectionDecision,
                      user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    require_department(user, "D11", "approve")
    order = find_site_order(order_id, user, session)
    if order.status != "completed" or order.version != body.expected_version:
        raise HTTPException(409, detail="Order changed; reload before reviewing.")
    row = session.scalar(select(FabricationQualityInspection).where(
        *scope(user, order), FabricationQualityInspection.id == inspection_id,
    ))
    if row is None:
        raise ResourceNotFound("Quality inspection")
    if user.id in (order.created_by, row.created_by):
        raise AccessDenied("Order creator and inspector cannot decide this inspection.")
    if row.status != "submitted" or not body.note.strip():
        raise HTTPException(409 if row.status != "submitted" else 422,
                            detail="A pending inspection and review note are required.")
    claim_order(session, user, order, body.expected_version, {})
    changed = session.execute(update(FabricationQualityInspection).where(
        *scope(user, order), FabricationQualityInspection.id == row.id,
        FabricationQualityInspection.status == "submitted",
    ).values(status=body.decision, decided_by=user.id,
             decision_note=body.note, decided_at=utc_now()))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Inspection already decided.")
    record_audit(session, user, "fabrication.quality.decision", row.__tablename__, row.id,
                 {"order_id": order.id, "decision": body.decision})
    session.commit()
    session.refresh(row)
    session.refresh(order)
    return result(order, row)
