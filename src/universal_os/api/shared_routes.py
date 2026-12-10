"""Shared tenant-scoped customer, document metadata and approval APIs."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.api.workspace_routes import get_tenant_project
from universal_os.db import get_session
from universal_os.models import ApprovalRequest, Customer, DocumentRecord, User

router = APIRouter(prefix="/shared", tags=["shared business primitives"])


class CustomerCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    notes: str = Field(default="", max_length=4000)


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
def list_customers(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    items = session.scalars(select(Customer).where(Customer.tenant_id == user.tenant_id).order_by(Customer.created_at.desc())).all()
    return {"items": [customer_payload(item) for item in items], "count": len(items)}


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreate, user: User = Depends(require_permission("customers:manage")), session: Session = Depends(get_session)) -> dict:
    item = Customer(id=str(uuid4()), tenant_id=user.tenant_id, name=payload.name.strip(), email=str(payload.email).lower() if payload.email else None, phone=payload.phone, notes=payload.notes, created_by=user.id)
    session.add(item)
    session.commit()
    session.refresh(item)
    return customer_payload(item)


@router.get("/documents")
def list_documents(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    items = session.scalars(select(DocumentRecord).where(DocumentRecord.tenant_id == user.tenant_id).order_by(DocumentRecord.created_at.desc())).all()
    return {"items": [document_payload(item) for item in items], "count": len(items)}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document_metadata(payload: DocumentMetadataCreate, user: User = Depends(require_permission("documents:manage")), session: Session = Depends(get_session)) -> dict:
    # This endpoint stores metadata only. A configured object-storage adapter is required for file bytes.
    if payload.storage_key.startswith("/") or ".." in payload.storage_key.split("/"):
        raise HTTPException(status_code=422, detail={"code": "INVALID_STORAGE_KEY", "message": "Storage key must be a relative opaque object key."})
    item = DocumentRecord(id=str(uuid4()), tenant_id=user.tenant_id, title=payload.title.strip(), description=payload.description, storage_key=payload.storage_key, content_type=payload.content_type, size_bytes=payload.size_bytes, created_by=user.id)
    session.add(item)
    session.commit()
    session.refresh(item)
    return document_payload(item)


@router.get("/approvals")
def list_approvals(user: User = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    items = session.scalars(select(ApprovalRequest).where(ApprovalRequest.tenant_id == user.tenant_id).order_by(ApprovalRequest.created_at.desc())).all()
    return {"items": [approval_payload(item) for item in items], "count": len(items)}


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
def create_approval(payload: ApprovalCreate, user: User = Depends(require_permission("approvals:create")), session: Session = Depends(get_session)) -> dict:
    if payload.resource_type == "workspace_project":
        get_tenant_project(payload.resource_id, user.tenant_id, session)
    if payload.requested_approver_id:
        approver = session.scalar(select(User).where(User.id == payload.requested_approver_id, User.tenant_id == user.tenant_id, User.is_active.is_(True)))
        if approver is None:
            raise HTTPException(status_code=422, detail={"code": "INVALID_APPROVER", "message": "Approver must be an active user in this organization."})
    item = ApprovalRequest(id=str(uuid4()), tenant_id=user.tenant_id, resource_type=payload.resource_type, resource_id=payload.resource_id, title=payload.title.strip(), requested_by=user.id, requested_approver_id=payload.requested_approver_id)
    session.add(item)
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
    from datetime import datetime, timezone
    changed = session.execute(update(ApprovalRequest).where(
        ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == user.tenant_id,
        ApprovalRequest.status == "pending",
    ).values(status=payload.decision, decision_by=user.id,
             decision_note=payload.note, decided_at=datetime.now(timezone.utc)))
    if changed.rowcount != 1:
        session.rollback()
        raise HTTPException(status_code=409, detail="Approval was already decided.")
    session.commit()
    session.refresh(item)
    return approval_payload(item)
