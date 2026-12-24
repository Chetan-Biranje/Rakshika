"""Phase 1 security regression tests: rate limiting, RBAC, BOLA, password change, cleanup and audit."""
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.core.rate_limit import SlidingWindowLimiter
from universal_os.db import get_session
from universal_os.identity_sessions import cleanup_expired_auth_records, create_session
from universal_os.main import create_app
from universal_os.models import (
    AuditEvent, AuthSession, Base, Permission, RefreshCredential, RevokedAccessToken, Role,
    Tenant, User, utc_now,
)


def _setup_security_client(*, rate_limit_max: int = 15):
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
        tenant_a = Tenant(name="Sec A", slug="sec-a")
        tenant_b = Tenant(name="Sec B", slug="sec-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        keys = (
            "*",
            "customers:read",
            "documents:read",
            "approvals:create",
            "approvals:read",
            "approvals:manage",
            "projects:read",
            "workflows:read",
        )
        perms = {key: Permission(key=key, description=key) for key in keys}
        session.add_all(perms.values())
        session.flush()

        admin_role = Role(tenant_id=tenant_a.id, name="Admin")
        admin_role.permissions.append(perms["*"])
        requester_role = Role(tenant_id=tenant_a.id, name="Requester")
        requester_role.permissions.append(perms["approvals:create"])
        approver_role = Role(tenant_id=tenant_a.id, name="Approver")
        approver_role.permissions.extend([perms["approvals:read"], perms["approvals:manage"]])
        session.add_all([admin_role, requester_role, approver_role])

        pw_hash = hash_password("correct-horse-battery")
        admin = User(tenant_id=tenant_a.id, email="admin@sec-a.example.com", password_hash=pw_hash, display_name="Admin")
        admin.roles.append(admin_role)
        member = User(tenant_id=tenant_a.id, email="member@sec-a.example.com", password_hash=pw_hash, display_name="Member")
        requester = User(tenant_id=tenant_a.id, email="req@sec-a.example.com", password_hash=pw_hash, display_name="Requester")
        requester.roles.append(requester_role)
        approver = User(tenant_id=tenant_a.id, email="app@sec-a.example.com", password_hash=pw_hash, display_name="Approver")
        approver.roles.append(approver_role)
        foreign = User(tenant_id=tenant_b.id, email="admin@sec-b.example.com", password_hash=pw_hash, display_name="Foreign")
        session.add_all([admin, member, requester, approver, foreign])
        session.flush()
        tokens = {
            "admin": create_access_token(user_id=admin.id, tenant_id=tenant_a.id),
            "member": create_access_token(user_id=member.id, tenant_id=tenant_a.id),
            "requester": create_access_token(user_id=requester.id, tenant_id=tenant_a.id),
            "approver": create_access_token(user_id=approver.id, tenant_id=tenant_a.id),
            "foreign": create_access_token(user_id=foreign.id, tenant_id=tenant_b.id),
        }
        users = {"admin": admin.id, "requester": requester.id, "approver": approver.id, "tenant_a": tenant_a.id}
    return TestClient(app), factory, tokens, users


def test_login_and_refresh_rate_limiting_returns_429_with_retry_after():
    client, _, _, _ = _setup_security_client(rate_limit_max=3)
    bad = {"tenant_slug": "sec-a", "email": "admin@sec-a.example.com", "password": "wrong-password-long"}
    for _ in range(3):
        assert client.post("/api/v1/auth/login", json=bad).status_code == 401
    blocked = client.post("/api/v1/auth/login", json=bad)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.json()["detail"]["code"] == "RATE_LIMITED"

    for _ in range(3):
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40}).status_code == 401
    refresh_blocked = client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40})
    assert refresh_blocked.status_code == 429


def test_change_password_revokes_other_sessions_and_audits():
    client, factory, _, _ = _setup_security_client()
    creds = {"tenant_slug": "sec-a", "email": "admin@sec-a.example.com", "password": "correct-horse-battery"}
    first = client.post("/api/v1/auth/login", json=creds).json()
    second = client.post("/api/v1/auth/login", json=creds).json()

    # Wrong current password is rejected.
    bad = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": "Bearer " + first["access_token"]},
        json={"current_password": "wrong-password", "new_password": "new-horse-battery-pass"},
    )
    assert bad.status_code == 401

    # Valid change revokes second session, preserves current session.
    ok = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": "Bearer " + first["access_token"]},
        json={"current_password": "correct-horse-battery", "new_password": "new-horse-battery-pass"},
    )
    assert ok.status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + first["access_token"]}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + second["access_token"]}).status_code == 401
    assert client.post("/api/v1/auth/login", json=creds).status_code == 401
    assert client.post("/api/v1/auth/login", json={**creds, "password": "new-horse-battery-pass"}).status_code == 200

    with factory() as session:
        actions = session.scalars(select(AuditEvent.action)).all()
    assert "auth.login.succeeded" in actions
    assert "auth.login.failed" in actions
    assert "auth.password.changed" in actions


