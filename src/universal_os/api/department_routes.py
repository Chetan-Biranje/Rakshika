"""Department work queues and aggregate fabrication reporting."""
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user
from universal_os.automation.integration_events import enqueue_notification
from universal_os.catalog.department_work import WORK_KINDS, department_access
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.core.site_scope import require_all_sites, require_site, site_predicates
from universal_os.db import get_session
from universal_os.models import DepartmentWorkItem, FabricationDailyReport, User, utc_now

router = APIRouter(tags=["department operations"])

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
WorkStatus = Literal["open", "in_progress", "in_review", "completed", "cancelled"]
TRANSITIONS = {
    "open": {"in_progress", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "in_review": set(),
    "completed": set(),
    "cancelled": set(),
}


class WorkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=48)
    title: Title
    description: str = Field(default="", max_length=4000)
    review_required: bool = False


class WorkTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: WorkStatus
    expected_version: int = Field(ge=1)


class WorkReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "changes_requested"]
    expected_version: int = Field(ge=1)


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site_code: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    work_date: date
    shift: Literal["day", "night"]
    manpower: int = Field(ge=0, le=10000, strict=True)
    work_summary: str = Field(default="", max_length=4000)


class ReportDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approved", "rejected"]
    note: str = Field(default="", max_length=2000)


def require_department(user: User, department_id: str, action: str) -> None:
    if department_id not in WORK_KINDS:
        raise ResourceNotFound("Department")
    if not department_access(user, department_id)[action]:
        raise AccessDenied()


def record_audit(session: Session, user: User, action: str, resource_type: str,
                 resource_id: str, metadata: dict) -> None:
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata=metadata,
    )
    enqueue_notification(session, user, action)


