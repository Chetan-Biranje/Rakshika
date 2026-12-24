"""Phase 2 platform completion tests: admin/RBAC, MFA, API keys, storage, automation, webhooks, AI."""
from hashlib import sha256
import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.config import get_settings
from universal_os.core.crypto import totp_code
from universal_os.core.rate_limit import SlidingWindowLimiter
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import (
    Base, IntegrationEvent, Permission, Role, Tenant, User,
)


def _setup_client(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path / "docs"))
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.state.rate_limiter = SlidingWindowLimiter(max_attempts=50, window_seconds=60)

    with factory.begin() as session:
        t_a = Tenant(name="Org A", slug="org-a")
        t_b = Tenant(name="Org B", slug="org-b")
        session.add_all([t_a, t_b])
        session.flush()
        perms = {
            k: Permission(key=k, description=k)
            for k in (
                "*",
                "projects:read",
                "projects:manage",
                "users:manage",
                "roles:manage",
                "audit:read",
                "documents:manage",
                "documents:read",
                "workflows:manage",
                "workflows:execute",
                "approvals:create",
                "approvals:manage",
                "integrations:events:consume",
                "integrations:webhooks:manage",
                "departments:D17:read",
                "departments:D17:manage",
                "fabrication:sites:all",
                "ai:manage",
                "ai:invoke",
            )
        }
        session.add_all(perms.values())
        session.flush()
        admin_role = Role(tenant_id=t_a.id, name="Tenant Admin")
        admin_role.permissions.append(perms["*"])
        limited_role = Role(tenant_id=t_a.id, name="Project Reader")
        limited_role.permissions.append(perms["projects:read"])
        foreign_role = Role(tenant_id=t_b.id, name="Tenant Admin B")
        foreign_role.permissions.append(perms["*"])
        session.add_all([admin_role, limited_role, foreign_role])

        pw = hash_password("correct-horse-battery")
        admin = User(tenant_id=t_a.id, email="admin@org-a.example.com", password_hash=pw, display_name="Admin A")
        admin.roles.append(admin_role)
        reader = User(tenant_id=t_a.id, email="reader@org-a.example.com", password_hash=pw, display_name="Reader A")
        reader.roles.append(limited_role)
        admin_b = User(tenant_id=t_b.id, email="admin@org-b.example.com", password_hash=pw, display_name="Admin B")
        admin_b.roles.append(foreign_role)
        session.add_all([admin, reader, admin_b])
        session.flush()
        tokens = {
            "admin": create_access_token(user_id=admin.id, tenant_id=t_a.id),
            "reader": create_access_token(user_id=reader.id, tenant_id=t_a.id),
            "admin_b": create_access_token(user_id=admin_b.id, tenant_id=t_b.id),
        }
        ids = {"t_a": t_a.id, "t_b": t_b.id, "admin": admin.id, "reader": reader.id}
    return TestClient(app), factory, tokens, ids


