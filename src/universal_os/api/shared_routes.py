"""Shared tenant-scoped customer, document and approval APIs."""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from universal_os.api.dependencies import has_any_permission, require_any_permission, require_permission
from universal_os.core.audit import write_audit_event
from universal_os.core.storage import LocalObjectStorage, MAX_DOCUMENT_BYTES, StorageError
from universal_os.db import get_session
from universal_os.models import ApprovalRequest, Customer, DocumentObject, DocumentRecord, User

router = APIRouter(prefix="/shared", tags=["shared business primitives"])


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    notes: str = Field(default="", max_length=4000)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=4000)


class DocumentMetadataCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    description: str = Field(default="", max_length=4000)
    storage_key: str = Field(min_length=8, max_length=512)
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(ge=0, le=2_000_000_000)


class ApprovalCreate(BaseModel):
    resource_type: str = Field(min_length=2, max_length=80, pattern="^[a-z][a-z0-9_.-]*$")
    resource_id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=2, max_length=240)
    requested_approver_id: str | None = None


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=4000)


def customer_payload(item: Customer) -> dict:
    return {"id": item.id, "name": item.name, "email": item.email, "phone": item.phone, "notes": item.notes, "created_at": item.created_at.isoformat()}


def document_payload(item: DocumentRecord) -> dict:
    return {"id": item.id, "title": item.title, "description": item.description, "storage_key": item.storage_key, "content_type": item.content_type, "size_bytes": item.size_bytes, "created_at": item.created_at.isoformat()}


def approval_payload(item: ApprovalRequest) -> dict:
    return {"id": item.id, "resource_type": item.resource_type, "resource_id": item.resource_id, "title": item.title, "status": item.status, "requested_by": item.requested_by, "requested_approver_id": item.requested_approver_id, "decision_by": item.decision_by, "decision_note": item.decision_note, "created_at": item.created_at.isoformat(), "decided_at": item.decided_at.isoformat() if item.decided_at else None}


@router.get("/customers")
def list_customers(
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("customers:read", "customers:manage")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(Customer).where(Customer.tenant_id == user.tenant_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(or_(Customer.name.ilike(pattern), Customer.email.ilike(pattern)))
    rows = session.scalars(
        query.order_by(Customer.created_at.desc(), Customer.id).offset(offset).limit(limit + 1)
    ).all()
    items = [customer_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, user: User = Depends(require_permission("customers:manage")), session: Session = Depends(get_session)) -> dict:
    item = Customer(id=str(uuid4()), tenant_id=user.tenant_id, name=payload.name.strip(), email=str(payload.email).lower() if payload.email else None, phone=payload.phone, notes=payload.notes, created_by=user.id)
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.customer.create",
        resource_type="customer",
        resource_id=item.id,
    )
    session.commit()
    session.refresh(item)
    return customer_payload(item)


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    user: User = Depends(require_permission("customers:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = session.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.tenant_id == user.tenant_id)
    )
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "CUSTOMER_NOT_FOUND", "message": "Customer was not found."})
    values = payload.model_dump(exclude_unset=True)
    if "name" in values and values["name"] is not None:
        item.name = values["name"].strip()
    if "email" in values:
        item.email = str(values["email"]).lower() if values["email"] else None
    if "phone" in values:
        item.phone = values["phone"]
    if "notes" in values and values["notes"] is not None:
        item.notes = values["notes"]
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.customer.update",
        resource_type="customer",
        resource_id=item.id,
    )
    session.commit()
    session.refresh(item)
    return customer_payload(item)


