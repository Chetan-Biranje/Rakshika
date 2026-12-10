"""Tenant-scoped fabrication work orders and audited progress."""
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, Name, find_record
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.catalog.department_work import department_access
from universal_os.core.errors import AccessDenied
from universal_os.core.site_scope import find_site_order, require_site, site_predicates
from universal_os.db import get_session
from universal_os.core.warehouse_stock import allocated_quantity, claim_stock_version, reserved_quantity
from universal_os.models import (
    FabricationJobCard, FabricationMaterialMovement, FabricationWorkOrder, InventoryItem, User, utc_now,
)

router = APIRouter(prefix="/fabrication/work-orders", tags=["fabrication work orders"])


class OrderCreate(Input):
    reference: Code
    site_code: Code
    title: Name
    planned_date: date
    target_quantity: int = Field(strict=True, ge=1, le=1000000)


class Versioned(Input):
    expected_version: int = Field(strict=True, ge=1, le=2147483646)


class OrderDecision(Versioned):
    decision: Literal["approved", "rejected"]


class Progress(Versioned):
    quantity: int = Field(strict=True, ge=1, le=1000000)


def payload(item):
    return {
        "id": item.id, "reference": item.reference, "site_code": item.site_code,
        "title": item.title, "planned_date": item.planned_date.isoformat(),
        "target_quantity": item.target_quantity, "completed_quantity": item.completed_quantity,
        "status": item.status, "version": item.version,
        "created_by": item.created_by, "decided_by": item.decided_by,
        "created_at": item.created_at.isoformat(), "updated_at": item.updated_at.isoformat(),
    }


def transition(session, user, item, expected_version, values, action, metadata):
    # Compare both state and version in SQL, rather than trusting the earlier read.
    result = session.execute(update(FabricationWorkOrder).where(
        FabricationWorkOrder.id == item.id,
        FabricationWorkOrder.tenant_id == user.tenant_id,
        FabricationWorkOrder.version == expected_version,
        FabricationWorkOrder.status == item.status,
    ).values(**values, version=expected_version + 1, updated_at=utc_now()))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Work order changed; reload before retrying.")
    record_audit(session, user, action, FabricationWorkOrder.__tablename__, item.id, metadata)
    session.commit()
    session.refresh(item)
    return payload(item)