def test_admin_users_roles_escalation_and_audit_log(tmp_path, monkeypatch):
    client, _, tokens, ids = _setup_client(tmp_path, monkeypatch)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}
    reader_h = {"Authorization": "Bearer " + tokens["reader"]}

    # Non-admin denied.
    assert client.get("/api/v1/admin/users", headers=reader_h).status_code == 403

    # Tenant summary & update.
    summary = client.get("/api/v1/admin/tenant", headers=admin_h)
    assert summary.status_code == 200
    assert summary.json()["counts"]["active_users"] == 2
    assert client.patch("/api/v1/admin/tenant", headers=admin_h, json={"name": "Org A Renamed"}).status_code == 200

    # Create scoped role and user.
    role_resp = client.post(
        "/api/v1/admin/roles",
        headers=admin_h,
        json={"name": "Ops Viewer", "description": "Read projects", "permission_keys": ["projects:read", "roles:manage"]},
    )
    assert role_resp.status_code == 201
    role_id = role_resp.json()["id"]

    user_resp = client.post(
        "/api/v1/admin/users",
        headers=admin_h,
        json={
            "email": "ops@org-a.example.com",
            "display_name": "Ops User",
            "password": "ops-user-password-123",
            "role_ids": [role_id],
        },
    )
    assert user_resp.status_code == 201
    ops_id = user_resp.json()["id"]

    # Ops user cannot escalate to wildcard role.
    ops_login = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": "org-a", "email": "ops@org-a.example.com", "password": "ops-user-password-123"},
    ).json()
    ops_h = {"Authorization": "Bearer " + ops_login["access_token"]}
    escalate = client.post(
        "/api/v1/admin/roles",
        headers=ops_h,
        json={"name": "Illegal Super", "permission_keys": ["*"]},
    )
    assert escalate.status_code == 403

    # Admin cannot deactivate self, but can deactivate ops user.
    assert client.patch(f"/api/v1/admin/users/{ids['admin']}", headers=admin_h, json={"is_active": False}).status_code == 403
    assert client.patch(f"/api/v1/admin/users/{ops_id}", headers=admin_h, json={"is_active": False}).status_code == 200

    # Audit log filters work and foreign tenant sees none of Org A's audit events.
    audits = client.get("/api/v1/admin/audit-events?resource_type=user", headers=admin_h)
    assert audits.status_code == 200
    assert audits.json()["count"] >= 2
    foreign_audits = client.get("/api/v1/admin/audit-events", headers={"Authorization": "Bearer " + tokens["admin_b"]})
    assert foreign_audits.json()["count"] == 0


def test_mfa_enrollment_login_enforcement_and_api_keys(tmp_path, monkeypatch):
    client, _, tokens, _ = _setup_client(tmp_path, monkeypatch)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    # Enroll and verify MFA.
    enrolled = client.post("/api/v1/auth/mfa/enroll", headers=admin_h)
    assert enrolled.status_code == 200
    secret = enrolled.json()["secret"]
    recovery = enrolled.json()["recovery_codes"][0]
    assert client.post("/api/v1/auth/mfa/verify", headers=admin_h, json={"totp_code": "000000"}).status_code == 422
    code = totp_code(secret)
    verified = client.post("/api/v1/auth/mfa/verify", headers=admin_h, json={"totp_code": code})
    assert verified.status_code == 200
    assert verified.json()["enabled"] is True

    # Login without MFA code is rejected.
    base_creds = {"tenant_slug": "org-a", "email": "admin@org-a.example.com", "password": "correct-horse-battery"}
    assert client.post("/api/v1/auth/login", json=base_creds).status_code == 401
    # Login with valid TOTP succeeds.
    assert client.post("/api/v1/auth/login", json={**base_creds, "totp_code": totp_code(secret)}).status_code == 200
    # One-time recovery code succeeds once, then fails.
    assert client.post("/api/v1/auth/login", json={**base_creds, "recovery_code": recovery}).status_code == 200
    assert client.post("/api/v1/auth/login", json={**base_creds, "recovery_code": recovery}).status_code == 401

    # Disable MFA.
    assert client.post(
        "/api/v1/auth/mfa/disable",
        headers=admin_h,
        json={"current_password": "correct-horse-battery", "totp_code": totp_code(secret)},
    ).status_code == 204
    assert client.get("/api/v1/auth/mfa", headers=admin_h).json()["enabled"] is False

    # Scoped API key creation, usage, scope enforcement, and revocation.
    key_resp = client.post(
        "/api/v1/auth/api-keys",
        headers=admin_h,
        json={"name": "CI Reader", "scopes": ["projects:read"]},
    )
    assert key_resp.status_code == 201
    raw_key = key_resp.json()["api_key"]
    key_id = key_resp.json()["id"]
    key_h = {"Authorization": "Bearer " + raw_key}
    assert client.get("/api/v1/workspace/projects", headers=key_h).status_code == 200
    # Narrow scope blocks projects:manage even though underlying user is admin!
    assert client.post("/api/v1/workspace/projects", headers=key_h, json={"name": "Blocked"}).status_code == 403
    assert client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=admin_h).status_code == 204
    assert client.get("/api/v1/workspace/projects", headers=key_h).status_code == 401


