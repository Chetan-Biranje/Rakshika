"""Tenant-scoped workflow definitions and durable run queue APIs."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.dependencies import require_any_permission, require_permission
from universal_os.automation.validator import WorkflowValidationError, validate_workflow
from universal_os.automation.worker import RunRejected, execute_local
from universal_os.core.audit import write_audit_event
from universal_os.db import get_session
from universal_os.models import User, WorkflowDefinition, WorkflowRun, utc_now

router = APIRouter(prefix="/automation", tags=["automation"])


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    definition: dict = Field(default_factory=dict)


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    definition: dict | None = None


class WorkflowRunCreate(BaseModel):
    input: dict = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=128, pattern="^[A-Za-z0-9._:-]+$")


def definition_payload(item: WorkflowDefinition) -> dict:
    return {
        "id": item.id, "name": item.name, "description": item.description,
        "definition": item.definition, "status": item.status, "version": item.version,
        "created_at": item.created_at.isoformat(), "updated_at": item.updated_at.isoformat(),
    }


def run_payload(item: WorkflowRun) -> dict:
    return {
        "id": item.id, "workflow_id": item.workflow_id, "status": item.status,
        "input": item.input_data, "idempotency_key": item.idempotency_key,
        "result": item.result_data, "error": item.error_message,
        "created_at": item.created_at.isoformat(),
        "started_at": item.started_at.isoformat() if item.started_at else None,
        "finished_at": item.finished_at.isoformat() if item.finished_at else None,
    }


def get_workflow(workflow_id: str, tenant_id: str, session: Session) -> WorkflowDefinition:
    item = session.scalar(select(WorkflowDefinition).where(
        WorkflowDefinition.id == workflow_id,
        WorkflowDefinition.tenant_id == tenant_id,
    ))
    if item is None:
        raise HTTPException(status_code=404, detail={"code": "WORKFLOW_NOT_FOUND", "message": "Workflow was not found."})
    return item


@router.get("/node-types")
def list_node_types() -> dict:
    from universal_os.automation.validator import ALLOWED_NODE_TYPES
    return {"items": sorted(ALLOWED_NODE_TYPES), "execution_note": "Node types are declarative contracts; external actions require registered workers and approval policies."}


@router.get("/workflows")
def list_workflows(
    workflow_status: str | None = Query(default=None, alias="status", pattern="^(draft|active|archived)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("workflows:read", "workflows:manage", "workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(WorkflowDefinition).where(WorkflowDefinition.tenant_id == user.tenant_id)
    if workflow_status:
        query = query.where(WorkflowDefinition.status == workflow_status)
    rows = session.scalars(
        query.order_by(WorkflowDefinition.created_at.desc(), WorkflowDefinition.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [definition_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate,
    user: User = Depends(require_permission("workflows:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = WorkflowDefinition(
        id=str(uuid4()), tenant_id=user.tenant_id, name=payload.name.strip(),
        description=payload.description, definition=payload.definition,
        status="draft", version=1, created_by=user.id,
    )
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.workflow.create",
        resource_type="workflow_definition",
        resource_id=item.id,
    )
    session.commit()
    session.refresh(item)
    return definition_payload(item)


@router.get("/workflows/{workflow_id}")
def read_workflow(
    workflow_id: str,
    user: User = Depends(require_any_permission("workflows:read", "workflows:manage", "workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    return definition_payload(get_workflow(workflow_id, user.tenant_id, session))


@router.patch("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdate,
    user: User = Depends(require_permission("workflows:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = get_workflow(workflow_id, user.tenant_id, session)
    if item.status == "archived":
        raise HTTPException(status_code=409, detail={"code": "WORKFLOW_ARCHIVED", "message": "Archived workflows cannot be edited."})
    values = payload.model_dump(exclude_unset=True, exclude_none=True)
    if values:
        for key, value in values.items():
            setattr(item, key, value.strip() if key == "name" else value)
        item.version += 1
        if "definition" in values:
            item.status = "draft"
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="automation.workflow.update",
            resource_type="workflow_definition",
            resource_id=item.id,
            metadata={"version": item.version, "status": item.status},
        )
    session.commit()
    session.refresh(item)
    return definition_payload(item)


@router.post("/workflows/{workflow_id}/validate")
def validate_workflow_definition(
    workflow_id: str,
    user: User = Depends(require_any_permission("workflows:read", "workflows:manage", "workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    item = get_workflow(workflow_id, user.tenant_id, session)
    try:
        result = validate_workflow(item.definition)
    except WorkflowValidationError as exc:
        return {"valid": False, "errors": exc.errors}
    return result


@router.post("/workflows/{workflow_id}/activate")
def activate_workflow(
    workflow_id: str,
    user: User = Depends(require_permission("workflows:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = get_workflow(workflow_id, user.tenant_id, session)
    if item.status == "archived":
        raise HTTPException(status_code=409, detail={"code": "WORKFLOW_ARCHIVED", "message": "Archived workflows cannot be activated."})
    try:
        validate_workflow(item.definition)
    except WorkflowValidationError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_WORKFLOW", "errors": exc.errors}) from exc
    item.status = "active"
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.workflow.activate",
        resource_type="workflow_definition",
        resource_id=item.id,
        metadata={"version": item.version},
    )
    session.commit()
    session.refresh(item)
    return definition_payload(item)


@router.post("/workflows/{workflow_id}/archive")
def archive_workflow(
    workflow_id: str,
    user: User = Depends(require_permission("workflows:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = get_workflow(workflow_id, user.tenant_id, session)
    item.status = "archived"
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.workflow.archive",
        resource_type="workflow_definition",
        resource_id=item.id,
    )
    session.commit()
    session.refresh(item)
    return definition_payload(item)


@router.post("/workflows/{workflow_id}/runs", status_code=status.HTTP_202_ACCEPTED)
def enqueue_workflow_run(
    workflow_id: str,
    payload: WorkflowRunCreate,
    user: User = Depends(require_permission("workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    workflow = get_workflow(workflow_id, user.tenant_id, session)
    if workflow.status != "active":
        raise HTTPException(status_code=409, detail={"code": "WORKFLOW_NOT_ACTIVE", "message": "Only active workflows can be queued."})
    try:
        validate_workflow(workflow.definition)
    except WorkflowValidationError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_WORKFLOW", "errors": exc.errors}) from exc

    existing = session.scalar(select(WorkflowRun).where(
        WorkflowRun.tenant_id == user.tenant_id,
        WorkflowRun.idempotency_key == payload.idempotency_key,
    ))
    if existing is not None:
        if existing.workflow_id != workflow.id or existing.input_data != payload.input:
            raise HTTPException(status_code=409, detail={"code": "IDEMPOTENCY_KEY_REUSED", "message": "Idempotency key is already used with a different workflow or input."})
        return run_payload(existing)

    run = WorkflowRun(
        id=str(uuid4()), tenant_id=user.tenant_id, workflow_id=workflow.id,
        workflow_version=workflow.version, definition_snapshot=workflow.definition,
        input_data=payload.input, idempotency_key=payload.idempotency_key,
        status="queued", created_by=user.id,
    )
    session.add(run)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.run.enqueue",
        resource_type="workflow_run",
        resource_id=run.id,
        metadata={"workflow_id": workflow.id, "workflow_version": workflow.version},
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(select(WorkflowRun).where(
            WorkflowRun.tenant_id == user.tenant_id,
            WorkflowRun.idempotency_key == payload.idempotency_key,
        ))
        if existing is None:
            raise
        if existing.workflow_id != workflow.id or existing.input_data != payload.input:
            raise HTTPException(status_code=409, detail={"code": "IDEMPOTENCY_KEY_REUSED", "message": "Idempotency key is already used with a different workflow or input."})
        return run_payload(existing)
    session.refresh(run)
    return run_payload(run)


@router.get("/runs")
def list_runs(
    run_status: str | None = Query(default=None, alias="status", pattern="^(queued|running|waiting_approval|succeeded|failed|cancelled)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("workflows:read", "workflows:manage", "workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(WorkflowRun).where(WorkflowRun.tenant_id == user.tenant_id)
    if run_status:
        query = query.where(WorkflowRun.status == run_status)
    rows = session.scalars(
        query.order_by(WorkflowRun.created_at.desc(), WorkflowRun.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [run_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


def _get_run(run_id: str, tenant_id: str, session: Session) -> WorkflowRun:
    run = session.scalar(
        select(WorkflowRun).where(WorkflowRun.id == run_id, WorkflowRun.tenant_id == tenant_id)
    )
    if run is None:
        raise HTTPException(status_code=404, detail={"code": "RUN_NOT_FOUND", "message": "Workflow run was not found."})
    return run


@router.get("/runs/{run_id}")
def get_run(
    run_id: str,
    user: User = Depends(require_any_permission("workflows:read", "workflows:manage", "workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    return run_payload(_get_run(run_id, user.tenant_id, session))


@router.post("/runs/{run_id}/cancel")
def cancel_run(
    run_id: str,
    user: User = Depends(require_permission("workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    run = _get_run(run_id, user.tenant_id, session)
    if run.status not in {"queued", "waiting_approval"}:
        raise HTTPException(status_code=409, detail={"code": "RUN_NOT_CANCELLABLE", "message": "Only queued or waiting runs can be cancelled."})
    run.status = "cancelled"
    run.finished_at = utc_now()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.run.cancel",
        resource_type="workflow_run",
        resource_id=run.id,
    )
    session.commit()
    session.refresh(run)
    return run_payload(run)


@router.post("/runs/{run_id}/resume")
def resume_run(
    run_id: str,
    user: User = Depends(require_permission("workflows:execute")),
    session: Session = Depends(get_session),
) -> dict:
    run = _get_run(run_id, user.tenant_id, session)
    if run.status not in {"queued", "waiting_approval"}:
        raise HTTPException(status_code=409, detail={"code": "RUN_NOT_RESUMABLE", "message": "Run is not queued or awaiting approval."})
    if run.started_at is None:
        run.started_at = utc_now()
    try:
        result = execute_local(session, run)
    except RunRejected as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="automation.run.failed",
            resource_type="workflow_run",
            resource_id=run.id,
            metadata={"reason": str(exc)},
        )
        session.commit()
        session.refresh(run)
        return run_payload(run)
    run.result_data = result
    if run.status != "waiting_approval":
        run.status = "succeeded"
        run.finished_at = utc_now()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="automation.run.resume",
        resource_type="workflow_run",
        resource_id=run.id,
        metadata={"status": run.status},
    )
    session.commit()
    session.refresh(run)
    return run_payload(run)
