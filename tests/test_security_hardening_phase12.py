"""Security regression tests for SSRF/redirect hardening, RBAC role lockout, MFA rate limiting, AI approval fail-closed, and key separation."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import socket
import threading
from urllib.request import Request

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.ai.adapter import AiProviderError, invoke_local_model, validate_ai_base_url
from universal_os.auth import create_access_token, hash_password
from universal_os.config import Settings, get_settings
from universal_os.core.crypto import decrypt_secret, encrypt_secret, rotate_secret_ciphertext
from universal_os.core.net import open_no_redirect
from universal_os.core.rate_limit import SlidingWindowLimiter
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import (
    AiAgentRun, AiProviderConfig, ApprovalRequest, Base, Permission, Role, Tenant, User,
)


def _setup_app(*, rate_limit_max: int = 3):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.state.rate_limiter = SlidingWindowLimiter(max_attempts=rate_limit_max, window_seconds=60)

    with factory.begin() as session:
        tenant = Tenant(name="Hardening Org", slug="hardening-org")
        session.add(tenant)
        session.flush()
        perms = {
            k: Permission(key=k, description=k)
            for k in ("*", "roles:manage", "projects:read", "integrations:webhooks:manage", "ai:manage", "ai:invoke")
        }
        session.add_all(perms.values())
        session.flush()

        admin_role = Role(tenant_id=tenant.id, name="Tenant Admin")
        admin_role.permissions.append(perms["*"])
        delegated_role = Role(tenant_id=tenant.id, name="Delegated Role Manager")
        delegated_role.permissions.extend([perms["roles:manage"], perms["projects:read"]])
        session.add_all([admin_role, delegated_role])

        pw = hash_password("correct-horse-battery")
        admin = User(tenant_id=tenant.id, email="admin@hardening.test", password_hash=pw, display_name="Admin")
        admin.roles.append(admin_role)
        delegated = User(tenant_id=tenant.id, email="delegated@hardening.test", password_hash=pw, display_name="Delegated")
        delegated.roles.append(delegated_role)
        session.add_all([admin, delegated])
        session.flush()

        tokens = {
            "admin": create_access_token(user_id=admin.id, tenant_id=tenant.id),
            "delegated": create_access_token(user_id=delegated.id, tenant_id=tenant.id),
        }
        ids = {
            "tenant_id": tenant.id,
            "admin_id": admin.id,
            "admin_role_id": admin_role.id,
        }
    return TestClient(app), factory, tokens, ids


def test_webhook_and_ai_ssrf_blocks_mapped_ipv6_unspecified_and_dns_private(monkeypatch):
    client, _, tokens, _ = _setup_app()
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    for bad_url in (
        "https://[::ffff:127.0.0.1]/hook",
        "https://[::ffff:169.254.169.254]/hook",
        "https://0.0.0.0/hook",
        "https://[::]/hook",
        "https://service.internal/hook",
        "https://sub.localhost/hook",
    ):
        resp = client.post(
            "/api/v1/integrations/webhooks",
            headers=admin_h,
            json={"name": "Bad Hook", "url": bad_url, "events": ["fabrication.order.submit"]},
        )
        assert resp.status_code == 422, bad_url

    # DNS resolution returning private IP must also be rejected for webhooks.
    monkeypatch.setattr(
        "universal_os.core.net.socket.getaddrinfo",
        lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.42", 0))],
    )
    dns_bad = client.post(
        "/api/v1/integrations/webhooks",
        headers=admin_h,
        json={"name": "DNS Rebind Hook", "url": "https://rebind.example.com/hook", "events": ["fabrication.order.submit"]},
    )
    assert dns_bad.status_code == 422

    # Local AI endpoint remains allowed while mapped metadata and unspecified IPs are rejected.
    assert validate_ai_base_url("local_ollama", "http://127.0.0.1:11434") == "http://127.0.0.1:11434"
    for bad_ai in ("http://[::ffff:169.254.169.254]", "http://0.0.0.0:11434"):
        with pytest.raises(ValueError):
            validate_ai_base_url("local_ollama", bad_ai)


def test_outbound_http_blocks_redirects_to_prevent_redirect_ssrf():
    class RedirectHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), RedirectHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(Exception):
            open_no_redirect(Request(f"http://127.0.0.1:{port}/v1/chat/completions", method="POST"), timeout=2.0)
        with pytest.raises(AiProviderError):
            invoke_local_model(
                provider_kind="aelyrix_local",
                base_url=f"http://127.0.0.1:{port}",
                model_name="aelyrix-tiny",
                task_type="summarize",
                prompt_summary="Test redirect blocking",
                timeout=2.0,
            )
    finally:
        server.shutdown()
        server.server_close()


def test_delegated_role_manager_cannot_modify_higher_privileged_role():
    client, _, tokens, ids = _setup_app()
    delegated_h = {"Authorization": "Bearer " + tokens["delegated"]}

    # Delegated role manager has roles:manage + projects:read, NOT '*'.
    # Attempting to strip or alter the Tenant Admin role must fail closed with 403.
    resp = client.patch(
        f"/api/v1/admin/roles/{ids['admin_role_id']}",
        headers=delegated_h,
        json={"permission_keys": ["projects:read"]},
    )
    assert resp.status_code == 403


def test_mfa_verify_and_disable_are_rate_limited():
    client, _, tokens, _ = _setup_app(rate_limit_max=2)
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    enroll = client.post("/api/v1/auth/mfa/enroll", headers=admin_h)
    assert enroll.status_code == 200

    for _ in range(2):
        assert client.post("/api/v1/auth/mfa/verify", headers=admin_h, json={"totp_code": "000000"}).status_code == 422
    limited_verify = client.post("/api/v1/auth/mfa/verify", headers=admin_h, json={"totp_code": "000000"})
    assert limited_verify.status_code == 429
    assert limited_verify.json()["detail"]["code"] == "RATE_LIMITED"
    assert int(limited_verify.headers["retry-after"]) >= 1

    for _ in range(2):
        assert client.post(
            "/api/v1/auth/mfa/disable",
            headers=admin_h,
            json={"current_password": "wrong-password-long"},
        ).status_code == 401
    limited_disable = client.post(
        "/api/v1/auth/mfa/disable",
        headers=admin_h,
        json={"current_password": "wrong-password-long"},
    )
    assert limited_disable.status_code == 429


def test_ai_execute_fails_closed_on_unexpected_approval_status(monkeypatch):
    from types import SimpleNamespace
    from sqlalchemy.orm import Session

    client, factory, tokens, ids = _setup_app()
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}

    with factory.begin() as session:
        provider = AiProviderConfig(
            tenant_id=ids["tenant_id"],
            name="Local Test",
            provider_kind="aelyrix_local",
            base_url="http://127.0.0.1:18080",
            model_name="aelyrix-tiny",
            allow_external_actions=False,
            require_human_approval=True,
            created_by=ids["admin_id"],
        )
        session.add(provider)
        session.flush()
        approval = ApprovalRequest(
            tenant_id=ids["tenant_id"],
            resource_type="ai.agent_run",
            resource_id="run-unexpected",
            title="Unexpected status check",
            status="pending",
            requested_by=ids["admin_id"],
        )
        session.add(approval)
        session.flush()
        approval_id = approval.id
        run = AiAgentRun(
            id="run-unexpected",
            tenant_id=ids["tenant_id"],
            provider_id=provider.id,
            requested_by=ids["admin_id"],
            task_type="summarize",
            prompt_summary="Should not execute",
            status="pending_approval",
            approval_request_id=approval_id,
        )
        session.add(run)

    orig_get = Session.get

    def fake_get(self, entity, ident, *args, **kwargs):
        if entity is ApprovalRequest and ident == approval_id:
            return SimpleNamespace(
                id=approval_id,
                tenant_id=ids["tenant_id"],
                resource_id="run-unexpected",
                status="cancelled",
            )
        return orig_get(self, entity, ident, *args, **kwargs)

    monkeypatch.setattr(Session, "get", fake_get)
    resp = client.post("/api/v1/ai/runs/run-unexpected/execute", headers=admin_h)
    assert resp.status_code == 409


def test_data_encryption_key_survives_jwt_secret_rotation(monkeypatch):
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", "d" * 40)
    monkeypatch.setenv("JWT_SECRET_KEY", "j" * 40)
    get_settings.cache_clear()
    try:
        ciphertext = encrypt_secret("totp-seed-value", aad="mfa:tenant:user")
        monkeypatch.setenv("JWT_SECRET_KEY", "r" * 40)
        get_settings.cache_clear()
        assert decrypt_secret(ciphertext, aad="mfa:tenant:user") == "totp-seed-value"

        with pytest.raises(ValueError):
            Settings(
                app_env="production",
                database_url="postgresql+psycopg://u:p@localhost:5432/db",
                jwt_secret_key="a" * 32,
                data_encryption_key="short",
            )
    finally:
        get_settings.cache_clear()


def test_safe_key_migration_from_legacy_jwt_derived_and_previous_data_key(monkeypatch):
    monkeypatch.delenv("DATA_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("PREVIOUS_DATA_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("JWT_SECRET_KEY", "l" * 36)
    get_settings.cache_clear()
    try:
        legacy_cipher = encrypt_secret("legacy-totp-secret", aad="mfa:t1:u1")

        # Introducing DATA_ENCRYPTION_KEY still decrypts legacy ciphertext and supports rotation.
        monkeypatch.setenv("DATA_ENCRYPTION_KEY", "n" * 36)
        get_settings.cache_clear()
        assert decrypt_secret(legacy_cipher, aad="mfa:t1:u1") == "legacy-totp-secret"
        rotated_v1 = rotate_secret_ciphertext(legacy_cipher, aad="mfa:t1:u1")
        assert decrypt_secret(rotated_v1, aad="mfa:t1:u1") == "legacy-totp-secret"

        # Rotating DATA_ENCRYPTION_KEY using PREVIOUS_DATA_ENCRYPTION_KEY preserves decryption.
        monkeypatch.setenv("PREVIOUS_DATA_ENCRYPTION_KEY", "n" * 36)
        monkeypatch.setenv("DATA_ENCRYPTION_KEY", "p" * 36)
        get_settings.cache_clear()
        assert decrypt_secret(rotated_v1, aad="mfa:t1:u1") == "legacy-totp-secret"
    finally:
        get_settings.cache_clear()
