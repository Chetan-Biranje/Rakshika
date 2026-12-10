"""Disabled-by-default optional attendance evidence development endpoint."""
import base64
import binascii
import io
import json
import os
from datetime import timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field, ValidationError, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Input
from universal_os.api.dependencies import require_permission
from universal_os.api.department_routes import record_audit, require_department
from universal_os.config import get_settings
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.models import AttendanceAssignment, AttendanceEvidence, AttendanceRecord, AttendanceSyncEvent, SiteMembership, WorkSite, User, utc_now

router = APIRouter(prefix="/attendance-evidence", tags=["optional attendance evidence"])
MAX_PHOTO = 1024 * 1024
MAX_BODY = 1500000


class EvidenceInput(Input):
    notice_acknowledged: bool = Field(strict=True)
    photo_base64: str | None = Field(default=None, max_length=1400000)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_evidence(self):
        if not self.notice_acknowledged:
            raise ValueError("Explicit evidence notice acknowledgement required.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Both location coordinates are required together.")
        if not self.photo_base64 and self.latitude is None:
            raise ValueError("Provide optional photo or approximate location evidence.")
        return self


def cipher():
    # Development gate is intentionally independent of tenant configuration.
    # Never collect actual worker evidence until the production policy is reviewed.
    if get_settings().app_env != "development" or os.getenv("ATTENDANCE_EVIDENCE_ENABLED") != "true":
        raise HTTPException(503, detail="Attendance evidence is disabled.")
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        key = base64.b64decode(os.environ["ATTENDANCE_EVIDENCE_KEY"], validate=True)
        if len(key) != 32:
            raise ValueError("Invalid key size")
        return AESGCM(key)
    except (ImportError, KeyError, ValueError, binascii.Error) as exc:
        raise HTTPException(503, detail="Evidence encryption is not configured.") from exc


def sanitize_jpeg(encoded):
    """Decode and re-encode a bounded JPEG without original metadata."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise HTTPException(503, detail="Evidence image processing is unavailable.") from exc
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not 0 < len(raw) <= MAX_PHOTO:
            raise ValueError("Invalid photo size")
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as source:
            if source.width * source.height > 4000000:
                raise ValueError("Image too large")
            clean = ImageOps.exif_transpose(source).convert("RGB")
            clean.thumbnail((1280, 1280))
            clean.info.clear()
            output = io.BytesIO()
            clean.save(output, format="JPEG", quality=80)
            photo = output.getvalue()
            if len(photo) > MAX_PHOTO:
                raise ValueError("Re-encoded image too large")
            return base64.b64encode(photo).decode("ascii")
    except (OSError, ValueError, binascii.Error, Image.DecompressionBombError) as exc:
        raise HTTPException(422, detail="Invalid or oversized JPEG.") from exc


def binding(row):
    return json.dumps([row.tenant_id, row.attendance_id, row.id],
                      separators=(",", ":")).encode("utf-8")


async def read_input(request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413, detail="Evidence payload exceeds limit.")
        body.extend(chunk)
    try:
        return EvidenceInput.model_validate_json(body)
    except (ValidationError, ValueError) as exc:
        # Do not reflect photos or coordinates in validation errors.
        raise HTTPException(422, detail="Invalid evidence payload.") from exc


@router.post("/{attendance_id}", status_code=201)
async def submit_evidence(attendance_id: str, request: Request,
                          user: User = Depends(require_permission("attendance:evidence:submit")),
                          session: Session = Depends(get_session)):
    crypto = cipher()
    data = await read_input(request)
    attendance = session.scalar(select(AttendanceRecord).where(
        AttendanceRecord.id == attendance_id, AttendanceRecord.tenant_id == user.tenant_id,
    ).with_for_update())
    if attendance is None:
        raise ResourceNotFound("Attendance")
    if attendance.created_by != user.id or attendance.status != "submitted":
        raise AccessDenied("Only the submitter may attach evidence to pending attendance.")
    assignment = session.scalar(select(AttendanceAssignment).where(
        AttendanceAssignment.tenant_id == user.tenant_id,
        AttendanceAssignment.supervisor_id == user.id,
        AttendanceAssignment.employee_id == attendance.employee_id,
        AttendanceAssignment.site_code == attendance.site_code,
        AttendanceAssignment.active.is_(True),
    ).with_for_update())
    if assignment is None:
        # A worker may attach evidence only to their own site-originated record.
        event = session.scalar(select(AttendanceSyncEvent).where(
            AttendanceSyncEvent.tenant_id == user.tenant_id,
            AttendanceSyncEvent.attendance_id == attendance.id,
            AttendanceSyncEvent.user_id == user.id,
        ))
        member = None
        if event is not None:
            member = session.scalar(select(SiteMembership).join(
                WorkSite, WorkSite.id == SiteMembership.site_id,
            ).where(
                SiteMembership.tenant_id == user.tenant_id,
                SiteMembership.site_id == event.site_id,
                SiteMembership.user_id == user.id,
                SiteMembership.employee_id == attendance.employee_id,
                SiteMembership.role == "worker",
                SiteMembership.is_active.is_(True),
                WorkSite.tenant_id == user.tenant_id,
                WorkSite.code == attendance.site_code,
                WorkSite.is_active.is_(True),
            ).with_for_update())
        if member is None:
            raise AccessDenied("Current attendance assignment or worker membership is required.")
    safe = {"photo_base64": sanitize_jpeg(data.photo_base64) if data.photo_base64 else None,
            "approximate_location": None, "notice_acknowledged": True}
    if data.latitude is not None:
        # Store only a coarse user-supplied location, not exact GPS or proof of presence.
        safe["approximate_location"] = [round(data.latitude, 2), round(data.longitude, 2)]
    row = AttendanceEvidence(id=str(uuid4()), tenant_id=user.tenant_id,
                             attendance_id=attendance.id, created_by=user.id,
                             nonce=os.urandom(12), expires_at=utc_now() + timedelta(days=7))
    row.ciphertext = crypto.encrypt(row.nonce, json.dumps(safe).encode("utf-8"), binding(row))
    session.add(row)
    record_audit(session, user, "attendance.evidence.submit", "attendance_evidence", row.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Evidence already exists.") from exc
    return {"id": row.id, "expires_at": row.expires_at.isoformat()}


@router.get("/{attendance_id}")
def read_evidence(attendance_id: str, user: User = Depends(require_permission("attendance:evidence:read")),
                  session: Session = Depends(get_session)):
    require_department(user, "D02", "approve")
    crypto = cipher()
    row = session.scalar(select(AttendanceEvidence).where(
        AttendanceEvidence.tenant_id == user.tenant_id,
        AttendanceEvidence.attendance_id == attendance_id,
    ))
    if row is None:
        raise ResourceNotFound("Evidence")
    expiry = row.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= utc_now():
        raise ResourceNotFound("Evidence")
    from cryptography.exceptions import InvalidTag

    try:
        plaintext = crypto.decrypt(row.nonce, row.ciphertext, binding(row))
    except (InvalidTag, ValueError) as exc:
        raise HTTPException(503, detail="Evidence cannot be decrypted.") from exc
    record_audit(session, user, "attendance.evidence.read", "attendance_evidence", row.id, {})
    session.commit()
    return Response(content=plaintext, media_type="application/json",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
