from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.automation.validator import WorkflowValidationError, validate_workflow
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


def valid_definition():
    return {
        "nodes": [
            {"id": "start", "type": "trigger.manual", "config": {}},
            {"id": "approval", "type": "approval.request", "config": {"required": True}},
        ],
        "edges": [{"from": "start", "to": "approval"}],
    }


def build_automation_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    with factory.begin() as session:
        tenant_a = Tenant(name="Automation A", slug="automation-a")
        tenant_b = Tenant(name="Automation B", slug="automation-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        permissions = [
            Permission(key=key, description=key)
            for key in ("*", "workflows:manage", "workflows:execute")
        ]
        session.add_all(permissions)
        session.flush()
        role_a = Role(tenant_id=tenant_a.id, name="Automation Admin")
        role_a.permissions.extend(permissions)
        role_b = Role(tenant_id=tenant_b.id, name="Automation Admin")
        role_b.permissions.extend(permissions)
        admin_a = User(tenant_id=tenant_a.id, email="admin@automation-a.test", password_hash=hash_password("long-test-password"), display_name="Admin A")
        admin_a.roles.append(role_a)
        admin_b = User(tenant_id=tenant_b.id, email="admin@automation-b.test", password_hash=hash_password("long-test-password"), display_name="Admin B")
        admin_b.roles.append(role_b)
        session.add_all([admin_a, admin_b])
        session.flush()
        token_a = create_access_token(user_id=admin_a.id, tenant_id=tenant_a.id)
        token_b = create_access_token(user_id=admin_b.id, tenant_id=tenant_b.id)
    return TestClient(app), token_a, token_b


def test_workflow_validator_accepts_valid_dag():
    result = validate_workflow(valid_definition())
    assert result["valid"] is True
    assert result["node_count"] == 2
    assert result["execution_mode"] == "queued_data_only"


def test_workflow_validator_rejects_cycles():
    definition = {
        "nodes": [
            {"id": "a", "type": "trigger.manual"},
            {"id": "b", "type": "task.create"},
        ],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
    }
    try:
        validate_workflow(definition)
    except WorkflowValidationError as exc:
        assert "acyclic" in exc.errors[0]
    else:
        raise AssertionError("Cyclic workflow should be rejected")


def test_workflow_validator_rejects_unknown_node_type():
    definition = {"nodes": [{"id": "a", "type": "python.execute"}], "edges": []}
    try:
        validate_workflow(definition)
    except WorkflowValidationError as exc:
        assert "not supported" in exc.errors[0]
    else:
        raise AssertionError("Unknown executable node type should be rejected")


def test_workflow_activation_and_idempotent_run_queue():
    client, token_a, _ = build_automation_client()
    headers = {"Authorization": f"Bearer {token_a}"}
    created = client.post("/api/v1/automation/workflows", headers=headers, json={"name": "Approval flow", "definition": valid_definition()})
    assert created.status_code == 201
    workflow_id = created.json()["id"]
    activated = client.post(f"/api/v1/automation/workflows/{workflow_id}/activate", headers=headers)
    assert activated.status_code == 200
    assert activated.json()["status"] == "active"
    payload = {"input": {"record_id": "REQ-10"}, "idempotency_key": "approval-flow-req-10"}
    first = client.post(f"/api/v1/automation/workflows/{workflow_id}/runs", headers=headers, json=payload)
    second = client.post(f"/api/v1/automation/workflows/{workflow_id}/runs", headers=headers, json=payload)
    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["status"] == "queued"
    assert client.get("/api/v1/automation/runs", headers=headers).json()["count"] == 1


def test_workflow_cannot_be_activated_with_cycle():
    client, token_a, _ = build_automation_client()
    headers = {"Authorization": f"Bearer {token_a}"}
    invalid = {"nodes": [{"id": "a", "type": "trigger.manual"}, {"id": "b", "type": "task.create"}], "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}]}
    created = client.post("/api/v1/automation/workflows", headers=headers, json={"name": "Invalid flow", "definition": invalid})
    response = client.post(f"/api/v1/automation/workflows/{created.json()['id']}/activate", headers=headers)
    assert response.status_code == 422


def test_workflow_reads_are_tenant_isolated():
    client, token_a, token_b = build_automation_client()
    created = client.post("/api/v1/automation/workflows", headers={"Authorization": f"Bearer {token_a}"}, json={"name": "Private flow", "definition": valid_definition()})
    workflow_id = created.json()["id"]
    response = client.get(f"/api/v1/automation/workflows/{workflow_id}", headers={"Authorization": f"Bearer {token_b}"})
    assert response.status_code == 404


def test_idempotency_key_cannot_be_reused_for_another_workflow():
    client, token_a, _ = build_automation_client()
    headers = {"Authorization": f"Bearer {token_a}"}
    ids = []
    for name in ("Flow one", "Flow two"):
        created = client.post("/api/v1/automation/workflows", headers=headers, json={"name": name, "definition": valid_definition()})
        workflow_id = created.json()["id"]
        client.post(f"/api/v1/automation/workflows/{workflow_id}/activate", headers=headers)
        ids.append(workflow_id)
    payload = {"input": {}, "idempotency_key": "shared-idempotency-key"}
    first = client.post(f"/api/v1/automation/workflows/{ids[0]}/runs", headers=headers, json=payload)
    conflict = client.post(f"/api/v1/automation/workflows/{ids[1]}/runs", headers=headers, json=payload)
    assert first.status_code == 202
    assert conflict.status_code == 409


def test_idempotency_rejects_different_input_and_definition_edit_requires_activation():
    client, token, _ = build_automation_client()
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/v1/automation/workflows", headers=headers,
        json={"name": "Example flow", "definition": valid_definition()})
    workflow_id = created.json()["id"]
    url = f"/api/v1/automation/workflows/{workflow_id}"
    assert client.post(f"{url}/activate", headers=headers).status_code == 200
    first = {"input": {"record": "one"}, "idempotency_key": "same-key-001"}
    assert client.post(f"{url}/runs", headers=headers, json=first).status_code == 202
    assert client.post(f"{url}/runs", headers=headers,
        json={**first, "input": {"record": "two"}}).status_code == 409
    changed = client.patch(url, headers=headers, json={"definition": valid_definition()})
    assert changed.status_code == 200
    assert changed.json()["status"] == "draft"
