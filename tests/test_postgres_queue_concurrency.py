"""Queue concurrency tests using an explicitly configured disposable PostgreSQL database.

Calls the queue route function with real independent SQLAlchemy sessions.
Authentication and HTTP authorization are covered by the existing API tests.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.api.automation_routes import WorkflowRunCreate, enqueue_workflow_run
from universal_os.models import AuditEvent, Tenant, User, WorkflowDefinition, WorkflowRun, WorkflowRunApproval


@pytest.fixture
def queue_db():
    url = os.environ.get("UNIVERSAL_OS_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("disposable PostgreSQL test database not configured")
    parsed = make_url(url)
    if (
        parsed.get_backend_name() != "postgresql"
        or parsed.database != "uos_integration_test"
        or parsed.host not in {"localhost", "127.0.0.1", "::1"}
    ):
        pytest.fail("Use only a local disposable PostgreSQL database named uos_integration_test")

    engine = create_engine(url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    tenant_ids = []
    records = []
    definition = {
        "nodes": [
            {"id": "start", "type": "trigger.manual", "config": {}},
            {"id": "approval", "type": "approval.request", "config": {"required": True}},
        ],
        "edges": [{"from": "start", "to": "approval"}],
    }
    try:
        with factory.begin() as session:
            for _ in range(2):
                tag = uuid4().hex
                tenant = Tenant(name="Queue integration test", slug=f"queue-test-{tag}")
                session.add(tenant)
                session.flush()
                tenant_ids.append(tenant.id)
                user = User(
                    tenant_id=tenant.id,
                    email=f"{tag}@example.invalid",
                    display_name="Synthetic queue test user",
                    password_hash="non-authentication-fixture",
                )
                session.add(user)
                session.flush()
                workflows = []
                for i in range(2):
                    flow = WorkflowDefinition(
                        tenant_id=tenant.id,
                        name=f"Synthetic flow {i}",
                        definition=definition,
                        status="active",
                        version=1,
                        created_by=user.id,
                    )
                    session.add(flow)
                    session.flush()
                    workflows.append(flow.id)
                records.append((tenant.id, user.id, workflows))
        yield factory, records
    finally:
        if tenant_ids:
            with factory.begin() as session:
                for model in (AuditEvent, WorkflowRunApproval, WorkflowRun, WorkflowDefinition, User):
                    session.execute(delete(model).where(model.tenant_id.in_(tenant_ids)))
                session.execute(delete(Tenant).where(Tenant.id.in_(tenant_ids)))
        engine.dispose()


def _parallel_enqueue(factory, requests, key):
    gate = Barrier(len(requests), timeout=15)

    def invoke(pair):
        user_id, workflow_id = pair
        with factory() as session:
            user = session.get(User, user_id)
            assert user is not None
            gate.wait()
            try:
                result = enqueue_workflow_run(
                    workflow_id,
                    WorkflowRunCreate(input={"fixture": True}, idempotency_key=key),
                    user=user,
                    session=session,
                )
                return 202, result["id"]
            except HTTPException as exc:
                return exc.status_code, exc.detail["code"]

    with ThreadPoolExecutor(max_workers=len(requests)) as executor:
        futures = [executor.submit(invoke, pair) for pair in requests]
        return [future.result(timeout=30) for future in futures]


def _count(factory, tenant, key):
    with factory() as session:
        return session.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(WorkflowRun.tenant_id == tenant, WorkflowRun.idempotency_key == key)
        )


def test_same_tenant_same_key_converges_to_one_run(queue_db):
    factory, records = queue_db
    tenant, user, flows = records[0]
    key = f"queue-{uuid4().hex}"
    results = _parallel_enqueue(factory, [(user, flows[0]), (user, flows[0])], key)
    assert [status for status, _ in results] == [202, 202]
    assert results[0][1] == results[1][1]
    assert _count(factory, tenant, key) == 1


def test_same_key_different_workflows_rejects_conflicting_request(queue_db):
    factory, records = queue_db
    tenant, user, flows = records[0]
    key = f"queue-{uuid4().hex}"
    results = _parallel_enqueue(factory, [(user, flows[0]), (user, flows[1])], key)
    assert sorted(status for status, _ in results) == [202, 409]
    assert (409, "IDEMPOTENCY_KEY_REUSED") in results
    assert _count(factory, tenant, key) == 1


def test_same_key_different_tenants_is_independent(queue_db):
    factory, records = queue_db
    tenant_a, user_a, flows_a = records[0]
    tenant_b, user_b, flows_b = records[1]
    key = f"queue-{uuid4().hex}"
    results = _parallel_enqueue(factory, [(user_a, flows_a[0]), (user_b, flows_b[0])], key)
    assert [status for status, _ in results] == [202, 202]
    assert results[0][1] != results[1][1]
    assert _count(factory, tenant_a, key) == _count(factory, tenant_b, key) == 1
