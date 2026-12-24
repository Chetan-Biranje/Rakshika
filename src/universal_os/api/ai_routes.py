"""Tenant-scoped AI provider registry and human-gated agent execution routes."""
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.ai.adapter import AiProviderError, invoke_local_model, validate_ai_base_url
from universal_os.ai.security import PromptSecurityError, sanitize_untrusted_prompt
from universal_os.api.dependencies import require_any_permission, require_permission
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import ResourceNotFound
from universal_os.db import get_session
from universal_os.models import AiAgentRun, AiProviderConfig, ApprovalRequest, User, utc_now

router = APIRouter(prefix="/ai", tags=["AI agent framework"])


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProviderCreate(StrictInput):
    name: str = Field(min_length=2, max_length=120)
    provider_kind: Literal["disabled", "local_ollama", "aelyrix_local", "openai_compatible_local"] = "disabled"
    base_url: str = Field(default="", max_length=512)
    model_name: str = Field(default="", max_length=120)
    allow_external_actions: bool = False
    require_human_approval: bool = True


class ProviderUpdate(StrictInput):
    provider_kind: Literal["disabled", "local_ollama", "aelyrix_local", "openai_compatible_local"] | None = None
    base_url: str | None = Field(default=None, max_length=512)
    model_name: str | None = Field(default=None, max_length=120)
    require_human_approval: bool | None = None
    is_active: bool | None = None


class AgentRunCreate(StrictInput):
    provider_id: str = Field(min_length=1, max_length=36)
    task_type: Literal["summarize", "draft_work_item", "classify", "qa_review"]
    prompt_summary: str = Field(min_length=4, max_length=2000)


def _provider_payload(item: AiProviderConfig) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "provider_kind": item.provider_kind,
        "base_url": item.base_url,
        "model_name": item.model_name,
        "allow_external_actions": item.allow_external_actions,
        "require_human_approval": item.require_human_approval,
        "is_active": item.is_active,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
    }


def _run_payload(item: AiAgentRun) -> dict:
    return {
        "id": item.id,
        "provider_id": item.provider_id,
        "task_type": item.task_type,
        "prompt_summary": item.prompt_summary,
        "status": item.status,
        "approval_request_id": item.approval_request_id,
        "output": item.output_json,
        "error": item.error_message,
        "created_at": item.created_at.isoformat(),
        "finished_at": item.finished_at.isoformat() if item.finished_at else None,
    }


@router.get("/providers")
def list_providers(
    user: User = Depends(require_any_permission("ai:read", "ai:invoke", "ai:manage")),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(AiProviderConfig)
        .where(AiProviderConfig.tenant_id == user.tenant_id)
        .order_by(AiProviderConfig.created_at.desc())
        .limit(100)
    ).all()
    items = [_provider_payload(item) for item in rows]
    return {"items": items, "count": len(items)}


@router.post("/providers", status_code=status.HTTP_201_CREATED)
def create_provider(
    payload: ProviderCreate,
    user: User = Depends(require_permission("ai:manage")),
    session: Session = Depends(get_session),
) -> dict:
    try:
        validated_url = validate_ai_base_url(payload.provider_kind, payload.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.allow_external_actions:
        raise HTTPException(
            status_code=422,
            detail="External autonomous actions remain blocked by platform policy.",
        )
    item = AiProviderConfig(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        name=payload.name.strip(),
        provider_kind=payload.provider_kind,
        base_url=validated_url,
        model_name=payload.model_name.strip(),
        allow_external_actions=False,
        require_human_approval=payload.require_human_approval,
        created_by=user.id,
    )
    session.add(item)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="ai.provider.create",
        resource_type="ai_provider_config",
        resource_id=item.id,
        metadata={"provider_kind": item.provider_kind},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="AI provider with this name already exists.") from exc
    session.refresh(item)
    return _provider_payload(item)


@router.patch("/providers/{provider_id}")
def update_provider(
    provider_id: str,
    payload: ProviderUpdate,
    user: User = Depends(require_permission("ai:manage")),
    session: Session = Depends(get_session),
) -> dict:
    item = session.scalar(
        select(AiProviderConfig).where(
            AiProviderConfig.id == provider_id, AiProviderConfig.tenant_id == user.tenant_id
        )
    )
    if item is None:
        raise ResourceNotFound("AI provider")
    next_kind = payload.provider_kind if payload.provider_kind is not None else item.provider_kind
    next_url = payload.base_url if payload.base_url is not None else item.base_url
    try:
        validated_url = validate_ai_base_url(next_kind, next_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item.provider_kind = next_kind
    item.base_url = validated_url
    if payload.model_name is not None:
        item.model_name = payload.model_name.strip()
    if payload.require_human_approval is not None:
        item.require_human_approval = payload.require_human_approval
    if payload.is_active is not None:
        item.is_active = payload.is_active
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="ai.provider.update",
        resource_type="ai_provider_config",
        resource_id=item.id,
        metadata={"provider_kind": item.provider_kind, "is_active": item.is_active},
    )
    session.commit()
    session.refresh(item)
    return _provider_payload(item)


