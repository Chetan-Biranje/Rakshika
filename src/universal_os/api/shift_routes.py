"""Advisory shift planning and independently reviewed attendance adjustments."""
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, create_record, find_record, list_records, payload
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.api.people_routes import active_employee, ATTENDANCE
from universal_os.catalog.department_work import department_access
from universal_os.core.errors import AccessDenied
from universal_os.db import get_session
from universal_os.models import AttendanceCorrection, AttendanceRecord, ShiftRoster, User, utc_now

router = APIRouter(prefix="/business", tags=["shift roster and corrections"])
ROSTER = ("employee_id", "work_date", "site_code", "shift", "planned_minutes", "version")
CORRECTION = ("attendance_id", "reference", "old_minutes", "new_minutes", "attendance_version",
              "reason", "status", "created_by", "decided_by", "decision_note")


class ShiftDetails(Input):
    site_code: Code
    shift: Literal["day", "night"]
    planned_minutes: int = Field(strict=True, ge=1, le=1440)


class RosterCreate(ShiftDetails):
    employee_id: str = Field(min_length=1, max_length=36)
    work_date: date


class RosterUpdate(ShiftDetails):
    expected_version: int = Field(strict=True, ge=1, le=2147483646)


class CorrectionCreate(Input):
    attendance_id: str = Field(min_length=1, max_length=36)
    reference: Code
    new_minutes: int = Field(strict=True, ge=0, le=1440)
    expected_version: int = Field(strict=True, ge=1, le=2147483645)
    reason: str = Field(min_length=2, max_length=2000)


class CorrectionDecision(Input):
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=2, max_length=2000)


@router.get("/shift-rosters")
def list_rosters(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                 user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    data = list_records(ShiftRoster, ROSTER, "D02", user, session, limit, offset)
    return {**data, "access": department_access(user, "D02")}


@router.post("/shift-rosters", status_code=201)
def create_roster(body: RosterCreate, user: User = Depends(get_current_user),
                  session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    active_employee(body.employee_id, user, session)
    return create_record(ShiftRoster, ROSTER, "D02", user, session, body.model_dump())


@router.patch("/shift-rosters/{roster_id}")
def change_roster(roster_id: str, body: RosterUpdate, user: User = Depends(get_current_user),
                  session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    row = find_record(ShiftRoster, roster_id, user, session)
    active_employee(row.employee_id, user, session)
    changed = session.execute(update(ShiftRoster).where(
        ShiftRoster.id == row.id, ShiftRoster.tenant_id == user.tenant_id,
        ShiftRoster.version == body.expected_version,
    ).values(**body.model_dump(exclude={"expected_version"}), version=body.expected_version + 1))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Roster changed; reload before editing.")
    record_audit(session, user, "attendance.roster.change", row.__tablename__, row.id,
                 {"previous_version": body.expected_version})
    session.commit()
    session.refresh(row)
    return payload(row, ROSTER)


@router.get("/attendance-corrections")
def list_corrections(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                     user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    data = list_records(AttendanceCorrection, CORRECTION, "D02", user, session, limit, offset)
    return {**data, "access": department_access(user, "D02")}


def claim_attendance(session, user, row, version, minutes):
    changed = session.execute(update(AttendanceRecord).where(
        AttendanceRecord.id == row.id, AttendanceRecord.tenant_id == user.tenant_id,
        AttendanceRecord.status == "approved", AttendanceRecord.version == version,
        AttendanceRecord.minutes_worked == row.minutes_worked,
    ).values(version=version + 1, minutes_worked=minutes))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Approved attendance changed; reload before continuing.")


@router.post("/attendance-corrections", status_code=201)
def submit_correction(body: CorrectionCreate, user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    require_department(user, "D02", "manage")
    row = find_record(AttendanceRecord, body.attendance_id, user, session)
    if not body.reason.strip() or body.new_minutes == row.minutes_worked:
        raise HTTPException(422, detail="Provide a reason and a different minute count.")
    before = row.minutes_worked
    claim_attendance(session, user, row, body.expected_version, before)
    pending = session.scalar(select(AttendanceCorrection.id).where(
        AttendanceCorrection.tenant_id == user.tenant_id,
        AttendanceCorrection.attendance_id == row.id, AttendanceCorrection.status == "submitted",
    ).limit(1))
    if pending is not None:
        session.rollback()
        raise HTTPException(409, detail="A correction is already awaiting review.")
    correction = AttendanceCorrection(
        id=str(uuid4()), tenant_id=user.tenant_id, attendance_id=row.id,
        reference=body.reference, old_minutes=before, new_minutes=body.new_minutes,
        attendance_version=body.expected_version + 1, reason=body.reason.strip(), created_by=user.id,
    )
    session.add(correction)
    record_audit(session, user, "attendance.correction.submit", correction.__tablename__, correction.id,
                 {"attendance_id": row.id})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Correction reference already exists.") from exc
    session.refresh(correction)
    return payload(correction, CORRECTION)


@router.post("/attendance-corrections/{correction_id}/decision")
def decide_correction(correction_id: str, body: CorrectionDecision,
                      user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D02", "approve")
    correction = find_record(AttendanceCorrection, correction_id, user, session)
    row = find_record(AttendanceRecord, correction.attendance_id, user, session)
    if user.id in (correction.created_by, row.created_by):
        raise AccessDenied("Attendance submitter and correction requester cannot review this correction.")
    if correction.status != "submitted" or row.minutes_worked != correction.old_minutes:
        raise HTTPException(409, detail="Correction is no longer applicable.")
    if not body.note.strip():
        raise HTTPException(422, detail="Review note is required.")
    if correction.attendance_version >= 2147483647:
        raise HTTPException(409, detail="Attendance revision limit reached.")
    minutes = correction.new_minutes if body.decision == "approved" else correction.old_minutes
    claim_attendance(session, user, row, correction.attendance_version, minutes)
    changed = session.execute(update(AttendanceCorrection).where(
        AttendanceCorrection.id == correction.id,
        AttendanceCorrection.tenant_id == user.tenant_id,
        AttendanceCorrection.status == "submitted",
    ).values(status=body.decision, decided_by=user.id, decision_note=body.note.strip(), decided_at=utc_now()))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Correction was already decided.")
    record_audit(session, user, "attendance.correction.decision", correction.__tablename__, correction.id,
                 {"attendance_id": row.id, "decision": body.decision,
                  "old_minutes": correction.old_minutes, "new_minutes": minutes})
    session.commit()
    session.refresh(row)
    session.refresh(correction)
    return {"correction": payload(correction, CORRECTION), "attendance": payload(row, ATTENDANCE)}
