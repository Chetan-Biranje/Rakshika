"""Opt-in PostgreSQL worker for transactional workflow actions and approval gates."""
from graphlib import TopologicalSorter
import logging
import time
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.automation.integration_events import EVENT_DEPARTMENTS, enqueue_notification
from universal_os.automation.validator import validate_workflow
from universal_os.catalog.department_work import department_access
from universal_os.core.audit import write_audit_event
from universal_os.db import get_session_factory
from universal_os.identity_sessions import cleanup_expired_auth_records
from universal_os.models import (
    ApprovalRequest, Tenant, User, WorkflowDefinition, WorkflowRun, WorkflowRunApproval,
    WorkspaceProject, WorkspaceTask, utc_now,
)

log = logging.getLogger(__name__)
LOCAL_TYPES = {"trigger.manual", "task.create", "approval.request", "notification.enqueue"}


class RunRejected(ValueError):
    pass


def permitted(user, permission):
    return user.is_superuser or any(
        p.key in {"*", permission}
        for role in user.roles if role.tenant_id == user.tenant_id
        for p in role.permissions
    )


def execute_local(session: Session, run: WorkflowRun, *, resumed_approval_id: str | None = None) -> dict:
    validate_workflow(run.definition_snapshot)
    nodes = {n["id"]: n for n in run.definition_snapshot["nodes"]}
    if any(n["type"] not in LOCAL_TYPES for n in nodes.values()):
        raise RunRejected("External webhook nodes are not supported by this worker.")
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

    results: dict = dict(run.result_data or {})
    existing_approvals = {
        row.node_id: row
        for row in session.scalars(
            select(WorkflowRunApproval).where(
                WorkflowRunApproval.tenant_id == run.tenant_id,
                WorkflowRunApproval.run_id == run.id,
            )
        ).all()
    }

    for key in TopologicalSorter(graph).static_order():
        if key in results and results[key].get("status") in {"ok", "approved"} or (
            key in results and ("task_id" in results[key] or "enqueued_action" in results[key])
        ):
            continue
        node = nodes[key]
        node_type = node["type"]
        config = node.get("config", {})
        if node_type == "trigger.manual":
            results[key] = {"status": "ok"}
        elif node_type == "task.create":
            if not permitted(user, "projects:manage"):
                raise RunRejected("Task creation permission denied.")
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
        elif node_type == "notification.enqueue":
            action = config.get("action")
            if not isinstance(action, str) or action not in EVENT_DEPARTMENTS:
                raise RunRejected("Notification action is not allowlisted.")
            if not all(department_access(user, dept)["read"] for dept in EVENT_DEPARTMENTS[action]):
                raise RunRejected("Department read permission denied for notification.")
            enqueue_notification(session, user, action)
            results[key] = {"enqueued_action": action}
        elif node_type == "approval.request":
            link = existing_approvals.get(key)
            if link is not None:
                approval = session.get(ApprovalRequest, link.approval_id)
                if approval is None:
                    raise RunRejected("Linked approval record missing.")
                if approval.status == "approved":
                    results[key] = {"status": "approved", "approval_id": approval.id}
                    continue
                if approval.status == "rejected":
                    raise RunRejected("Workflow approval rejected.")
                run.status = "waiting_approval"
                run.result_data = results
                return results
            if not permitted(user, "approvals:create"):
                raise RunRejected("Approval creation permission denied.")
            title = config.get("title") or f"Workflow approval ({key})"
            if not isinstance(title, str) or not 2 <= len(title.strip()) <= 240:
                raise RunRejected("Invalid approval title.")
            approval = ApprovalRequest(
                id=str(uuid4()),
                tenant_id=run.tenant_id,
                resource_type="workflow_run",
                resource_id=run.id,
                title=title.strip(),
                requested_by=user.id,
            )
            session.add(approval)
            session.flush()
            link = WorkflowRunApproval(
                id=str(uuid4()),
                tenant_id=run.tenant_id,
                run_id=run.id,
                node_id=key,
                approval_id=approval.id,
            )
            session.add(link)
            write_audit_event(
                session,
                tenant_id=run.tenant_id,
                actor_user_id=user.id,
                action="automation.run.waiting_approval",
                resource_type="workflow_run",
                resource_id=run.id,
                metadata={"node_id": key, "approval_id": approval.id},
            )
            results[key] = {"status": "waiting_approval", "approval_id": approval.id}
            run.status = "waiting_approval"
            run.result_data = results
            return results
    run.status = "succeeded"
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
            run.finished_at = utc_now()
        else:
            run.result_data = result
            if run.status != "waiting_approval":
                run.status = "succeeded"
                run.finished_at = utc_now()
    return True


def main():
    factory = get_session_factory()
    while True:
        try:
            with factory() as session:
                with session.begin():
                    cleanup_expired_auth_records(session)
                processed = process_one(session)
            if not processed:
                time.sleep(2)
        except Exception:
            log.error("Worker transaction failed; no external action was attempted.")
            time.sleep(10)


if __name__ == "__main__":
    main()
