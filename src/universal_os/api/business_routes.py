"""Tenant-scoped HR, sales, expense and inventory operations."""
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.core.warehouse_stock import allocated_floor, reserved_floor
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.models import EmployeeRecord, ExpenseRecord, InventoryItem, SalesLead, User

router = APIRouter(prefix="/business", tags=["business operations"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9][A-Z0-9_-]{0,47}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmployeeCreate(Input):
    employee_code: Code
    display_name: Name
    job_title: str = Field(min_length=2, max_length=120)


class EmployeeStatus(Input):
    status: Literal["active", "inactive"]


class LeadCreate(Input):
    company_name: Name
    opportunity: Name


class LeadTransition(Input):
    expected_stage: Literal["new", "qualified", "won", "lost"]
    stage: Literal["qualified", "won", "lost"]


class ExpenseCreate(Input):
    reference: Code
    amount_minor: int = Field(strict=True, ge=1, le=1000000000000)
    currency: Literal["INR"] = "INR"
    description: str = Field(min_length=2, max_length=240)


class ExpenseDecision(Input):
    decision: Literal["approved", "rejected"]


class InventoryCreate(Input):
    sku: Code
    name: Name


class StockAdjustment(Input):
    delta: int = Field(strict=True, ge=-1000000000, le=1000000000)
    expected_version: int = Field(strict=True, ge=1, le=2147483646)
    reason: str = Field(min_length=2, max_length=240)


def payload(item, fields):
    return {"id": item.id, "created_at": item.created_at.isoformat(),
            **{field: getattr(item, field) for field in fields}}


def list_records(model, fields, department, user, session, limit, offset):
    require_department(user, department, "read")
    rows = session.scalars(select(model).where(model.tenant_id == user.tenant_id)
                          .order_by(model.created_at.desc(), model.id)
                          .offset(offset).limit(limit + 1)).all()
    return {"items": [payload(item, fields) for item in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


def create_record(model, fields, department, user, session, values):
    require_department(user, department, "manage")
    item = model(id=str(uuid4()), tenant_id=user.tenant_id, created_by=user.id, **values)
    session.add(item)
    record_audit(session, user, "business.record.create", model.__tablename__, item.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Record conflicts with an existing entry.") from exc
    session.refresh(item)
    return payload(item, fields)


def find_record(model, record_id, user, session):
    item = session.scalar(select(model).where(model.id == record_id, model.tenant_id == user.tenant_id))
    if item is None:
        raise ResourceNotFound("Business record")
    return item


def change_record(model, item, user, session, fields, conditions, values, metadata):
    result = session.execute(update(model).where(
        model.id == item.id, model.tenant_id == user.tenant_id, *conditions,
    ).values(**values))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Record changed or transition is no longer valid.")
    record_audit(session, user, "business.record.update", model.__tablename__, item.id, metadata)
    session.commit()
    session.refresh(item)
    return payload(item, fields)


EMPLOYEE = ("employee_code", "display_name", "job_title", "status")
LEAD = ("company_name", "opportunity", "stage")
EXPENSE = ("reference", "amount_minor", "currency", "description", "status", "decided_by")
STOCK = ("sku", "name", "quantity", "version")


@router.get("/employees")
def employees(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
              user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(EmployeeRecord, EMPLOYEE, "D02", user, session, limit, offset)


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeCreate, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    return create_record(EmployeeRecord, EMPLOYEE, "D02", user, session, body.model_dump())


@router.patch("/employees/{record_id}/status")
def employee_status(record_id: str, body: EmployeeStatus, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    item = find_record(EmployeeRecord, record_id, user, session)
    return change_record(EmployeeRecord, item, user, session, EMPLOYEE,
                         [EmployeeRecord.status == item.status], {"status": body.status},
                         {"from": item.status, "to": body.status})


@router.get("/leads")
def leads(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
          user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(SalesLead, LEAD, "D04", user, session, limit, offset)


@router.post("/leads", status_code=201)
def create_lead(body: LeadCreate, user: User = Depends(get_current_user),
                session: Session = Depends(get_session)):
    return create_record(SalesLead, LEAD, "D04", user, session, body.model_dump())


@router.patch("/leads/{record_id}/stage")
def move_lead(record_id: str, body: LeadTransition, user: User = Depends(get_current_user),
              session: Session = Depends(get_session)):
    require_department(user, "D04", "manage")
    item = find_record(SalesLead, record_id, user, session)
    allowed = {"new": {"qualified", "lost"}, "qualified": {"won", "lost"}}
    if body.stage not in allowed.get(body.expected_stage, set()):
        raise HTTPException(409, detail="Invalid sales stage transition.")
    return change_record(SalesLead, item, user, session, LEAD,
                         [SalesLead.stage == body.expected_stage], {"stage": body.stage},
                         {"from": body.expected_stage, "to": body.stage})


@router.get("/expenses")
def expenses(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
             user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(ExpenseRecord, EXPENSE, "D03", user, session, limit, offset)


@router.post("/expenses", status_code=201)
def submit_expense(body: ExpenseCreate, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    return create_record(ExpenseRecord, EXPENSE, "D03", user, session, body.model_dump())


@router.post("/expenses/{record_id}/decision")
def decide_expense(record_id: str, body: ExpenseDecision, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D03", "approve")
    item = find_record(ExpenseRecord, record_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("The submitter cannot decide their own expense.")
    return change_record(ExpenseRecord, item, user, session, EXPENSE,
                         [ExpenseRecord.status == "submitted", ExpenseRecord.created_by != user.id],
                         {"status": body.decision, "decided_by": user.id},
                         {"decision": body.decision})


@router.get("/inventory")
def inventory(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
              user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(InventoryItem, STOCK, "D06", user, session, limit, offset)


@router.post("/inventory", status_code=201)
def create_inventory(body: InventoryCreate, user: User = Depends(get_current_user),
                     session: Session = Depends(get_session)):
    return create_record(InventoryItem, STOCK, "D06", user, session, body.model_dump())


@router.post("/inventory/{record_id}/adjustments")
def adjust_stock(record_id: str, body: StockAdjustment, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D06", "manage")
    item = find_record(InventoryItem, record_id, user, session)
    if body.delta == 0:
        raise HTTPException(422, detail="Stock adjustment cannot be zero.")
    quantity = InventoryItem.quantity + body.delta
    return change_record(InventoryItem, item, user, session, STOCK,
                         [InventoryItem.version == body.expected_version,
                          quantity >= allocated_floor() + reserved_floor(), quantity <= 1000000000],
                         {"quantity": quantity, "version": body.expected_version + 1},
                         {"delta": body.delta, "reason": body.reason})
