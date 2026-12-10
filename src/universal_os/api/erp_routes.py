"""Sales order approval and transactional stock dispatch."""
from datetime import date
from uuid import uuid4
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, change_record, create_record, find_record, list_records, payload
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.catalog.department_work import department_access
from universal_os.core.warehouse_stock import allocated_floor, allocated_quantity, claim_stock_version, reserved_floor, reserved_quantity
from universal_os.core.errors import AccessDenied
from universal_os.db import get_session
from universal_os.models import Customer, InventoryItem, SalesOrder, StockReservation, User, utc_now

router = APIRouter(prefix="/erp", tags=["ERP sales"])
ORDER = ("reference", "customer_id", "order_date", "lines", "total_minor", "status",
         "decided_by", "dispatched_by")


class OrderLine(Input):
    inventory_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(strict=True, ge=1, le=1000000)
    unit_price_minor: int = Field(strict=True, ge=1, le=1000000000000)


class OrderCreate(Input):
    reference: Code
    customer_id: str = Field(min_length=1, max_length=36)
    order_date: date
    lines: list[OrderLine] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_lines(self):
        ids = {line.inventory_id for line in self.lines}
        if len(ids) != len(self.lines):
            raise ValueError("Combine quantities for the same inventory item.")
        if sum(line.quantity * line.unit_price_minor for line in self.lines) > 1000000000000000:
            raise ValueError("Order exceeds the supported amount.")
        return self


class OrderDecision(Input):
    decision: Literal["approved", "rejected"]


class Dispatch(Input):
    expected_versions: dict[str, int] = Field(min_length=1, max_length=100)

    @model_validator(mode="before")
    @classmethod
    def validate_versions(cls, data):
        versions = data.get("expected_versions") if isinstance(data, dict) else None
        if not isinstance(versions, dict) or any(
            type(value) is not int or not 1 <= value <= 2147483646
            for value in versions.values()
        ):
            raise ValueError("Provide integer stock versions for all order items.")
        return data


