"""Tenant-isolated project and work-item APIs."""
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, has_any_permission, require_any_permission, require_permission
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import AccessDenied
from universal_os.db import get_session
from universal_os.models import User, WorkspaceProject, WorkspaceTask

router = APIRouter(prefix="/workspace", tags=["workspace"])


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: str | None = Field(default=None, pattern="^(active|on_hold|archived)$")


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    description: str = Field(default="", max_length=8000)
    priority: str = Field(default="normal", pattern="^(low|normal|high|critical)$")
    due_at: datetime | None = None
    assigned_to: str | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=8000)
    status: str | None = Field(default=None, pattern="^(open|in_progress|blocked|done|cancelled)$")
    priority: str | None = Field(default=None, pattern="^(low|normal|high|critical)$")
    due_at: datetime | None = None
    assigned_to: str | None = None


def project_payload(project: WorkspaceProject) -> dict:
    return {
        "id": project.id, "name": project.name, "description": project.description,
        "status": project.status, "created_by": project.created_by,
        "created_at": project.created_at.isoformat(), "updated_at": project.updated_at.isoformat(),
    }


def task_payload(task: WorkspaceTask) -> dict:
    return {
        "id": task.id, "project_id": task.project_id, "title": task.title,
        "description": task.description, "status": task.status, "priority": task.priority,
        "due_at": task.due_at.isoformat() if task.due_at else None,
        "assigned_to": task.assigned_to, "created_by": task.created_by,
        "created_at": task.created_at.isoformat(), "updated_at": task.updated_at.isoformat(),
    }


def get_tenant_project(project_id: str, tenant_id: str, session: Session) -> WorkspaceProject:
    project = session.scalar(select(WorkspaceProject).where(
        WorkspaceProject.id == project_id, WorkspaceProject.tenant_id == tenant_id
    ))
    if project is None:
        raise HTTPException(status_code=404, detail={"code": "PROJECT_NOT_FOUND", "message": "Project was not found."})
    return project


@router.get("/projects")
def list_projects(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|on_hold|archived)$"),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("projects:read", "projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(WorkspaceProject).where(WorkspaceProject.tenant_id == user.tenant_id)
    if status_filter:
        query = query.where(WorkspaceProject.status == status_filter)
    if q and q.strip():
        query = query.where(WorkspaceProject.name.ilike(f"%{q.strip()}%"))
    rows = session.scalars(
        query.order_by(WorkspaceProject.created_at.desc(), WorkspaceProject.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [project_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    project = WorkspaceProject(
        id=str(uuid4()), tenant_id=user.tenant_id, name=payload.name.strip(),
        description=payload.description, created_by=user.id,
    )
    session.add(project)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="workspace.project.create",
        resource_type="workspace_project",
        resource_id=project.id,
    )
    session.commit()
    session.refresh(project)
    return project_payload(project)


@router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    project = get_tenant_project(project_id, user.tenant_id, session)
    if not has_any_permission(user, "projects:read", "projects:manage"):
        raise AccessDenied()
    return project_payload(project)


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    project = get_tenant_project(project_id, user.tenant_id, session)
    values = payload.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in values.items():
        setattr(project, field, value.strip() if field == "name" and value else value)
    if values:
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="workspace.project.update",
            resource_type="workspace_project",
            resource_id=project.id,
            metadata={"fields": sorted(values)},
        )
    session.commit()
    session.refresh(project)
    return project_payload(project)


@router.post("/projects/{project_id}/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    project_id: str,
    payload: TaskCreate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    get_tenant_project(project_id, user.tenant_id, session)
    if payload.assigned_to:
        assignee = session.scalar(select(User).where(
            User.id == payload.assigned_to,
            User.tenant_id == user.tenant_id,
            User.is_active.is_(True),
        ))
        if assignee is None:
            raise HTTPException(status_code=422, detail={"code": "INVALID_ASSIGNEE", "message": "Assignee must be an active user in this organization."})
    task = WorkspaceTask(
        id=str(uuid4()), tenant_id=user.tenant_id, project_id=project_id,
        title=payload.title.strip(), description=payload.description,
        priority=payload.priority, due_at=payload.due_at,
        assigned_to=payload.assigned_to, created_by=user.id,
    )
    session.add(task)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="workspace.task.create",
        resource_type="workspace_task",
        resource_id=task.id,
        metadata={"project_id": project_id},
    )
    session.commit()
    session.refresh(task)
    return task_payload(task)


@router.get("/projects/{project_id}/tasks")
def list_tasks(
    project_id: str,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(open|in_progress|blocked|done|cancelled)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("projects:read", "projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    get_tenant_project(project_id, user.tenant_id, session)
    query = select(WorkspaceTask).where(
        WorkspaceTask.tenant_id == user.tenant_id,
        WorkspaceTask.project_id == project_id,
    )
    if status_filter:
        query = query.where(WorkspaceTask.status == status_filter)
    rows = session.scalars(
        query.order_by(WorkspaceTask.created_at.desc(), WorkspaceTask.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [task_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: str,
    payload: TaskUpdate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    task = session.scalar(select(WorkspaceTask).where(
        WorkspaceTask.id == task_id, WorkspaceTask.tenant_id == user.tenant_id
    ))
    if task is None:
        raise HTTPException(status_code=404, detail={"code": "TASK_NOT_FOUND", "message": "Task was not found."})
    values = payload.model_dump(exclude_unset=True, exclude_none=True)
    if values.get("assigned_to"):
        assignee = session.scalar(select(User).where(
            User.id == values["assigned_to"], User.tenant_id == user.tenant_id, User.is_active.is_(True)
        ))
        if assignee is None:
            raise HTTPException(status_code=422, detail={"code": "INVALID_ASSIGNEE", "message": "Assignee must be an active user in this organization."})
    for field, value in values.items():
        setattr(task, field, value.strip() if field == "title" and value else value)
    if values:
        write_audit_event(
            session,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="workspace.task.update",
            resource_type="workspace_task",
            resource_id=task.id,
            metadata={"fields": sorted(values)},
        )
    session.commit()
    session.refresh(task)
    return task_payload(task)
