"""Client-ready report built only from approved attendance records."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.attendance_report import (
    DIGEST_ALGORITHM, MAX_PERIOD_DAYS, build_approved_report, report_digest,
)
from universal_os.db import get_session
from universal_os.models import User

router = APIRouter(prefix="/attendance-reports", tags=["attendance reports"])

SiteCode = Annotated[str, Query(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")]


@router.get("/approved")
def approved_attendance_report(site_code: SiteCode, start_date: date, end_date: date,
                               user: User = Depends(get_current_user),
                               session: Session = Depends(get_session)):
    require_department(user, "D02", "read")
    if end_date < start_date or (end_date - start_date).days >= MAX_PERIOD_DAYS:
        raise HTTPException(422, detail=f"Use an ordered period of at most {MAX_PERIOD_DAYS} days.")
    site = site_code.upper()  # site codes are stored upper-case
    report = build_approved_report(session, user.tenant_id, site, start_date, end_date)
    digest = report_digest(report)
    record_audit(session, user, "attendance.report.generate", "attendance_report", digest, {
        "digest": digest, "site_code": site, "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(), "workers": report["totals"]["workers"],
        "minutes": report["totals"]["minutes"]})
    session.commit()
    return {"report": report, "digest": digest, "digest_algorithm": DIGEST_ALGORITHM}