@router.get("")
def list_orders(limit: int = Query(50, ge=1, le=100),
                offset: int = Query(0, ge=0, le=10000),
                user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    rows = session.scalars(select(FabricationWorkOrder).where(
        FabricationWorkOrder.tenant_id == user.tenant_id,
        *site_predicates(user, FabricationWorkOrder.site_code),
    ).order_by(FabricationWorkOrder.created_at.desc(), FabricationWorkOrder.id)
        .offset(offset).limit(limit + 1)).all()
    return {"items": [payload(item) for item in rows[:limit]],
            "access": department_access(user, "D17"),
            "next_offset": offset + limit if len(rows) > limit else None}


@router.post("", status_code=201)
def create_order(body: OrderCreate, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    require_site(session, user, body.site_code)
    item = FabricationWorkOrder(id=str(uuid4()), tenant_id=user.tenant_id,
                                created_by=user.id, **body.model_dump())
    session.add(item)
    record_audit(session, user, "fabrication.order.submit", item.__tablename__, item.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Work order reference already exists or conflicts.") from exc
    session.refresh(item)
    return payload(item)


@router.post("/{order_id}/decision")
def decide_order(order_id: str, body: OrderDecision, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D17", "approve")
    item = find_site_order(order_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("The creator cannot decide their own work order.")
    if item.status != "submitted" or item.version != body.expected_version:
        raise HTTPException(409, detail="Work order is no longer pending at this version.")
    return transition(session, user, item, body.expected_version,
                      {"status": body.decision, "decided_by": user.id},
                      "fabrication.order.decision", {"decision": body.decision})


@router.post("/{order_id}/start")
def start_order(order_id: str, body: Versioned, user: User = Depends(get_current_user),
                session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    item = find_site_order(order_id, user, session)
    if item.status != "approved" or item.version != body.expected_version:
        raise HTTPException(409, detail="Only an approved work order at the current version may start.")
    return transition(session, user, item, body.expected_version, {"status": "in_progress"},
                      "fabrication.order.start", {})


@router.post("/{order_id}/progress")
def record_progress(order_id: str, body: Progress, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    item = find_site_order(order_id, user, session)
    if item.status != "in_progress" or item.version != body.expected_version:
        raise HTTPException(409, detail="Work order is not in progress at this version.")
    if session.scalar(select(FabricationJobCard.id).where(
        FabricationJobCard.tenant_id == user.tenant_id,
        FabricationJobCard.order_id == item.id,
    ).limit(1)) is not None:
        raise HTTPException(409, detail="Record progress through the allocated job cards.")
    completed = item.completed_quantity + body.quantity
    if completed > item.target_quantity:
        raise HTTPException(409, detail="Progress exceeds the planned quantity.")
    status = "completed" if completed == item.target_quantity else "in_progress"
    return transition(session, user, item, body.expected_version,
                      {"completed_quantity": completed, "status": status},
                      "fabrication.order.progress",
                      {"quantity": body.quantity, "completed_quantity": completed})


class CardCreate(Versioned):
    reference: Code
    operation: Name
    team_code: Code
    target_quantity: int = Field(strict=True, ge=1, le=1000000)


class CardVersion(Versioned):
    expected_card_version: int = Field(strict=True, ge=1, le=2147483646)


class CardProgress(CardVersion):
    quantity: int = Field(strict=True, ge=1, le=1000000)


def card_payload(card):
    return {
        "id": card.id, "order_id": card.order_id, "reference": card.reference,
        "operation": card.operation, "team_code": card.team_code,
        "target_quantity": card.target_quantity, "completed_quantity": card.completed_quantity,
        "status": card.status, "version": card.version,
    }


def claim_order(session, user, order, version, values):
    # All allocation and progress writes serialize on the same parent version.
    result = session.execute(update(FabricationWorkOrder).where(
        FabricationWorkOrder.id == order.id,
        FabricationWorkOrder.tenant_id == user.tenant_id,
        FabricationWorkOrder.status == order.status,
        FabricationWorkOrder.version == version,
    ).values(**values, version=version + 1, updated_at=utc_now()))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Work order changed; reload before retrying.")


def order_card(session, user, order, card_id):
    card = session.scalar(select(FabricationJobCard).where(
        FabricationJobCard.tenant_id == user.tenant_id,
        FabricationJobCard.order_id == order.id,
        FabricationJobCard.id == card_id,
    ))
    if card is None:
        from universal_os.core.errors import ResourceNotFound
        raise ResourceNotFound("Job card")
    return card


@router.get("/{order_id}/job-cards")
def list_cards(order_id: str, limit: int = Query(50, ge=1, le=100),
               offset: int = Query(0, ge=0, le=10000),
               user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    order = find_site_order(order_id, user, session)
    rows = session.scalars(select(FabricationJobCard).where(
        FabricationJobCard.tenant_id == user.tenant_id,
        FabricationJobCard.order_id == order.id,
    ).order_by(FabricationJobCard.created_at, FabricationJobCard.id)
        .offset(offset).limit(limit + 1)).all()
    return {"order": payload(order), "items": [card_payload(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
            "access": department_access(user, "D17")}


@router.post("/{order_id}/job-cards", status_code=201)
def create_card(order_id: str, body: CardCreate, user: User = Depends(get_current_user),
                session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    order = find_site_order(order_id, user, session)
    if order.status not in ("approved", "in_progress") or order.version != body.expected_version:
        raise HTTPException(409, detail="An approved or started order at the current version is required.")
    claim_order(session, user, order, body.expected_version, {})
    allocated = session.scalar(select(func.coalesce(func.sum(FabricationJobCard.target_quantity), 0)).where(
        FabricationJobCard.tenant_id == user.tenant_id, FabricationJobCard.order_id == order.id,
    ))
    if (not allocated and order.completed_quantity) or allocated + body.target_quantity > order.target_quantity:
        session.rollback()
        raise HTTPException(409, detail="Job card allocation conflicts with order progress or target.")
    card = FabricationJobCard(id=str(uuid4()), tenant_id=user.tenant_id, order_id=order.id,
                              created_by=user.id, **body.model_dump(exclude={"expected_version"}))
    session.add(card)
    record_audit(session, user, "fabrication.card.create", card.__tablename__, card.id,
                 {"order_id": order.id, "target_quantity": body.target_quantity})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Job card reference already exists or conflicts.") from exc
    session.refresh(card)
    session.refresh(order)
    return {"card": card_payload(card), "order": payload(order)}


def change_card(session, user, order, card, body, card_values, order_values, action, metadata):
    claim_order(session, user, order, body.expected_version, order_values)
    changed = session.execute(update(FabricationJobCard).where(
        FabricationJobCard.tenant_id == user.tenant_id,
        FabricationJobCard.order_id == order.id,
        FabricationJobCard.id == card.id,
        FabricationJobCard.status == card.status,
        FabricationJobCard.version == body.expected_card_version,
    ).values(**card_values, version=body.expected_card_version + 1, updated_at=utc_now()))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Job card changed; reload before retrying.")
    record_audit(session, user, action, card.__tablename__, card.id, {"order_id": order.id, **metadata})
    session.commit()
    session.refresh(card)
    session.refresh(order)
    return {"card": card_payload(card), "order": payload(order)}


@router.post("/{order_id}/job-cards/{card_id}/start")
def start_card(order_id: str, card_id: str, body: CardVersion, user: User = Depends(get_current_user),
               session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    order = find_site_order(order_id, user, session)
    card = order_card(session, user, order, card_id)
    if (order.status != "in_progress" or order.version != body.expected_version
            or card.status != "planned" or card.version != body.expected_card_version):
        raise HTTPException(409, detail="Order or job card is not ready at the supplied versions.")
    return change_card(session, user, order, card, body, {"status": "in_progress"}, {},
                       "fabrication.card.start", {})


@router.post("/{order_id}/job-cards/{card_id}/progress")
def card_progress(order_id: str, card_id: str, body: CardProgress, user: User = Depends(get_current_user),
                  session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    order = find_site_order(order_id, user, session)
    card = order_card(session, user, order, card_id)
    if (order.status != "in_progress" or order.version != body.expected_version
            or card.status != "in_progress" or card.version != body.expected_card_version):
        raise HTTPException(409, detail="Order or job card is not in progress at the supplied versions.")
    card_total = card.completed_quantity + body.quantity
    order_total = order.completed_quantity + body.quantity
    if card_total > card.target_quantity or order_total > order.target_quantity:
        raise HTTPException(409, detail="Progress exceeds allocated quantity.")
    return change_card(session, user, order, card, body,
                       {"completed_quantity": card_total,
                        "status": "completed" if card_total == card.target_quantity else "in_progress"},
                       {"completed_quantity": order_total,
                        "status": "completed" if order_total == order.target_quantity else "in_progress"},
                       "fabrication.card.progress", {"quantity": body.quantity,
                                                      "completed_quantity": card_total})

class MaterialTransfer(Versioned):
    reference: Code
    quantity: int = Field(strict=True, ge=1, le=1000000)
    expected_stock_version: int = Field(strict=True, ge=1, le=2147483646)


class MaterialIssue(MaterialTransfer):
    inventory_id: str = Field(min_length=1, max_length=36)


class MaterialReturn(MaterialTransfer):
    issue_id: str = Field(min_length=1, max_length=36)


def material_payload(row):
    return {
        "id": row.id, "order_id": row.order_id, "inventory_id": row.inventory_id,
        "issue_id": row.issue_id, "reference": row.reference, "kind": row.kind,
        "quantity": row.quantity, "stock_version": row.stock_version,
        "created_by": row.created_by, "created_at": row.created_at.isoformat(),
    }


@router.get("/{order_id}/materials")
def list_materials(order_id: str, limit: int = Query(50, ge=1, le=100),
                   offset: int = Query(0, ge=0, le=10000),
                   user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D17", "read")
    require_department(user, "D06", "read")
    order = find_site_order(order_id, user, session)
    rows = session.scalars(select(FabricationMaterialMovement).where(
        FabricationMaterialMovement.tenant_id == user.tenant_id,
        FabricationMaterialMovement.order_id == order.id,
    ).order_by(FabricationMaterialMovement.created_at.desc(), FabricationMaterialMovement.id)
        .offset(offset).limit(limit + 1)).all()
    return {"order": payload(order), "items": [material_payload(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
            "can_manage": department_access(user, "D17")["manage"]
                          and department_access(user, "D06")["manage"]}


def material_stock(session, user, order, body, inventory_id):
    # Parent lock precedes the shared inventory lock. All checks after the
    # claim are inside this transaction, including outstanding return totals.
    claim_order(session, user, order, body.expected_version, {})
    item = find_record(InventoryItem, inventory_id, user, session)
    if not claim_stock_version(session, user.tenant_id, item.id, body.expected_stock_version):
        session.rollback()
        raise HTTPException(409, detail="Stock changed; reload before transferring material.")
    session.refresh(item)
    allocated = allocated_quantity(session, user.tenant_id, item.id)
    reserved = reserved_quantity(session, user.tenant_id, item.id)
    available = item.quantity - allocated - reserved
    if available < 0:
        session.rollback()
        raise HTTPException(409, detail="Stock allocation inconsistency requires review.")
    return item, available


def save_material(session, user, order, item, body, issue=None):
    kind = "return" if issue is not None else "issue"
    movement = FabricationMaterialMovement(
        id=str(uuid4()), tenant_id=user.tenant_id, order_id=order.id,
        inventory_id=item.id, issue_id=issue.id if issue is not None else None,
        reference=body.reference, kind=kind, quantity=body.quantity,
        stock_version=item.version, created_by=user.id,
    )
    session.add(movement)
    record_audit(session, user, "fabrication.material." + kind, movement.__tablename__,
                 movement.id, {"order_id": order.id, "inventory_id": item.id,
                               "quantity": body.quantity, "issue_id": movement.issue_id})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Material transfer reference already exists or conflicts.") from exc
    session.refresh(movement)
    session.refresh(order)
    session.refresh(item)
    return {"movement": material_payload(movement), "order": payload(order),
            "stock": {"id": item.id, "quantity": item.quantity, "version": item.version}}


@router.post("/{order_id}/materials/issue", status_code=201)
def issue_material(order_id: str, body: MaterialIssue, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    require_department(user, "D06", "manage")
    order = find_site_order(order_id, user, session)
    if order.status != "in_progress" or order.version != body.expected_version:
        raise HTTPException(409, detail="Material issue requires a started order at the current version.")
    item, available = material_stock(session, user, order, body, body.inventory_id)
    if body.quantity > available:
        session.rollback()
        raise HTTPException(409, detail="Insufficient unallocated, unreserved stock.")
    item.quantity -= body.quantity
    return save_material(session, user, order, item, body)


@router.post("/{order_id}/materials/return", status_code=201)
def return_material(order_id: str, body: MaterialReturn, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    require_department(user, "D17", "manage")
    require_department(user, "D06", "manage")
    order = find_site_order(order_id, user, session)
    if order.status not in ("in_progress", "completed") or order.version != body.expected_version:
        raise HTTPException(409, detail="Order is not returnable at the current version.")
    issue = session.scalar(select(FabricationMaterialMovement).where(
        FabricationMaterialMovement.id == body.issue_id,
        FabricationMaterialMovement.tenant_id == user.tenant_id,
        FabricationMaterialMovement.order_id == order.id,
        FabricationMaterialMovement.kind == "issue",
    ))
    if issue is None:
        from universal_os.core.errors import ResourceNotFound
        raise ResourceNotFound("Material issue")
    item, _ = material_stock(session, user, order, body, issue.inventory_id)
    returned = session.scalar(select(func.coalesce(func.sum(FabricationMaterialMovement.quantity), 0)).where(
        FabricationMaterialMovement.tenant_id == user.tenant_id,
        FabricationMaterialMovement.order_id == order.id,
        FabricationMaterialMovement.issue_id == issue.id,
        FabricationMaterialMovement.kind == "return",
    ))
    if returned + body.quantity > issue.quantity or item.quantity + body.quantity > 1000000000:
        session.rollback()
        raise HTTPException(409, detail="Return exceeds outstanding issue or stock capacity.")
    item.quantity += body.quantity
    return save_material(session, user, order, item, body, issue)