def test_document_upload_download_delete_and_isolation(tmp_path, monkeypatch):
    client, _, tokens, _ = _setup_client(tmp_path, monkeypatch)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}
    foreign_h = {"Authorization": "Bearer " + tokens["admin_b"]}

    payload = b"universal-os-specification-v1"
    uploaded = client.post(
        "/api/v1/shared/documents/upload",
        headers=admin_h,
        data={"title": "Architecture Spec", "description": "Signed text file"},
        files={"file": ("spec.txt", payload, "text/plain")},
    )
    assert uploaded.status_code == 201
    doc = uploaded.json()
    assert doc["sha256"] == sha256(payload).hexdigest()

    # Unsupported MIME type rejected.
    bad_mime = client.post(
        "/api/v1/shared/documents/upload",
        headers=admin_h,
        data={"title": "Binary"},
        files={"file": ("run.exe", b"MZ", "application/x-msdownload")},
    )
    assert bad_mime.status_code == 422

    # Download works for tenant, 404 for foreign tenant.
    dl = client.get(f"/api/v1/shared/documents/{doc['id']}/download", headers=admin_h)
    assert dl.status_code == 200
    assert dl.content == payload
    assert client.get(f"/api/v1/shared/documents/{doc['id']}/download", headers=foreign_h).status_code == 404

    # Delete removes both metadata and file.
    assert client.delete(f"/api/v1/shared/documents/{doc['id']}", headers=admin_h).status_code == 204
    assert client.get(f"/api/v1/shared/documents/{doc['id']}/download", headers=admin_h).status_code == 404


def test_automation_approval_notification_execution_and_webhooks(tmp_path, monkeypatch):
    client, factory, tokens, _ = _setup_client(tmp_path, monkeypatch)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    project = client.post("/api/v1/workspace/projects", headers=admin_h, json={"name": "Auto Target"}).json()
    definition = {
        "nodes": [
            {"id": "start", "type": "trigger.manual", "config": {}},
            {"id": "gate", "type": "approval.request", "config": {"title": "Approve task creation"}},
            {"id": "task", "type": "task.create", "config": {"project_id": project["id"], "title": "Approved Task"}},
            {"id": "notify", "type": "notification.enqueue", "config": {"action": "fabrication.order.submit"}},
        ],
        "edges": [
            {"from": "start", "to": "gate"},
            {"from": "gate", "to": "task"},
            {"from": "task", "to": "notify"},
        ],
    }
    wf = client.post("/api/v1/automation/workflows", headers=admin_h, json={"name": "Gated Flow", "definition": definition}).json()
    assert client.post(f"/api/v1/automation/workflows/{wf['id']}/activate", headers=admin_h).status_code == 200
    run = client.post(
        f"/api/v1/automation/workflows/{wf['id']}/runs",
        headers=admin_h,
        json={"input": {}, "idempotency_key": "gated-run-001"},
    ).json()

    # First resume pauses at approval.request and creates ApprovalRequest.
    paused = client.post(f"/api/v1/automation/runs/{run['id']}/resume", headers=admin_h)
    assert paused.status_code == 200
    assert paused.json()["status"] == "waiting_approval"
    approval_id = paused.json()["result"]["gate"]["approval_id"]

    # Approve the gate, then resume -> task created + notification enqueued + succeeded.
    assert client.post(
        f"/api/v1/shared/approvals/{approval_id}/decision",
        headers=admin_h,
        json={"decision": "approved", "note": "Looks good"},
    ).status_code == 200
    resumed = client.post(f"/api/v1/automation/runs/{run['id']}/resume", headers=admin_h)
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "succeeded"
    assert "task_id" in resumed.json()["result"]["task"]
    assert resumed.json()["result"]["notify"]["enqueued_action"] == "fabrication.order.submit"

    # Webhook SSRF protection and secret redaction.
    assert client.post(
        "/api/v1/integrations/webhooks",
        headers=admin_h,
        json={"name": "Bad SSRF", "url": "http://127.0.0.1:9000/hook", "events": ["fabrication.order.submit"]},
    ).status_code == 422
    wh = client.post(
        "/api/v1/integrations/webhooks",
        headers=admin_h,
        json={"name": "Partner Hook", "url": "https://hooks.example.com/uos", "events": ["fabrication.order.submit"]},
    )
    assert wh.status_code == 201
    assert wh.json()["signing_secret"].startswith("whsec_")
    listed_wh = client.get("/api/v1/integrations/webhooks", headers=admin_h).json()
    assert "signing_secret" not in listed_wh["items"][0]

    # Dead-letter event requeue.
    with factory.begin() as session:
        blocked = session.scalar(select(IntegrationEvent))
        assert blocked is not None
        blocked.status = "blocked"
        blocked.attempts = 5
        blocked_id = blocked.id
    requeued = client.post(f"/api/v1/integrations/events/{blocked_id}/requeue", headers=admin_h)
    assert requeued.status_code == 200
    assert requeued.json() == {"id": blocked_id, "status": "pending", "attempts": 0}


