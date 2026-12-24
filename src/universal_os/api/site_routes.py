"""Site-scoped attendance with retry-safe submission and optional location evidence.

Raw worker coordinates are evaluated transiently and are not persisted.
Location supplied by a client is advisory, not trusted proof of presence.
"""
from datetime import date
from math import asin, cos, radians, sin, sqrt
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, Name, find_record, payload
from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.api.department_routes import record_audit
from universal_os.api.people_routes import ATTENDANCE, active_employee
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.models import AttendanceRecord, AttendanceSyncEvent, SiteMembership, User, WorkSite

router = APIRouter(prefix="/sites", tags=["site attendance"])


class SiteCreate(Input):
    code: Code
    name: Name
    latitude_e6: int = Field(strict=True, ge=-90000000, le=90000000)
    longitude_e6: int = Field(strict=True, ge=-180000000, le=180000000)
    radius_m: int = Field(strict=True, ge=25, le=1000)


class MembershipCreate(Input):
    user_id: str = Field(min_length=1, max_length=36)
    employee_id: str | None = Field(default=None, max_length=36)
    role: Literal["worker", "supervisor"]

    @model_validator(mode="after")
    def check_role(self):
        if (self.role == "worker") != bool(self.employee_id):
            raise ValueError("Worker membership requires an employee; supervisor membership does not.")
        return self


class LocationEvidence(Input):
    consent: Literal[True]
    latitude_e6: int = Field(strict=True, ge=-90000000, le=90000000)
    longitude_e6: int = Field(strict=True, ge=-180000000, le=180000000)
    accuracy_m: int = Field(strict=True, ge=1, le=10000)


class Submission(Input):
    event_id: UUID
    work_date: date
    minutes_worked: int = Field(strict=True, ge=0, le=1440)
    location: LocationEvidence | None = None


class Decision(Input):
    decision: Literal["approved", "rejected"]


def classify_location(site, evidence):
    if evidence is None:
        return "not_provided"
    lat1, lat2 = radians(site.latitude_e6 / 1000000), radians(evidence.latitude_e6 / 1000000)
    delta_lat = lat2 - lat1
    delta_lon = radians((evidence.longitude_e6 - site.longitude_e6) / 1000000)
    h = sin(delta_lat / 2)**2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2)**2
    distance = 12742000 * asin(sqrt(min(1.0, max(0.0, h))))
    if distance + evidence.accuracy_m <= site.radius_m:
        return "within_radius"
    if distance - evidence.accuracy_m > site.radius_m:
        return "outside_radius"
    return "uncertain"


def site_member(session, user, site_id, role=None):
    site = find_record(WorkSite, site_id, user, session)
    if not site.is_active:
        raise AccessDenied("Site is inactive.")
    member = session.scalar(select(SiteMembership).where(
        SiteMembership.tenant_id == user.tenant_id,
        SiteMembership.site_id == site.id, SiteMembership.user_id == user.id,
        SiteMembership.is_active.is_(True),
    ))
    if member is None or (role is not None and member.role != role):
        raise AccessDenied("Active site membership is required.")
    return site, member


def attendance_payload(event, record):
    return {**payload(record, ATTENDANCE), "event_id": event.event_id,
            "location_result": event.location_result, "site_id": event.site_id}


def replay(session, user, site, member, body):
    event = session.scalar(select(AttendanceSyncEvent).where(
        AttendanceSyncEvent.tenant_id == user.tenant_id,
        AttendanceSyncEvent.user_id == user.id,
        AttendanceSyncEvent.event_id == str(body.event_id),
    ))
    if event is None:
        return None
    record = find_record(AttendanceRecord, event.attendance_id, user, session)
    if (event.site_id != site.id or record.employee_id != member.employee_id
            or record.work_date != body.work_date or record.minutes_worked != body.minutes_worked):
        raise HTTPException(409, detail="Event ID was already used for different attendance data.")
    # A replay never replaces the original location assessment.
    return attendance_payload(event, record)


