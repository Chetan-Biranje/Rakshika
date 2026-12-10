"""Read-only operational counts scoped to the caller's tenant and departments."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user
from universal_os.catalog.department_work import department_access
from universal_os.catalog.departments import DEPARTMENTS
from universal_os.core.errors import AccessDenied
from universal_os.core.site_scope import has_all_sites, site_predicates
from universal_os.db import get_session
from universal_os.models import (
    AttendanceCorrection, AttendanceRecord, DepartmentWorkItem, EmployeeRecord,
    ExpenseRecord, FabricationDailyReport, FabricationJobCard,
    FabricationMaterialMovement, FabricationQualityInspection, FabricationWorkOrder,
    InventoryItem, JournalEntry, LeaveRequest, PurchaseRequest, SalesLead, SalesOrder,
    ShiftRoster, User, utc_now,
)

router = APIRouter(prefix="/operations", tags=["operations dashboard"])
WORK_STATES = ("open", "in_progress", "completed", "cancelled")


def count(session, model, tenant_id, *conditions):
    return int(session.scalar(select(func.count()).select_from(model).where(
        model.tenant_id == tenant_id, *conditions,
    )))


def grouped(session, model, column, tenant_id, states, *conditions):
    rows = session.execute(select(column, func.count()).where(
        model.tenant_id == tenant_id, *conditions,
    ).group_by(column)).all()
    counts = dict(rows)
    return {state: int(counts.get(state, 0)) for state in states}


@router.get("/dashboard")
def dashboard(site_code: Annotated[str | None, Query(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,63}$")] = None,
              user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    tenant = user.tenant_id
    visible = {d.department_id: d for d in DEPARTMENTS
               if department_access(user, d.department_id)["read"]}
    if not visible:
        raise AccessDenied("Department read permission is required.")
    queue_departments = tuple(key for key in visible if key != "D17" or has_all_sites(user))
    rows = session.execute(select(
        DepartmentWorkItem.department_id, DepartmentWorkItem.status, func.count(),
    ).where(DepartmentWorkItem.tenant_id == tenant,
            DepartmentWorkItem.department_id.in_(queue_departments))
        .group_by(DepartmentWorkItem.department_id, DepartmentWorkItem.status)).all()
    work_counts = {(department, status): int(total) for department, status, total in rows}
    departments = [
        {"department_id": key, "name": item.name,
         "work_items": {state: work_counts.get((key, state), 0) for state in WORK_STATES}}
        for key, item in visible.items() if key in queue_departments
    ]
    metrics = {}

    def pending(model):
        return count(session, model, tenant, model.status == "submitted")

    if "D02" in visible:
        metrics["human_resources"] = {
            "active_employees": count(session, EmployeeRecord, tenant, EmployeeRecord.status == "active"),
            "pending_leave_requests": pending(LeaveRequest),
            "pending_attendance": pending(AttendanceRecord),
            "pending_corrections": pending(AttendanceCorrection),
            "shift_roster_entries": count(session, ShiftRoster, tenant),
        }
    if "D03" in visible:
        metrics["finance"] = {"pending_expenses": pending(ExpenseRecord),
                              "draft_journals": count(session, JournalEntry, tenant, JournalEntry.status == "draft")}
    if "D04" in visible:
        metrics["sales"] = {
            "leads": grouped(session, SalesLead, SalesLead.stage, tenant, ("new", "qualified", "won", "lost")),
            "pending_sales_orders": pending(SalesOrder),
        }
    if "D05" in visible:
        metrics["procurement"] = {"pending_purchases": pending(PurchaseRequest),
                                  "awaiting_receipt": count(session, PurchaseRequest, tenant,
                                                            PurchaseRequest.status == "approved")}
    if "D06" in visible:
        metrics["inventory"] = {"stock_items": count(session, InventoryItem, tenant),
                                "zero_quantity_items": count(session, InventoryItem, tenant,
                                                             InventoryItem.quantity == 0)}
    if "D17" in visible:
        order_filters = site_predicates(user, FabricationWorkOrder.site_code)
        if site_code is not None:
            order_filters += (FabricationWorkOrder.site_code == site_code,)
        report_filters = site_predicates(user, FabricationDailyReport.site_code)
        if site_code is not None:
            report_filters += (FabricationDailyReport.site_code == site_code,)
        orders = select(FabricationWorkOrder.id).where(FabricationWorkOrder.tenant_id == tenant, *order_filters)
        metrics["fabrication"] = {
            "orders": grouped(session, FabricationWorkOrder, FabricationWorkOrder.status, tenant,
                              ("submitted", "approved", "rejected", "in_progress", "completed"), *order_filters),
            "job_cards": grouped(session, FabricationJobCard, FabricationJobCard.status, tenant,
                                 ("planned", "in_progress", "completed"), FabricationJobCard.order_id.in_(orders)),
            "pending_daily_reports": count(session, FabricationDailyReport, tenant,
                                           FabricationDailyReport.status == "submitted", *report_filters),
        }
        if "D06" in visible:
            metrics["materials"] = grouped(session, FabricationMaterialMovement,
                                           FabricationMaterialMovement.kind, tenant, ("issue", "return"),
                                           FabricationMaterialMovement.order_id.in_(orders))
        if "D11" in visible:
            # Only the newest attempt for each completed order determines quality state.
            latest = select(
                FabricationQualityInspection.order_id.label("order_id"),
                func.max(FabricationQualityInspection.attempt).label("attempt"),
            ).where(FabricationQualityInspection.tenant_id == tenant,
                    FabricationQualityInspection.order_id.in_(orders)).group_by(
                        FabricationQualityInspection.order_id).subquery()
            inspections = session.execute(select(
                FabricationQualityInspection.status,
                FabricationQualityInspection.defect_quantity == 0,
                func.count(),
            ).join(latest, (FabricationQualityInspection.order_id == latest.c.order_id)
                   & (FabricationQualityInspection.attempt == latest.c.attempt))
                .where(FabricationQualityInspection.tenant_id == tenant)
                .group_by(FabricationQualityInspection.status,
                          FabricationQualityInspection.defect_quantity == 0)).all()
            quality = {"awaiting_review": 0, "quality_accepted": 0, "reinspection_required": 0}
            for status, no_defects, total in inspections:
                key = ("awaiting_review" if status == "submitted" else
                       "quality_accepted" if status == "accepted" and no_defects else "reinspection_required")
                quality[key] += int(total)
            completed = metrics["fabrication"]["orders"]["completed"]
            quality["not_inspected"] = max(0, completed - sum(quality.values()))
            metrics["quality"] = quality

    return {"generated_at": utc_now().isoformat(), "fabrication_site_filter": site_code,
            "departments": departments, "metrics": metrics, "production_ready": False}