def work_payload(item: DepartmentWorkItem, user: User) -> dict:
    return {
        "id": item.id, "department_id": item.department_id, "kind": item.kind,
        "title": item.title, "description": item.description, "status": item.status,
        "review_required": item.review_required, "can_review": (
            item.status == "in_review" and item.created_by != user.id
            and department_access(user, item.department_id)["approve"]
        ),
        "version": item.version, "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def report_payload(item: FabricationDailyReport) -> dict:
    return {
        "id": item.id, "site_code": item.site_code, "work_date": item.work_date.isoformat(),
        "shift": item.shift, "manpower": item.manpower, "work_summary": item.work_summary,
        "status": item.status, "submitted_by": item.submitted_by, "decided_by": item.decided_by,
        "decision_note": item.decision_note, "submitted_at": item.submitted_at.isoformat(),
        "decided_at": item.decided_at.isoformat() if item.decided_at else None,
    }


@router.get("/departments/{department_id}/work-items")
def list_work_items(
    department_id: str,
    status_filter: WorkStatus | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, department_id, "read")
    if department_id == "D17":
        require_all_sites(user)
    query = select(DepartmentWorkItem).where(
        DepartmentWorkItem.tenant_id == user.tenant_id,
        DepartmentWorkItem.department_id == department_id,
    )
    if status_filter:
        query = query.where(DepartmentWorkItem.status == status_filter)
    rows = session.scalars(query.order_by(
        DepartmentWorkItem.created_at.desc(), DepartmentWorkItem.id,
    ).offset(offset).limit(limit + 1)).all()
    return {
        "items": [work_payload(item, user) for item in rows[:limit]],
        "kinds": list(WORK_KINDS[department_id]),
        "access": department_access(user, department_id),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/departments/{department_id}/work-items", status_code=status.HTTP_201_CREATED)
def create_work_item(
    department_id: str,
    payload: WorkCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, department_id, "manage")
    if department_id == "D17":
        require_all_sites(user)
    if payload.kind not in WORK_KINDS[department_id]:
        raise HTTPException(422, detail="Work category is not valid for this department.")
    item = DepartmentWorkItem(
        id=str(uuid4()), tenant_id=user.tenant_id, department_id=department_id,
        kind=payload.kind, title=payload.title, description=payload.description,
        created_by=user.id, review_required=payload.review_required,
    )
    session.add(item)
    record_audit(session, user, "department.work.create", "department_work_item",
                 item.id, {"department_id": department_id})
    session.commit()
    session.refresh(item)
    return work_payload(item, user)


@router.patch("/departments/{department_id}/work-items/{item_id}/status")
def transition_work_item(
    department_id: str,
    item_id: str,
    payload: WorkTransition,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, department_id, "manage")
    if department_id == "D17":
        require_all_sites(user)
    item = load_work_item(department_id, item_id, user, session)
    allowed = TRANSITIONS[item.status]
    if item.status == "in_progress" and item.review_required:
        allowed = {"in_review", "cancelled"}
    if payload.status not in allowed:
        raise HTTPException(409, detail="Invalid status transition.")
    return change_work_status(item, payload.status, payload.expected_version, user, session)


@router.post("/departments/{department_id}/work-items/{item_id}/review")
def review_work_item(
    department_id: str,
    item_id: str,
    payload: WorkReview,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, department_id, "approve")
    if department_id == "D17":
        require_all_sites(user)
    item = load_work_item(department_id, item_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("Creators cannot review their own work items.")
    if item.status != "in_review":
        raise HTTPException(409, detail="Work item is not awaiting review.")
    target = "completed" if payload.decision == "approved" else "in_progress"
    return change_work_status(item, target, payload.expected_version, user, session, payload.decision)


def load_work_item(department_id: str, item_id: str, user: User, session: Session) -> DepartmentWorkItem:
    item = session.scalar(select(DepartmentWorkItem).where(
        DepartmentWorkItem.id == item_id,
        DepartmentWorkItem.tenant_id == user.tenant_id,
        DepartmentWorkItem.department_id == department_id,
    ))
    if item is None:
        raise ResourceNotFound("Work item")
    return item


def change_work_status(
    item: DepartmentWorkItem, target: WorkStatus, expected_version: int,
    user: User, session: Session, decision: str | None = None,
) -> dict:
    before = item.status
    result = session.execute(update(DepartmentWorkItem).where(
        DepartmentWorkItem.id == item.id,
        DepartmentWorkItem.tenant_id == user.tenant_id,
        DepartmentWorkItem.department_id == item.department_id,
        DepartmentWorkItem.version == expected_version,
        DepartmentWorkItem.status == before,
    ).values(status=target, version=expected_version + 1, updated_at=utc_now()))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Work item changed; reload before retrying.")
    metadata = {"department_id": item.department_id, "from": before, "to": target}
    action = "department.work.transition"
    if decision is not None:
        action = "department.work.review"
        metadata["decision"] = decision
    record_audit(session, user, action, "department_work_item", item.id, metadata)
    session.commit()
    session.refresh(item)
    return work_payload(item, user)


@router.get("/fabrication/daily-reports")
def list_fabrication_reports(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, "D17", "read")
    rows = session.scalars(select(FabricationDailyReport).where(
        FabricationDailyReport.tenant_id == user.tenant_id,
        *site_predicates(user, FabricationDailyReport.site_code),
    ).order_by(FabricationDailyReport.work_date.desc(), FabricationDailyReport.id)
        .offset(offset).limit(limit + 1)).all()
    return {
        "items": [report_payload(item) for item in rows[:limit]],
        "access": department_access(user, "D17"),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/fabrication/daily-reports", status_code=status.HTTP_201_CREATED)
def submit_fabrication_report(
    payload: ReportCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, "D17", "manage")
    require_site(session, user, payload.site_code.upper())
    item = FabricationDailyReport(
        id=str(uuid4()), tenant_id=user.tenant_id, submitted_by=user.id,
        **payload.model_dump(exclude={"site_code"}), site_code=payload.site_code.upper(),
    )
    session.add(item)
    record_audit(session, user, "fabrication.report.submit", "fabrication_daily_report", item.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Report could not be saved; check for an existing site/date/shift.") from exc
    session.refresh(item)
    return report_payload(item)


@router.post("/fabrication/daily-reports/{report_id}/decision")
def decide_fabrication_report(
    report_id: str,
    payload: ReportDecision,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    require_department(user, "D17", "approve")
    scope = (
        FabricationDailyReport.id == report_id,
        FabricationDailyReport.tenant_id == user.tenant_id,
        *site_predicates(user, FabricationDailyReport.site_code),
    )
    item = session.scalar(select(FabricationDailyReport).where(*scope))
    if item is None:
        raise ResourceNotFound("Fabrication report")
    if item.submitted_by == user.id:
        raise AccessDenied("The submitter cannot approve or reject their own report.")
    result = session.execute(update(FabricationDailyReport).where(
        *scope, FabricationDailyReport.status == "submitted",
        FabricationDailyReport.submitted_by != user.id,
    ).values(status=payload.decision, decision_note=payload.note,
             decided_by=user.id, decided_at=utc_now()))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Report was already decided.")
    record_audit(session, user, "fabrication.report.decision", "fabrication_daily_report",
                 item.id, {"decision": payload.decision})
    session.commit()
    session.refresh(item)
    return report_payload(item)