@router.get("/documents")
def list_documents(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("documents:read", "documents:manage")),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(DocumentRecord)
        .where(DocumentRecord.tenant_id == user.tenant_id)
        .order_by(DocumentRecord.created_at.desc(), DocumentRecord.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [document_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document_metadata(payload: DocumentMetadataCreate, user: User = Depends(require_permission("documents:manage")), session: Session = Depends(get_session)) -> dict:
    # Metadata registration path; binary uploads use /shared/documents/upload.
    if payload.storage_key.startswith("/") or ".." in payload.storage_key.split("/"):
        raise HTTPException(status_code=422, detail={"code": "INVALID_STORAGE_KEY", "message": "Storage key must be a relative opaque object key."})
    item = DocumentRecord(id=str(uuid4()), tenant_id=user.tenant_id, title=payload.title.strip(), description=payload.description, storage_key=payload.storage_key, content_type=payload.content_type, size_bytes=payload.size_bytes, created_by=user.id)
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.document.create",
        resource_type="document_record",
        resource_id=item.id,
    )
    session.commit()
    session.refresh(item)
    return document_payload(item)


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    title: str = Form(min_length=2, max_length=240),
    description: str = Form(default="", max_length=4000),
    file: UploadFile = File(...),
    user: User = Depends(require_permission("documents:manage")),
    session: Session = Depends(get_session),
) -> dict:
    content_type = (file.content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    raw = await file.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail={"code": "DOCUMENT_TOO_LARGE", "message": "Document exceeds 10 MB limit."})
    doc_id = str(uuid4())
    safe_name = Path(file.filename or "document.bin").name[:120]
    storage = LocalObjectStorage()
    try:
        digest = storage.put(user.tenant_id, doc_id, raw, content_type)
    except StorageError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_DOCUMENT", "message": str(exc)}) from exc

    record = DocumentRecord(
        id=doc_id,
        tenant_id=user.tenant_id,
        title=title.strip(),
        description=description,
        storage_key=f"local/{doc_id}/{safe_name}",
        content_type=content_type,
        size_bytes=len(raw),
        created_by=user.id,
    )
    obj = DocumentObject(
        document_id=doc_id,
        tenant_id=user.tenant_id,
        sha256=digest,
        storage_backend="local",
    )
    session.add(record)
    session.flush()
    session.add(obj)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.document.upload",
        resource_type="document_record",
        resource_id=doc_id,
        metadata={"size_bytes": len(raw), "content_type": content_type, "sha256": digest},
    )
    try:
        session.commit()
    except Exception:
        session.rollback()
        storage.delete(user.tenant_id, doc_id)
        raise
    session.refresh(record)
    return {**document_payload(record), "sha256": digest, "has_content": True}


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: str,
    user: User = Depends(require_any_permission("documents:read", "documents:manage")),
    session: Session = Depends(get_session),
) -> Response:
    record = session.scalar(
        select(DocumentRecord).where(
            DocumentRecord.id == document_id, DocumentRecord.tenant_id == user.tenant_id
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document was not found."})
    obj = session.get(DocumentObject, record.id)
    if obj is None or obj.tenant_id != user.tenant_id:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_CONTENT_NOT_FOUND", "message": "No binary content stored for this document."})
    storage = LocalObjectStorage()
    try:
        content = storage.get(user.tenant_id, record.id, expected_sha256=obj.sha256)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_CONTENT_NOT_FOUND", "message": str(exc)}) from exc
    except StorageError as exc:
        raise HTTPException(status_code=500, detail={"code": "DOCUMENT_INTEGRITY_ERROR", "message": str(exc)}) from exc
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.document.download",
        resource_type="document_record",
        resource_id=record.id,
    )
    session.commit()
    return Response(
        content=content,
        media_type=record.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{record.id}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/documents/{document_id}/extract-text")
def extract_document_text(
    document_id: str,
    user: User = Depends(require_any_permission("documents:read", "documents:manage")),
    session: Session = Depends(get_session),
) -> dict:
    """Safely extract readable text from stored encrypted documents (UTF-8 or basic PDF text)."""
    import re
    import zlib

    record = session.scalar(
        select(DocumentRecord).where(
            DocumentRecord.id == document_id, DocumentRecord.tenant_id == user.tenant_id
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document was not found."})
    obj = session.get(DocumentObject, record.id)
    if obj is None or obj.tenant_id != user.tenant_id:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_CONTENT_NOT_FOUND", "message": "No binary content stored."})
    content = LocalObjectStorage().get(user.tenant_id, record.id, expected_sha256=obj.sha256)
    extracted = ""
    method = "unsupported"
    if record.content_type in {"text/plain", "text/csv", "application/json"}:
        extracted = content.decode("utf-8", errors="replace")
        method = "utf8"
    elif record.content_type == "application/pdf":
        chunks: list[str] = []
        for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", content, re.DOTALL):
            raw_stream = match.group(1)
            try:
                decoded = zlib.decompress(raw_stream)
            except zlib.error:
                decoded = raw_stream
            for lit in re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", decoded):
                chunks.append(lit.decode("latin-1", errors="ignore"))
        extracted = " ".join(chunks).strip()
        method = "pdf_basic_stream" if extracted else "pdf_no_extractable_text"
    return {
        "document_id": record.id,
        "title": record.title,
        "content_type": record.content_type,
        "method": method,
        "text": extracted[:50000],
        "truncated": len(extracted) > 50000,
    }


@router.delete("/documents/{document_id}", status_code=204, response_class=Response)
def delete_document(
    document_id: str,
    user: User = Depends(require_permission("documents:manage")),
    session: Session = Depends(get_session),
) -> Response:
    record = session.scalar(
        select(DocumentRecord).where(
            DocumentRecord.id == document_id, DocumentRecord.tenant_id == user.tenant_id
        )
    )
    if record is None:
        raise HTTPException(status_code=404, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document was not found."})
    obj = session.get(DocumentObject, record.id)
    if obj is not None:
        session.delete(obj)
    session.delete(record)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.document.delete",
        resource_type="document_record",
        resource_id=document_id,
    )
    session.commit()
    LocalObjectStorage().delete(user.tenant_id, document_id)
    return Response(status_code=204)


@router.get("/approvals")
def list_approvals(
    approval_status: str | None = Query(default=None, alias="status", pattern="^(pending|approved|rejected)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("approvals:read", "approvals:create", "approvals:manage")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(ApprovalRequest).where(ApprovalRequest.tenant_id == user.tenant_id)
    if not has_any_permission(user, "approvals:read", "approvals:manage"):
        query = query.where(
            or_(
                ApprovalRequest.requested_by == user.id,
                ApprovalRequest.requested_approver_id == user.id,
            )
        )
    if approval_status:
        query = query.where(ApprovalRequest.status == approval_status)
    rows = session.scalars(
        query.order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [approval_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
def create_approval(payload: ApprovalCreate, user: User = Depends(require_permission("approvals:create")), session: Session = Depends(get_session)) -> dict:
    if payload.requested_approver_id:
        approver = session.scalar(select(User).where(User.id == payload.requested_approver_id, User.tenant_id == user.tenant_id, User.is_active.is_(True)))
        if approver is None:
            raise HTTPException(status_code=422, detail={"code": "INVALID_APPROVER", "message": "Approver must be an active user in this organization."})
    item = ApprovalRequest(id=str(uuid4()), tenant_id=user.tenant_id, resource_type=payload.resource_type, resource_id=payload.resource_id, title=payload.title.strip(), requested_by=user.id, requested_approver_id=payload.requested_approver_id)
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.approval.create",
        resource_type="approval_request",
        resource_id=item.id,
        metadata={"target_resource_type": payload.resource_type},
    )
    session.commit()
    session.refresh(item)
    return approval_payload(item)


@router.post("/approvals/{approval_id}/decision")
def decide_approval(approval_id: str, payload: ApprovalDecision, user: User = Depends(require_permission("approvals:manage")), session: Session = Depends(get_session)) -> dict:
    item = session.scalar(select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == user.tenant_id))
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "APPROVAL_NOT_FOUND", "message": "Approval request was not found."})
    if item.status != "pending":
        raise HTTPException(status_code=409, detail={"code": "APPROVAL_ALREADY_DECIDED", "message": "This approval request has already been decided."})
    if item.requested_approver_id and item.requested_approver_id != user.id and not user.is_superuser:
        allowed = any(permission.key == "*" for role in user.roles if role.tenant_id == user.tenant_id for permission in role.permissions)
        if not allowed:
            raise HTTPException(status_code=403, detail={"code": "NOT_ASSIGNED_APPROVER", "message": "This approval request is assigned to another approver."})
    changed = session.execute(update(ApprovalRequest).where(
        ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == user.tenant_id,
        ApprovalRequest.status == "pending",
    ).values(status=payload.decision, decision_by=user.id,
             decision_note=payload.note, decided_at=datetime.now(timezone.utc)))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(status_code=409, detail="Approval was already decided.")
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="shared.approval.decision",
        resource_type="approval_request",
        resource_id=item.id,
        metadata={"decision": payload.decision},
    )
    session.commit()
    session.refresh(item)
    return approval_payload(item)