@router.get("/runs")
def list_agent_runs(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("ai:read", "ai:invoke", "ai:manage")),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(AiAgentRun)
        .where(AiAgentRun.tenant_id == user.tenant_id)
        .order_by(AiAgentRun.created_at.desc(), AiAgentRun.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [_run_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/runs", status_code=status.HTTP_202_ACCEPTED)
def create_agent_run(
    payload: AgentRunCreate,
    user: User = Depends(require_permission("ai:invoke")),
    session: Session = Depends(get_session),
) -> dict:
    provider = session.scalar(
        select(AiProviderConfig).where(
            AiProviderConfig.id == payload.provider_id,
            AiProviderConfig.tenant_id == user.tenant_id,
            AiProviderConfig.is_active.is_(True),
        )
    )
    if provider is None:
        raise ResourceNotFound("AI provider")
    try:
        sanitized_prompt = sanitize_untrusted_prompt(payload.prompt_summary)
    except PromptSecurityError as exc:
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="ai.run.blocked_input",
            resource_type="ai_provider_config",
            resource_id=provider.id,
            metadata={"category": exc.category, "task_type": payload.task_type},
        )
        session.commit()
        raise HTTPException(
            status_code=422,
            detail={"code": "AI_PROMPT_REJECTED", "message": str(exc)},
        ) from exc
    run_id = str(uuid4())
    approval_id = None
    run_status = "queued"
    if provider.require_human_approval:
        approval = ApprovalRequest(
            id=str(uuid4()),
            tenant_id=user.tenant_id,
            resource_type="ai.agent_run",
            resource_id=run_id,
            title=f"Approve AI {payload.task_type} request",
            requested_by=user.id,
        )
        session.add(approval)
        session.flush()
        approval_id = approval.id
        run_status = "pending_approval"

    run = AiAgentRun(
        id=run_id,
        tenant_id=user.tenant_id,
        provider_id=provider.id,
        requested_by=user.id,
        task_type=payload.task_type,
        prompt_summary=sanitized_prompt,
        status=run_status,
        approval_request_id=approval_id,
    )
    session.add(run)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="ai.run.create",
        resource_type="ai_agent_run",
        resource_id=run.id,
        metadata={"provider_id": provider.id, "task_type": run.task_type, "status": run_status},
    )
    session.commit()
    session.refresh(run)
    return _run_payload(run)


@router.post("/runs/{run_id}/execute")
def execute_agent_run(
    run_id: str,
    user: User = Depends(require_permission("ai:invoke")),
    session: Session = Depends(get_session),
) -> dict:
    run = session.scalar(
        select(AiAgentRun).where(AiAgentRun.id == run_id, AiAgentRun.tenant_id == user.tenant_id)
    )
    if run is None:
        raise ResourceNotFound("AI agent run")
    if run.status in {"completed", "rejected"}:
        return _run_payload(run)
    if run.approval_request_id is not None:
        approval = session.get(ApprovalRequest, run.approval_request_id)
        if approval is None or approval.tenant_id != user.tenant_id or approval.resource_id != run.id:
            raise HTTPException(status_code=409, detail="Linked approval record is missing.")
        if approval.status == "pending":
            raise HTTPException(status_code=409, detail="Human approval is still pending.")
        if approval.status == "rejected":
            run.status = "rejected"
            run.finished_at = utc_now()
            session.commit()
            session.refresh(run)
            return _run_payload(run)
        if approval.status != "approved":
            raise HTTPException(status_code=409, detail="Human approval is required before execution.")
    provider = session.scalar(
        select(AiProviderConfig).where(
            AiProviderConfig.id == run.provider_id,
            AiProviderConfig.tenant_id == user.tenant_id,
            AiProviderConfig.is_active.is_(True),
        )
    )
    if provider is None:
        raise HTTPException(status_code=503, detail="Configured AI provider is unavailable.")
    if provider.require_human_approval and run.approval_request_id is None:
        raise HTTPException(
            status_code=409,
            detail="Human approval policy is enabled for this provider; re-submit the run.",
        )
    try:
        output = invoke_local_model(
            provider_kind=provider.provider_kind,
            base_url=provider.base_url,
            model_name=provider.model_name,
            task_type=run.task_type,
            prompt_summary=run.prompt_summary,
        )
    except PromptSecurityError as exc:
        run.status = "failed"
        run.error_message = "Prompt rejected by AI security policy."
        run.finished_at = utc_now()
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="ai.run.blocked_input",
            resource_type="ai_agent_run",
            resource_id=run.id,
            metadata={"category": exc.category},
        )
        session.commit()
        raise HTTPException(
            status_code=422,
            detail={"code": "AI_PROMPT_REJECTED", "message": "Prompt rejected by AI security policy."},
        ) from exc
    except AiProviderError as exc:
        run.status = "failed"
        run.error_message = "Configured AI provider is unavailable."
        run.finished_at = utc_now()
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="ai.run.failed",
            resource_type="ai_agent_run",
            resource_id=run.id,
            metadata={"error_type": type(exc).__name__},
        )
        session.commit()
        raise HTTPException(
            status_code=503,
            detail={"code": "AI_PROVIDER_UNAVAILABLE", "message": "Configured AI provider is unavailable."},
        ) from exc

    run.status = "completed"
    run.output_json = output
    run.error_message = ""
    run.finished_at = utc_now()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="ai.run.completed",
        resource_type="ai_agent_run",
        resource_id=run.id,
        metadata={"provider_id": provider.id},
    )
    session.commit()
    session.refresh(run)
    return _run_payload(run)