def test_ai_provider_human_gate_and_fail_closed_execution(tmp_path, monkeypatch):
    client, _, tokens, _ = _setup_client(tmp_path, monkeypatch)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    # External autonomous actions rejected.
    assert client.post(
        "/api/v1/ai/providers",
        headers=admin_h,
        json={"name": "Unsafe", "provider_kind": "local_ollama", "base_url": "http://127.0.0.1:11434", "model_name": "qwen2.5", "allow_external_actions": True},
    ).status_code == 422
    # Metadata IP rejected.
    assert client.post(
        "/api/v1/ai/providers",
        headers=admin_h,
        json={"name": "Metadata", "provider_kind": "local_ollama", "base_url": "http://169.254.169.254", "model_name": "qwen2.5"},
    ).status_code == 422

    provider = client.post(
        "/api/v1/ai/providers",
        headers=admin_h,
        json={
            "name": "Local Aelyrix",
            "provider_kind": "aelyrix_local",
            "base_url": "http://127.0.0.1:18080",
            "model_name": "aelyrix-tiny",
            "require_human_approval": True,
        },
    )
    assert provider.status_code == 201
    provider_id = provider.json()["id"]

    run = client.post(
        "/api/v1/ai/runs",
        headers=admin_h,
        json={"provider_id": provider_id, "task_type": "summarize", "prompt_summary": "Summarize site report"},
    )
    assert run.status_code == 202
    run_data = run.json()
    assert run_data["status"] == "pending_approval"

    # Cannot execute before human approval.
    assert client.post(f"/api/v1/ai/runs/{run_data['id']}/execute", headers=admin_h).status_code == 409

    # Approve, then mock local HTTP runtime response to verify adapter wiring without network side effects.
    assert client.post(
        f"/api/v1/shared/approvals/{run_data['approval_request_id']}/decision",
        headers=admin_h,
        json={"decision": "approved", "note": "Approved local run"},
    ).status_code == 200

    class FakeHttpResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _limit):
            return json.dumps({"choices": [{"message": {"content": "Summary ready"}}]}).encode("utf-8")

    monkeypatch.setattr("universal_os.ai.adapter.urlopen", lambda req, timeout=15.0: FakeHttpResponse())
    done = client.post(f"/api/v1/ai/runs/{run_data['id']}/execute", headers=admin_h)
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert done.json()["output"]["model"] == "aelyrix-tiny"
