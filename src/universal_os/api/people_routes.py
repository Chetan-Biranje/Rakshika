"""People operations, payroll drafts and purchase requests.

All records use the authenticated tenant. Payroll values are manually supplied
draft amounts, never statutory calculations or payment instructions.
"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import update
from sqlalchemy.orm import Session

from universal_os.api.business_routes import (
    Code, Input, Name, change_record, create_record, find_record, list_records,
    payload,
)
from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.api.department_routes import record_audit, require_department
from universal_os.catalog.department_work import department_access
from universal_os.core.errors import AccessDenied
from universal_os.db import get_session
from universal_os.models import (
    AttendanceRecord, EmployeeRecord, InventoryItem, LeaveRequest, PayrollDraft,
    PurchaseRequest, User,
)

router = APIRouter(prefix="/business", tags=["people and procurement"])


class LeaveCreate(Input):
    employee_id: str = Field(min_length=1, max_length=36)
    start_date: date
    end_date: date
    category: Literal["annual", "sick", "unpaid", "other"]

    @model_validator(mode="after")
    def validate_period(self):
        if self.end_date < self.start_date or (self.end_date - self.start_date).days > 365:
            raise ValueError("Leave period must be ordered and at most 366 days.")
        return self


class AttendanceCreate(Input):
    employee_id: str = Field(min_length=1, max_length=36)
    work_date: date
    site_code: Code
    minutes_worked: int = Field(strict=True, ge=0, le=1440)


class PayrollCreate(Input):
    employee_id: str = Field(min_length=1, max_length=36)
    period_start: date
    gross_minor: int = Field(strict=True, ge=0, le=1000000000000)
    deductions_minor: int = Field(strict=True, ge=0, le=1000000000000)

    @model_validator(mode="after")
    def validate_amounts(self):
        if self.period_start.day != 1:
            raise ValueError("Use the first day of the monthly payroll period.")
        if self.deductions_minor > self.gross_minor:
            raise ValueError("Deductions cannot exceed gross pay.")
        return self


class PurchaseCreate(Input):
    reference: Code
    inventory_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(strict=True, ge=1, le=1000000)
    unit_cost_minor: int = Field(strict=True, ge=0, le=1000000000000)
    supplier_name: Name


class Decision(Input):
    decision: Literal["approved", "rejected"]


class Receipt(Input):
    expected_stock_version: int = Field(strict=True, ge=1, le=2147483646)


LEAVE = ("employee_id", "start_date", "end_date", "category", "status", "decided_by")
ATTENDANCE = ("employee_id", "work_date", "site_code", "minutes_worked", "status", "decided_by", "version")
PAYROLL = ("employee_id", "period_start", "gross_minor", "deductions_minor", "status", "decided_by")
PURCHASE = ("reference", "inventory_id", "quantity", "unit_cost_minor", "supplier_name",
            "status", "decided_by", "received_by")


def active_employee(employee_id, user, session):
    item = find_record(EmployeeRecord, employee_id, user, session)
    if item.status != "active":
        raise HTTPException(409, detail="Employee is inactive.")
    return item


def submit_for_employee(model, fields, department, body, user, session):
    require_department(user, department, "manage")
    active_employee(body.employee_id, user, session)
    return create_record(model, fields, department, user, session, body.model_dump())


def decide(model, fields, department, record_id, body, user, session):
    require_department(user, department, "approve")
    item = find_record(model, record_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("A submitter cannot decide their own record.")
    return change_record(model, item, user, session, fields,
                         [model.status == "submitted", model.created_by != user.id],
                         {"status": body.decision, "decided_by": user.id},
                         {"decision": body.decision})


@router.get("/leave-requests")
def list_leave(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
               user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(LeaveRequest, LEAVE, "D02", user, session, limit, offset)


@router.post("/leave-requests", status_code=201)
def submit_leave(body: LeaveCreate, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    return submit_for_employee(LeaveRequest, LEAVE, "D02", body, user, session)


@router.post("/leave-requests/{record_id}/decision")
def decide_leave(record_id: str, body: Decision, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    return decide(LeaveRequest, LEAVE, "D02", record_id, body, user, session)


@router.get("/attendance")
def list_attendance(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                    user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(AttendanceRecord, ATTENDANCE, "D02", user, session, limit, offset)


@router.post("/attendance", status_code=201)
def submit_attendance(body: AttendanceCreate, user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    return submit_for_employee(AttendanceRecord, ATTENDANCE, "D02", body, user, session)


@router.post("/attendance/{record_id}/decision")
def decide_attendance(record_id: str, body: Decision, user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    return decide(AttendanceRecord, ATTENDANCE, "D02", record_id, body, user, session)


@router.get("/payroll-drafts")
def list_payroll(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                 user: User = Depends(require_permission("payroll:read")),
                 session: Session = Depends(get_session)):
    data = list_records(PayrollDraft, PAYROLL, "D03", user, session, limit, offset)
    access = department_access(user, "D03")
    permissions = {permission.key for role in user.roles if role.tenant_id == user.tenant_id
                   for permission in role.permissions}
    admin = user.is_superuser or "*" in permissions
    data["access"] = {
        "read": True,
        "manage": access["manage"] and (admin or "payroll:manage" in permissions),
        "approve": access["approve"] and (admin or "payroll:approve" in permissions),
    }
    for item in data["items"]:
        item["net_minor"] = item["gross_minor"] - item["deductions_minor"]
        item["currency"] = "INR"
    return data


@router.post("/payroll-drafts", status_code=201)
def submit_payroll(body: PayrollCreate, user: User = Depends(require_permission("payroll:manage")),
                   session: Session = Depends(get_session)):
    return submit_for_employee(PayrollDraft, PAYROLL, "D03", body, user, session)


@router.post("/payroll-drafts/{record_id}/decision")
def decide_payroll(record_id: str, body: Decision,
                   user: User = Depends(require_permission("payroll:approve")),
                   session: Session = Depends(get_session)):
    return decide(PayrollDraft, PAYROLL, "D03", record_id, body, user, session)


@router.get("/purchase-requests")
def list_purchases(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                   user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    data = list_records(PurchaseRequest, PURCHASE, "D05", user, session, limit, offset)
    data["access"] = {**department_access(user, "D05"),
                      "receive": department_access(user, "D06")["manage"]}
    return data


@router.post("/purchase-requests", status_code=201)
def submit_purchase(body: PurchaseCreate, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    require_department(user, "D05", "manage")
    find_record(InventoryItem, body.inventory_id, user, session)
    return create_record(PurchaseRequest, PURCHASE, "D05", user, session, body.model_dump())


@router.post("/purchase-requests/{record_id}/decision")
def decide_purchase(record_id: str, body: Decision, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    return decide(PurchaseRequest, PURCHASE, "D05", record_id, body, user, session)


@router.post("/purchase-requests/{record_id}/receive")
def receive_purchase(record_id: str, body: Receipt, user: User = Depends(get_current_user),
                     session: Session = Depends(get_session)):
    require_department(user, "D05", "read")
    require_department(user, "D06", "manage")
    item = find_record(PurchaseRequest, record_id, user, session)
    stock = find_record(InventoryItem, item.inventory_id, user, session)
    # Claim the approved purchase before updating stock. Both writes and audit
    # events commit together; any conflict rolls back the entire receipt.
    claimed = session.execute(update(PurchaseRequest).where(
        PurchaseRequest.id == item.id, PurchaseRequest.tenant_id == user.tenant_id,
        PurchaseRequest.status == "approved",
    ).values(status="received", received_by=user.id))
    if claimed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Purchase is not approved or was already received.")
    changed = session.execute(update(InventoryItem).where(
        InventoryItem.id == stock.id, InventoryItem.tenant_id == user.tenant_id,
        InventoryItem.version == body.expected_stock_version,
        InventoryItem.quantity + item.quantity <= 1000000000,
    ).values(quantity=InventoryItem.quantity + item.quantity,
             version=body.expected_stock_version + 1))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Stock changed or capacity exceeded; reload before receiving.")
    record_audit(session, user, "purchase.receive", "purchase_requests", item.id,
                 {"inventory_id": stock.id, "quantity": item.quantity})
    record_audit(session, user, "inventory.receipt", "inventory_items", stock.id,
                 {"purchase_id": item.id, "delta": item.quantity})
    session.commit()
    session.refresh(item)
    session.refresh(stock)
    return {"purchase": payload(item, PURCHASE), "stock_quantity": stock.quantity,
            "stock_version": stock.version}