@router.get("/sales-orders")
def list_orders(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    data = list_records(SalesOrder, ORDER, "D04", user, session, limit, offset)
    data["access"] = {**department_access(user, "D04"),
                      "dispatch": department_access(user, "D06")["manage"]}
    return data


@router.post("/sales-orders", status_code=201)
def create_order(body: OrderCreate, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D04", "manage")
    find_record(Customer, body.customer_id, user, session)
    ids = {line.inventory_id for line in body.lines}
    found = set(session.scalars(select(InventoryItem.id).where(
        InventoryItem.tenant_id == user.tenant_id, InventoryItem.id.in_(ids),
    )).all())
    if found != ids:
        raise HTTPException(422, detail="Order includes unavailable inventory.")
    values = body.model_dump()
    values["total_minor"] = sum(line.quantity * line.unit_price_minor for line in body.lines)
    return create_record(SalesOrder, ORDER, "D04", user, session, values)


@router.post("/sales-orders/{record_id}/decision")
def decide_order(record_id: str, body: OrderDecision, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D04", "approve")
    item = find_record(SalesOrder, record_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("An order creator cannot decide their own order.")
    return change_record(SalesOrder, item, user, session, ORDER,
                         [SalesOrder.status == "submitted", SalesOrder.created_by != user.id],
                         {"status": body.decision, "decided_by": user.id},
                         {"decision": body.decision})



def order_reservations(session, user, order_id):
    return session.scalars(select(StockReservation).where(
        StockReservation.tenant_id == user.tenant_id,
        StockReservation.order_id == order_id,
    ).order_by(StockReservation.inventory_id)).all()


def lock_approved_order(session, user, order_id):
    result = session.execute(update(SalesOrder).where(
        SalesOrder.tenant_id == user.tenant_id, SalesOrder.id == order_id,
        SalesOrder.status == "approved",
    ).values(status="approved"))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Order must be approved.")


def reservation_lines(order, body):
    lines = sorted(OrderCreate(reference=order.reference, customer_id=order.customer_id,
                               order_date=order.order_date, lines=order.lines).lines,
                   key=lambda line: line.inventory_id)
    if set(body.expected_versions) != {line.inventory_id for line in lines}:
        raise HTTPException(422, detail="Provide versions for exactly the order items.")
    return lines


@router.post("/sales-orders/{record_id}/reserve", status_code=201)
def reserve_order(record_id: str, body: Dispatch, user: User = Depends(get_current_user),
                  session: Session = Depends(get_session)):
    require_department(user, "D04", "read")
    require_department(user, "D06", "manage")
    order = find_record(SalesOrder, record_id, user, session)
    lines = reservation_lines(order, body)
    lock_approved_order(session, user, order.id)
    if order_reservations(session, user, order.id):
        session.rollback()
        raise HTTPException(409, detail="This order already has a reservation history.")
    for line in lines:
        if not claim_stock_version(session, user.tenant_id, line.inventory_id,
                                   body.expected_versions[line.inventory_id]):
            session.rollback()
            raise HTTPException(409, detail="Stock version changed.")
        stock = find_record(InventoryItem, line.inventory_id, user, session)
        session.refresh(stock)
        available = stock.quantity - allocated_quantity(session, user.tenant_id, stock.id)
        available -= reserved_quantity(session, user.tenant_id, stock.id)
        if available < line.quantity:
            session.rollback()
            raise HTTPException(409, detail="Insufficient available stock.")
        session.add(StockReservation(id=str(uuid4()), tenant_id=user.tenant_id, order_id=order.id,
                                     inventory_id=stock.id, quantity=line.quantity, created_by=user.id))
    record_audit(session, user, "sales.reserve", "sales_orders", order.id, {})
    session.commit()
    return {"order_id": order.id, "status": "held"}


@router.post("/sales-orders/{record_id}/release-reservation")
def release_reservation(record_id: str, body: Dispatch, user: User = Depends(get_current_user),
                        session: Session = Depends(get_session)):
    require_department(user, "D04", "read")
    require_department(user, "D06", "manage")
    order = find_record(SalesOrder, record_id, user, session)
    lines = reservation_lines(order, body)
    lock_approved_order(session, user, order.id)
    reservations = order_reservations(session, user, order.id)
    if {row.inventory_id: row.quantity for row in reservations if row.status == "held"} != {
        line.inventory_id: line.quantity for line in lines
    }:
        session.rollback()
        raise HTTPException(409, detail="No complete held reservation.")
    for row in reservations:
        if not claim_stock_version(session, user.tenant_id, row.inventory_id,
                                   body.expected_versions[row.inventory_id]):
            session.rollback()
            raise HTTPException(409, detail="Stock version changed.")
        row.status = "released"
    record_audit(session, user, "sales.reservation.release", "sales_orders", order.id, {})
    session.commit()
    return {"order_id": order.id, "status": "released"}


@router.get("/sales-orders/{record_id}/reservations")
def list_reservations(record_id: str, user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    require_department(user, "D04", "read")
    order = find_record(SalesOrder, record_id, user, session)
    return {"items": [{"inventory_id": row.inventory_id, "quantity": row.quantity, "status": row.status}
                      for row in order_reservations(session, user, order.id)]}


@router.post("/sales-orders/{record_id}/dispatch")
def dispatch_order(record_id: str, body: Dispatch, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D04", "read")
    require_department(user, "D06", "manage")
    order = find_record(SalesOrder, record_id, user, session)
    validated = OrderCreate(reference=order.reference, customer_id=order.customer_id,
                            order_date=order.order_date, lines=order.lines)
    lines = sorted(validated.lines, key=lambda line: line.inventory_id)
    if set(body.expected_versions) != {line.inventory_id for line in lines}:
        raise HTTPException(422, detail="Stock versions must match exactly the order items.")
    claimed = session.execute(update(SalesOrder).where(
        SalesOrder.id == order.id, SalesOrder.tenant_id == user.tenant_id,
        SalesOrder.status == "approved",
    ).values(status="dispatched", dispatched_by=user.id, dispatched_at=utc_now()))
    if claimed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Order is not approved or already dispatched.")
    reservations = order_reservations(session, user, order.id)
    held = {row.inventory_id: row.quantity for row in reservations if row.status == "held"}
    if held and held != {line.inventory_id: line.quantity for line in lines}:
        session.rollback()
        raise HTTPException(409, detail="Reservation does not match the complete order.")
    # Stable lock order reduces deadlock risk for overlapping orders. All lines
    # and audit records commit together, or the entire dispatch rolls back.
    for line in lines:
        version = body.expected_versions[line.inventory_id]
        changed = session.execute(update(InventoryItem).where(
            InventoryItem.id == line.inventory_id, InventoryItem.tenant_id == user.tenant_id,
            InventoryItem.version == version,
            InventoryItem.quantity - line.quantity >= allocated_floor() + reserved_floor() - held.get(line.inventory_id, 0),
        ).values(quantity=InventoryItem.quantity - line.quantity, version=version + 1))
        if changed.rowcount != 1:
            session.rollback()
            raise HTTPException(409, detail="Insufficient unallocated stock or stale inventory version.")
        record_audit(session, user, "inventory.dispatch", "inventory_items", line.inventory_id,
                     {"order_id": order.id, "delta": -line.quantity})
    for row in reservations:
        if row.status == "held":
            row.status = "consumed"
    record_audit(session, user, "sales.dispatch", "sales_orders", order.id, {})
    session.commit()
    session.refresh(order)
    return payload(order, ORDER)