@router.post("", status_code=201)
def create_site(body: SiteCreate, user: User = Depends(require_permission("sites:manage")),
                session: Session = Depends(get_session)):
    site = WorkSite(id=str(uuid4()), tenant_id=user.tenant_id, **body.model_dump())
    session.add(site)
    record_audit(session, user, "site.create", "work_sites", site.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Site code already exists.") from exc
    return {"id": site.id, "code": site.code, "name": site.name}


@router.post("/{site_id}/members", status_code=201)
def add_member(site_id: str, body: MembershipCreate,
               user: User = Depends(require_permission("sites:manage")),
               session: Session = Depends(get_session)):
    site = find_record(WorkSite, site_id, user, session)
    if not site.is_active:
        raise HTTPException(409, detail="Site is inactive.")
    target = find_record(User, body.user_id, user, session)
    if not target.is_active:
        raise HTTPException(409, detail="Account is inactive.")
    if body.employee_id:
        active_employee(body.employee_id, user, session)
    item = SiteMembership(id=str(uuid4()), tenant_id=user.tenant_id, site_id=site.id,
                          **body.model_dump())
    session.add(item)
    record_audit(session, user, "site.membership.create", "site_memberships", item.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Site membership already exists.") from exc
    return {"id": item.id, "site_id": site.id, "role": item.role}


@router.post("/{site_id}/members/{member_id}/revoke")
def revoke_member(site_id: str, member_id: str,
                  user: User = Depends(require_permission("sites:manage")),
                  session: Session = Depends(get_session)):
    item = find_record(SiteMembership, member_id, user, session)
    if item.site_id != site_id:
        raise ResourceNotFound("Site membership")
    session.execute(update(SiteMembership).where(
        SiteMembership.id == item.id, SiteMembership.tenant_id == user.tenant_id,
    ).values(is_active=False))
    record_audit(session, user, "site.membership.revoke", "site_memberships", item.id, {})
    session.commit()
    return {"id": item.id, "is_active": False}


@router.get("/mine")
def my_sites(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    rows = session.execute(select(WorkSite, SiteMembership).join(
        SiteMembership, SiteMembership.site_id == WorkSite.id,
    ).where(WorkSite.tenant_id == user.tenant_id, WorkSite.is_active.is_(True),
            SiteMembership.tenant_id == user.tenant_id, SiteMembership.user_id == user.id,
            SiteMembership.is_active.is_(True)).order_by(WorkSite.code).limit(100)).all()
    return {"items": [{"id": site.id, "code": site.code, "name": site.name,
                       "role": member.role} for site, member in rows]}


@router.post("/{site_id}/attendance/sync")
def sync_attendance(site_id: str, body: Submission, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    site, member = site_member(session, user, site_id, "worker")
    active_employee(member.employee_id, user, session)
    existing = replay(session, user, site, member, body)
    if existing is not None:
        return existing
    record = AttendanceRecord(id=str(uuid4()), tenant_id=user.tenant_id,
                              employee_id=member.employee_id, site_code=site.code,
                              work_date=body.work_date, minutes_worked=body.minutes_worked,
                              created_by=user.id)
    event = AttendanceSyncEvent(id=str(uuid4()), tenant_id=user.tenant_id, user_id=user.id,
                                site_id=site.id, event_id=str(body.event_id),
                                attendance_id=record.id,
                                location_result=classify_location(site, body.location))
    try:
        session.add(record)
        session.flush()
        session.add(event)
        record_audit(session, user, "site.attendance.submit", "hr_attendance_records", record.id,
                     {"site_id": site.id, "location_result": event.location_result})
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        site, member = site_member(session, user, site_id, "worker")
        existing = replay(session, user, site, member, body)
        if existing is not None:
            return existing
        raise HTTPException(409, detail="Attendance already exists for this employee and date.") from exc
    session.refresh(record)
    session.refresh(event)
    return attendance_payload(event, record)


@router.get("/{site_id}/attendance")
def list_site_attendance(site_id: str, limit: int = Query(50, ge=1, le=100),
                         offset: int = Query(0, ge=0, le=10000),
                         user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    site, member = site_member(session, user, site_id)
    query = select(AttendanceSyncEvent, AttendanceRecord).join(
        AttendanceRecord, AttendanceSyncEvent.attendance_id == AttendanceRecord.id,
    ).where(AttendanceSyncEvent.tenant_id == user.tenant_id,
            AttendanceRecord.tenant_id == user.tenant_id, AttendanceSyncEvent.site_id == site.id)
    if member.role == "worker":
        query = query.where(AttendanceSyncEvent.user_id == user.id,
                            AttendanceRecord.employee_id == member.employee_id)
    rows = session.execute(query.order_by(AttendanceRecord.work_date.desc(), AttendanceRecord.id)
                           .offset(offset).limit(limit + 1)).all()
    return {"items": [attendance_payload(event, record) for event, record in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


@router.post("/{site_id}/attendance/{record_id}/decision")
def decide_site_attendance(site_id: str, record_id: str, body: Decision,
                           user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    site, _ = site_member(session, user, site_id, "supervisor")
    event = session.scalar(select(AttendanceSyncEvent).where(
        AttendanceSyncEvent.tenant_id == user.tenant_id, AttendanceSyncEvent.site_id == site.id,
        AttendanceSyncEvent.attendance_id == record_id,
    ))
    if event is None:
        raise ResourceNotFound("Site attendance")
    record = find_record(AttendanceRecord, record_id, user, session)
    if record.created_by == user.id:
        raise AccessDenied("Submitters cannot decide their own attendance.")
    changed = session.execute(update(AttendanceRecord).where(
        AttendanceRecord.id == record.id, AttendanceRecord.tenant_id == user.tenant_id,
        AttendanceRecord.status == "submitted", AttendanceRecord.created_by != user.id,
    ).values(status=body.decision, decided_by=user.id))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(409, detail="Attendance has already been decided.")
    record_audit(session, user, "site.attendance.decision", "hr_attendance_records", record.id,
                 {"site_id": site.id, "decision": body.decision})
    session.commit()
    session.refresh(record)
    return attendance_payload(event, record)
