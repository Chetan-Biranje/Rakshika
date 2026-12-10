"""Explicitly assigned supervisor attendance and retry-safe synchronization."""
import hashlib
import json
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, find_record
from universal_os.api.dependencies import require_permission
from universal_os.api.department_routes import record_audit, require_department
from universal_os.api.people_routes import AttendanceCreate, active_employee
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.models import AttendanceAssignment, AttendanceRecord, AttendanceSyncReceipt, User

router = APIRouter(prefix="/attendance-sync", tags=["attendance synchronization"])


class AssignmentCreate(Input):
    supervisor_id: str = Field(min_length=1, max_length=36)
    employee_id: str = Field(min_length=1, max_length=36)
    site_code: Code


class AssignmentStatus(Input):
    active: bool = Field(strict=True)


class SyncEvent(AttendanceCreate):
    event_id: UUID


def digest_event(body: SyncEvent) -> str:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def assignment_payload(row):
    return {"id": row.id, "employee_id": row.employee_id, "supervisor_id": row.supervisor_id,
            "site_code": row.site_code, "active": row.active}


@router.post("/assignments", status_code=201)
def create_assignment(body: AssignmentCreate,
                      user: User = Depends(require_permission("attendance:assign")),
                      session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    active_employee(body.employee_id, user, session)
    supervisor = session.scalar(select(User).where(
        User.id == body.supervisor_id, User.tenant_id == user.tenant_id, User.is_active.is_(True),
    ))
    if supervisor is None:
        raise ResourceNotFound("Supervisor")
    row = AttendanceAssignment(id=str(uuid4()), tenant_id=user.tenant_id, **body.model_dump())
    session.add(row)
    record_audit(session, user, "attendance.assignment.create", "attendance_assignments", row.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Assignment already exists or conflicts.") from exc
    session.refresh(row)
    return assignment_payload(row)


@router.patch("/assignments/{assignment_id}")
def change_assignment(assignment_id: str, body: AssignmentStatus,
                      user: User = Depends(require_permission("attendance:assign")),
                      session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    row = find_record(AttendanceAssignment, assignment_id, user, session)
    row.active = body.active
    record_audit(session, user, "attendance.assignment.change", "attendance_assignments", row.id,
                 {"active": body.active})
    session.commit()
    session.refresh(row)
    return assignment_payload(row)


@router.get("/assignments")
def list_assignments(limit: int = Query(50, ge=1, le=100),
                     offset: int = Query(0, ge=0, le=10000),
                     user: User = Depends(require_permission("attendance:submit")),
                     session: Session = Depends(get_session)):
    rows = session.scalars(select(AttendanceAssignment).where(
        AttendanceAssignment.tenant_id == user.tenant_id,
        AttendanceAssignment.supervisor_id == user.id,
        AttendanceAssignment.active.is_(True),
    ).order_by(AttendanceAssignment.id).offset(offset).limit(limit + 1)).all()
    return {"items": [assignment_payload(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


def existing_receipt(session, user, event_id):
    return session.scalar(select(AttendanceSyncReceipt).where(
        AttendanceSyncReceipt.tenant_id == user.tenant_id,
        AttendanceSyncReceipt.actor_id == user.id,
        AttendanceSyncReceipt.event_id == event_id,
    ))


def receipt_payload(row, digest, replayed):
    if row.payload_digest != digest:
        raise HTTPException(409, detail="Event ID was already used with different data.")
    return {"event_id": row.event_id, "attendance_id": row.attendance_id, "replayed": replayed}


@router.post("/events")
def sync_event(body: SyncEvent,
               user: User = Depends(require_permission("attendance:submit")),
               session: Session = Depends(get_session)):
    event_id = str(body.event_id)
    digest = digest_event(body)
    assignment = session.scalar(select(AttendanceAssignment).where(
        AttendanceAssignment.tenant_id == user.tenant_id,
        AttendanceAssignment.supervisor_id == user.id,
        AttendanceAssignment.employee_id == body.employee_id,
        AttendanceAssignment.site_code == body.site_code,
        AttendanceAssignment.active.is_(True),
    ).with_for_update())
    if assignment is None:
        raise AccessDenied("No active assignment for this employee and site.")
    prior = existing_receipt(session, user, event_id)
    if prior is not None:
        return receipt_payload(prior, digest, True)
    active_employee(body.employee_id, user, session)
    row = AttendanceRecord(id=str(uuid4()), tenant_id=user.tenant_id, created_by=user.id,
                           **body.model_dump(exclude={"event_id"}))
    receipt = AttendanceSyncReceipt(id=str(uuid4()), tenant_id=user.tenant_id, actor_id=user.id,
                                    event_id=event_id, payload_digest=digest, attendance_id=row.id)
    try:
        session.add(row)
        session.flush()
        session.add(receipt)
        record_audit(session, user, "attendance.sync.submit", "hr_attendance_records", row.id,
                     {"event_id": event_id})
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        # A concurrent retry may have won. Never silently treat a different
        # employee/day submission as the same event.
        prior = existing_receipt(session, user, event_id)
        if prior is not None:
            return receipt_payload(prior, digest, True)
        raise HTTPException(409, detail="Attendance conflicts with an existing daily record.") from exc
    return receipt_payload(receipt, digest, False)
