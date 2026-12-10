"""Tenant-isolated project and work-item APIs."""
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.db import get_session
from universal_os.models import Customer, User, WorkspaceProject, WorkspaceTask

router = APIRouter(prefix="/workspace", tags=["workspace"])


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    customer_id: str | None = Field(default=None, min_length=1, max_length=36)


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
        "customer_id": project.customer_id, "status": project.status, "created_by": project.created_by,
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
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    query = select(WorkspaceProject).where(WorkspaceProject.tenant_id == user.tenant_id)
    if status_filter:
        query = query.where(WorkspaceProject.status == status_filter)
    projects = session.scalars(query.order_by(WorkspaceProject.created_at.desc())).all()
    return {"items": [project_payload(item) for item in projects], "count": len(projects)}


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    if payload.customer_id is not None and session.scalar(select(Customer.id).where(
        Customer.id == payload.customer_id, Customer.tenant_id == user.tenant_id
    )) is None:
        raise HTTPException(status_code=422, detail={"code": "INVALID_CUSTOMER", "message": "Select a customer from this organization."})
    project = WorkspaceProject(
        id=str(uuid4()), tenant_id=user.tenant_id, name=payload.name.strip(),
        description=payload.description, customer_id=payload.customer_id, created_by=user.id,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project_payload(project)


@router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    return project_payload(get_tenant_project(project_id, user.tenant_id, session))


@router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(require_permission("projects:manage")),
    session: Session = Depends(get_session),
) -> dict:
    project = get_tenant_project(project_id, user.tenant_id, session)
    for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(project, field, value.strip() if field == "name" and value else value)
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
    session.commit()
    session.refresh(task)
    return task_payload(task)


@router.get("/projects/{project_id}/tasks")
def list_tasks(
    project_id: str,
    status_filter: str | None = Query(default=None, alias="status", pattern="^(open|in_progress|blocked|done|cancelled)$"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    get_tenant_project(project_id, user.tenant_id, session)
    query = select(WorkspaceTask).where(
        WorkspaceTask.tenant_id == user.tenant_id,
        WorkspaceTask.project_id == project_id,
    )
    if status_filter:
        query = query.where(WorkspaceTask.status == status_filter)
    tasks = session.scalars(query.order_by(WorkspaceTask.created_at.desc())).all()
    return {"items": [task_payload(item) for item in tasks], "count": len(tasks)}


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
    session.commit()
    session.refresh(task)
    return task_payload(task)