def test_shared_workspace_and_automation_reads_require_rbac_and_scope_approvals():
    client, factory, tokens, users = _setup_security_client()
    member_h = {"Authorization": "Bearer " + tokens["member"]}
    admin_h = {"Authorization": "Bearer " + tokens["admin"]}
    req_h = {"Authorization": "Bearer " + tokens["requester"]}
    app_h = {"Authorization": "Bearer " + tokens["approver"]}

    for endpoint in (
        "/api/v1/shared/customers",
        "/api/v1/shared/documents",
        "/api/v1/shared/approvals",
        "/api/v1/workspace/projects",
        "/api/v1/automation/workflows",
        "/api/v1/automation/runs",
    ):
        assert client.get(endpoint, headers=member_h).status_code == 403

    # Admin creates an approval assigned to admin; requester creates one too.
    a1 = client.post(
        "/api/v1/shared/approvals",
        headers=admin_h,
        json={"resource_type": "expense", "resource_id": "EXP-1", "title": "Admin only approval"},
    )
    assert a1.status_code == 201
    a2 = client.post(
        "/api/v1/shared/approvals",
        headers=req_h,
        json={
            "resource_type": "expense",
            "resource_id": "EXP-2",
            "title": "Requester approval",
            "requested_approver_id": users["approver"],
        },
    )
    assert a2.status_code == 201

    # Requester (only approvals:create) only sees their own approval, not admin's.
    req_list = client.get("/api/v1/shared/approvals", headers=req_h)
    assert req_list.status_code == 200
    assert [item["id"] for item in req_list.json()["items"]] == [a2.json()["id"]]

    # Approver (approvals:read + approvals:manage) sees all tenant approvals.
    app_list = client.get("/api/v1/shared/approvals", headers=app_h)
    assert app_list.status_code == 200
    assert len(app_list.json()["items"]) == 2

    # Pagination works cleanly on customers.
    for i in range(3):
        created = client.post("/api/v1/shared/customers", headers=admin_h, json={"name": f"Customer {i}"})
        assert created.status_code == 201
    page1 = client.get("/api/v1/shared/customers?limit=2&offset=0", headers=admin_h).json()
    assert len(page1["items"]) == 2
    assert page1["next_offset"] == 2
    page2 = client.get("/api/v1/shared/customers?limit=2&offset=2", headers=admin_h).json()
    assert len(page2["items"]) == 1
    assert page2["next_offset"] is None

    # Audit events are persisted for shared mutations.
    with factory() as session:
        actions = set(session.scalars(select(AuditEvent.action)).all())
    assert {"shared.approval.create", "shared.customer.create"} <= actions


def test_cleanup_expired_auth_records_prunes_stale_tokens_and_sessions():
    _, factory, _, users = _setup_security_client()
    with factory.begin() as session:
        user = session.get(User, users["admin"])
        expired_session = AuthSession(
            user_id=user.id,
            tenant_id=user.tenant_id,
            expires_at=utc_now() - timedelta(hours=1),
        )
        session.add(expired_session)
        session.flush()
        session.add(RefreshCredential(digest="0" * 64, session_id=expired_session.id))
        session.add(RevokedAccessToken(jti="expired-jti", expires_at=utc_now() - timedelta(minutes=5)))
        session.add(RevokedAccessToken(jti="active-jti", expires_at=utc_now() + timedelta(minutes=5)))
        active_session, _ = create_session(session, user)
        active_id = active_session.id

    with factory.begin() as session:
        counts = cleanup_expired_auth_records(session)
        assert counts == {"revoked_access_tokens": 1, "refresh_credentials": 1, "auth_sessions": 1}
        assert session.get(RevokedAccessToken, "active-jti") is not None
        assert session.get(AuthSession, active_id) is not None
