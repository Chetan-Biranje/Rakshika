"""Worker integration tests run only against a disposable CI PostgreSQL database."""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.automation.worker import process_one
from universal_os.models import (
    AuditEvent,
    Tenant,
    User,
    WorkflowDefinition,
    WorkflowRun,
    WorkflowRunApproval,
    WorkspaceProject,
    WorkspaceTask,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("UNIVERSAL_OS_TEST_POSTGRES_URL"), reason="Dedicated PostgreSQL integration database required")


def test_worker_claim_is_atomic_and_foreign_project_rejected():
    url = os.environ["UNIVERSAL_OS_TEST_POSTGRES_URL"]
    parsed = make_url(url)
    if (parsed.get_backend_name() != "postgresql"
            or parsed.database != "uos_integration_test"
            or parsed.host not in {"localhost", "127.0.0.1", "::1"}):
        pytest.fail("Use only a local disposable PostgreSQL database named uos_integration_test")
    engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_ids = []
    try:
        with factory.begin() as session:
            suffix = uuid4().hex
            tenant = Tenant(name="Worker tenant", slug=f"worker-{suffix}")
            other = Tenant(name="Other tenant", slug=f"other-{suffix}")
            session.add_all([tenant, other])
            session.flush()
            tenant_ids.extend([tenant.id, other.id])
            user = User(tenant_id=tenant.id, email="worker@example.test",
                password_hash="not-a-login-fixture", display_name="Worker", is_superuser=True)
            foreign = User(tenant_id=other.id, email="other@example.test",
                password_hash="not-a-login-fixture", display_name="Other", is_superuser=True)
            session.add_all([user, foreign])
            session.flush()
            project = WorkspaceProject(tenant_id=tenant.id, name="Local project", created_by=user.id)
            foreign_project = WorkspaceProject(tenant_id=other.id, name="Foreign project", created_by=foreign.id)
            session.add_all([project, foreign_project])
            session.flush()
            ids = []
            for target in (project.id, foreign_project.id):
                definition = {"nodes": [{"id": "start", "type": "trigger.manual"},
                    {"id": "task", "type": "task.create", "config": {"project_id": target, "title": "Test task"}}],
                    "edges": [{"from": "start", "to": "task"}]}
                workflow = WorkflowDefinition(tenant_id=tenant.id, name="Test", definition=definition,
                    created_by=user.id, status="active")
                session.add(workflow)
                session.flush()
                run = WorkflowRun(tenant_id=tenant.id, workflow_id=workflow.id, workflow_version=workflow.version,
                    definition_snapshot=definition, input_data={}, idempotency_key=uuid4().hex,
                    created_by=user.id)
                session.add(run)
                session.flush()
                ids.append(run.id)
            rollback_definition = {
                "nodes": [
                    {"id": "start", "type": "trigger.manual"},
                    {"id": "local", "type": "task.create",
                     "config": {"project_id": project.id, "title": "Must roll back"}},
                    {"id": "foreign", "type": "task.create",
                     "config": {"project_id": foreign_project.id, "title": "Must not execute"}},
                ],
                "edges": [{"from": "start", "to": "local"}, {"from": "local", "to": "foreign"}],
            }
            flow = WorkflowDefinition(tenant_id=tenant.id, name="Rollback test",
                definition=rollback_definition, created_by=user.id, status="active")
            session.add(flow)
            session.flush()
            rollback_run = WorkflowRun(tenant_id=tenant.id, workflow_id=flow.id,
                workflow_version=flow.version, definition_snapshot=rollback_definition,
                input_data={}, idempotency_key=uuid4().hex, created_by=user.id)
            session.add(rollback_run)
            session.flush()
            ids.append(rollback_run.id)
            tenant_id = tenant.id
            project_id = project.id
        def consume(_):
            with factory() as session:
                return process_one(session)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(consume, range(4)))
        with factory() as session:
            assert session.get(WorkflowRun, ids[0]).status == "succeeded"
            assert session.get(WorkflowRun, ids[1]).status == "failed"
            assert session.get(WorkflowRun, ids[2]).status == "failed"
            tasks = session.scalars(select(WorkspaceTask).where(WorkspaceTask.tenant_id == tenant_id)).all()
            assert len(tasks) == 1
            assert tasks[0].project_id == project_id
    finally:
        try:
            if tenant_ids:
                with factory.begin() as session:
                    for model in (
                        AuditEvent,
                        WorkflowRunApproval,
                        WorkflowRun,
                        WorkflowDefinition,
                        WorkspaceTask,
                        WorkspaceProject,
                        User,
                    ):
                        session.execute(delete(model).where(model.tenant_id.in_(tenant_ids)))
                    session.execute(delete(Tenant).where(Tenant.id.in_(tenant_ids)))
        finally:
            engine.dispose()
