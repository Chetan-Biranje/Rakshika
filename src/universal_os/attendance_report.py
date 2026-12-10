"""Approved-attendance report. Reads approved records only and digests its canonical JSON.

The effective minutes for a worker and day are the approved record's current minutes. The
correction workflow changes them only when a correction is approved, so submitted, rejected and
pending-correction state cannot reach this report. Record versions are left out of the report
because submitting a correction increments the version without changing the approved minutes.
"""
import hashlib
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.models import AttendanceRecord, EmployeeRecord

REPORT_TYPE = "approved_attendance"
REPORT_VERSION = 1
DIGEST_ALGORITHM = "sha256-canonical-json-v1"
MAX_PERIOD_DAYS = 93


def build_approved_report(session: Session, tenant_id: str, site_code: str,
                          start_date: date, end_date: date) -> dict:
    rows = session.execute(
        select(AttendanceRecord.id, AttendanceRecord.work_date, AttendanceRecord.minutes_worked,
               EmployeeRecord.id, EmployeeRecord.employee_code, EmployeeRecord.display_name)
        .join(EmployeeRecord, EmployeeRecord.id == AttendanceRecord.employee_id)
        .where(AttendanceRecord.tenant_id == tenant_id, EmployeeRecord.tenant_id == tenant_id,
               AttendanceRecord.status == "approved", AttendanceRecord.site_code == site_code,
               AttendanceRecord.work_date >= start_date, AttendanceRecord.work_date <= end_date)
        .order_by(EmployeeRecord.employee_code, AttendanceRecord.work_date, AttendanceRecord.id)
    ).all()
    workers: dict[str, dict] = {}
    for attendance_id, work_date, minutes, employee_id, code, name in rows:
        worker = workers.setdefault(employee_id, {
            "employee_id": employee_id, "employee_code": code, "display_name": name,
            "total_minutes": 0, "days": []})
        worker["days"].append({"attendance_id": attendance_id, "work_date": work_date.isoformat(),
                               "minutes_worked": minutes})
        worker["total_minutes"] += minutes
    listed = list(workers.values())
    return {
        "report_type": REPORT_TYPE, "report_version": REPORT_VERSION, "site_code": site_code,
        "period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
        "workers": listed,
        "totals": {"workers": len(listed), "attendance_days": len(rows),
                   "minutes": sum(worker["total_minutes"] for worker in listed)},
    }


def report_digest(report: dict) -> str:
    canonical = json.dumps(report, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
