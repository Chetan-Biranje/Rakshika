from datetime import datetime
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.billing.entitlements import CORE
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


def build_billing_client():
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
        tenant_a = Tenant(name="Billing A", slug="billing-a")
        tenant_b = Tenant(name="Billing B", slug="billing-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        permissions = [Permission(key=key, description=key) for key in ("*", "billing:manage", "audit:read")]
        session.add_all(permissions)
        session.flush()
        role_a = Role(tenant_id=tenant_a.id, name="Admin")
        role_a.permissions.extend(permissions)
        role_b = Role(tenant_id=tenant_b.id, name="Admin")
        role_b.permissions.extend(permissions)
        user_a = User(tenant_id=tenant_a.id, email="admin@billing-a.test", password_hash=hash_password("long-test-password"), display_name="Admin A")
        user_a.roles.append(role_a)
        user_b = User(tenant_id=tenant_b.id, email="admin@billing-b.test", password_hash=hash_password("long-test-password"), display_name="Admin B")
        user_b.roles.append(role_b)
        member = User(tenant_id=tenant_b.id, email="member@billing-b.test", password_hash=hash_password("long-test-password"), display_name="Member")
        session.add_all([user_a, user_b, member])
        session.flush()
        token_a = create_access_token(user_id=user_a.id, tenant_id=tenant_a.id)
        token_b = create_access_token(user_id=user_b.id, tenant_id=tenant_b.id)
        member_token = create_access_token(user_id=member.id, tenant_id=tenant_b.id)
    return TestClient(app), token_a, token_b, member_token


def test_plan_catalog_has_configured_prices():
    client, _, _, _ = build_billing_client()
    result = client.get("/api/v1/billing/plans")
    assert result.status_code == 200
    plans = {item["plan_id"]: item for item in result.json()["items"]}
    assert plans["open_source"]["price_inr"] == 0
    assert plans["open_source"]["billing_period"] == "free"
    assert plans["premium"]["price_inr"] == 1499
    assert plans["business"]["price_inr"] == 4999
    assert plans["enterprise"]["price_inr"] == 12499
    assert all(p["billing_period"] != "lifetime" for p in plans.values())


def test_enterprise_trial_is_45_days_and_audited():
    client, token_a, _, _ = build_billing_client()
    headers = {"Authorization": f"Bearer {token_a}"}
    response = client.post("/api/v1/billing/trial", headers=headers, json={})
    assert response.status_code == 201
    subscription = response.json()
    assert subscription["plan_id"] == "enterprise"
    assert subscription["status"] == "trial"
    started = datetime.fromisoformat(subscription["trial_started_at"])
    ends = datetime.fromisoformat(subscription["trial_ends_at"])
    assert (ends - started).days == 45
    audit = client.get("/api/v1/billing/audit", headers=headers)
    assert audit.status_code == 200
    assert audit.json()["count"] == 1
    assert audit.json()["items"][0]["action"] == "billing.trial.started"
    assert audit.json()["items"][0]["metadata"]["trial_days"] == 45


def test_subscription_is_tenant_isolated():
    client, token_a, token_b, _ = build_billing_client()
    client.post("/api/v1/billing/trial", headers={"Authorization": f"Bearer {token_a}"}, json={"plan_id": "business"})
    response = client.get("/api/v1/billing/subscription", headers={"Authorization": f"Bearer {token_b}"})
    assert response.status_code == 200
    assert response.json()["subscription"] is None


def test_trial_can_only_be_started_once():
    client, token_a, _, _ = build_billing_client()
    headers = {"Authorization": f"Bearer {token_a}"}
    first = client.post("/api/v1/billing/trial", headers=headers, json={})
    second = client.post("/api/v1/billing/trial", headers=headers, json={})
    assert first.status_code == 201
    assert second.status_code == 409


def test_non_admin_cannot_start_trial():
    client, _, _, member_token = build_billing_client()
    response = client.post("/api/v1/billing/trial", headers={"Authorization": f"Bearer {member_token}"}, json={})
    assert response.status_code == 403

def test_public_endpoint_does_not_activate_trial_capabilities():
    client, token_a, token_b, _ = build_billing_client()
    route = "/api/v1/billing/entitlements"
    assert client.get(route).status_code == 401
    a = {"Authorization": f"Bearer {token_a}"}
    b = {"Authorization": f"Bearer {token_b}"}
    assert client.post("/api/v1/billing/trial", headers=a, json={}).status_code == 201
    for headers in (a, b):
        result = client.get(route, headers=headers)
        assert result.status_code == 200
        body = result.json()
        assert set(body["effective_capabilities"]) == CORE
        assert body["commercial_available"] is False
        assert body["commercial_activation_verified"] is False
        assert body["matrix_status"] == "proposed"
    assert client.post("/api/v1/billing/subscription/cancel", headers=a).status_code == 200
    assert set(client.get(route, headers=a).json()["effective_capabilities"]) == CORE
