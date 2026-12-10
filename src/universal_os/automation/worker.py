"""Opt-in PostgreSQL worker for transactional local workflow actions only."""
import logging
import time
from graphlib import TopologicalSorter

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from universal_os.automation.validator import validate_workflow
from universal_os.db import get_session_factory
from universal_os.models import (
    RevokedAccessToken, Tenant, User, WorkflowDefinition, WorkflowRun,
    WorkspaceProject, WorkspaceTask, utc_now,
)

log = logging.getLogger(__name__)
LOCAL_TYPES = {"trigger.manual", "task.create"}


class RunRejected(ValueError):
    pass


def permitted(user, permission):
    return user.is_superuser or any(
        p.key in {"*", permission}
        for role in user.roles if role.tenant_id == user.tenant_id
        for p in role.permissions
    )


def execute_local(session: Session, run: WorkflowRun) -> dict:
    validate_workflow(run.definition_snapshot)
    nodes = {n["id"]: n for n in run.definition_snapshot["nodes"]}
    if any(n["type"] not in LOCAL_TYPES for n in nodes.values()):
        raise RunRejected("External or approval nodes are not supported by this worker.")
    user = session.scalar(select(User).where(User.id == run.created_by,
        User.tenant_id == run.tenant_id, User.is_active.is_(True)))
    tenant = session.get(Tenant, run.tenant_id)
    workflow = session.scalar(select(WorkflowDefinition).where(
        WorkflowDefinition.id == run.workflow_id,
        WorkflowDefinition.tenant_id == run.tenant_id,
        WorkflowDefinition.status == "active",
        WorkflowDefinition.version == run.workflow_version))
    if user is None or tenant is None or not tenant.is_active or workflow is None:
        raise RunRejected("Inactive workflow, tenant or actor.")
    if not permitted(user, "workflows:execute"):
        raise RunRejected("Workflow execution permission denied.")
    graph = {key: set() for key in nodes}
    for edge in run.definition_snapshot.get("edges", []):
        graph[edge["to"]].add(edge["from"])
    roots = [key for key, dependencies in graph.items() if not dependencies]
    if len(roots) != 1 or nodes[roots[0]]["type"] != "trigger.manual":
        raise RunRejected("A single manual trigger root is required.")
    if sum(n["type"] == "trigger.manual" for n in nodes.values()) != 1:
        raise RunRejected("Exactly one manual trigger is required.")
    results = {}
    for key in TopologicalSorter(graph).static_order():
        node = nodes[key]
        if node["type"] == "trigger.manual":
            results[key] = {"status": "ok"}
            continue
        if not permitted(user, "projects:manage"):
            raise RunRejected("Task creation permission denied.")
        config = node.get("config", {})
        project_id, title = config.get("project_id"), config.get("title")
        if not isinstance(project_id, str) or not isinstance(title, str) or not 2 <= len(title.strip()) <= 240:
            raise RunRejected("Invalid task configuration.")
        project = session.scalar(select(WorkspaceProject).where(
            WorkspaceProject.id == project_id, WorkspaceProject.tenant_id == run.tenant_id,
            WorkspaceProject.status == "active"))
        if project is None:
            raise RunRejected("Project unavailable.")
        task = WorkspaceTask(tenant_id=run.tenant_id, project_id=project.id,
            title=title.strip(), created_by=user.id)
        session.add(task)
        session.flush()
        results[key] = {"task_id": task.id}
    return results


def process_one(session: Session) -> bool:
    if session.get_bind().dialect.name != "postgresql":
        raise RuntimeError("Concurrent worker requires PostgreSQL.")
    with session.begin():
        run = session.scalar(select(WorkflowRun).where(WorkflowRun.status == "queued")
            .order_by(WorkflowRun.created_at, WorkflowRun.id)
            .with_for_update(skip_locked=True).limit(1))
        if run is None:
            return False
        run.started_at = utc_now()
        try:
            with session.begin_nested():
                result = execute_local(session, run)
        except ValueError:
            run.status = "failed"
            run.error_message = "Workflow rejected by local execution policy."
        else:
            run.status = "succeeded"
            run.result_data = result
        run.finished_at = utc_now()
    return True


def main():
    factory = get_session_factory()
    while True:
        try:
            with factory() as session:
                with session.begin():
                    session.execute(delete(RevokedAccessToken).where(
                        RevokedAccessToken.expires_at < utc_now()))
                processed = process_one(session)
            if not processed:
                time.sleep(2)
        except Exception:
            log.error("Worker transaction failed; no external action was attempted.")
            time.sleep(10)


if __name__ == "__main__":
    main()
