"""Real core bearer authentication, separate stores and paid-route checks."""
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User
from universal_os_commercial.activation import VerifiedSettlement, register_purchase, record_settlement, revoke_settlement
from universal_os_commercial.admin import create_private_app
from universal_os_commercial.authority_schema import initialize_empty_authority
from universal_os_commercial.issuance import issue_paid_license
from universal_os_commercial.sandbox_billing import initialize_empty_sandbox, register_test_order

BASE = "/api/v1/commercial/admin"


@pytest.fixture
def environment():
    engines = [create_engine("sqlite://", connect_args={"check_same_thread": False},
                             poolclass=StaticPool) for _ in range(3)]
    try:
        Base.metadata.create_all(engines[0])
        initialize_empty_authority(engines[1])
        initialize_empty_sandbox(engines[2])
        core, authority, sandbox = [sessionmaker(bind=e, expire_on_commit=False) for e in engines]
        headers = {}
        ids = {}
        with core.begin() as session:
            permission = Permission(key="billing:manage", description="Billing administration")
            session.add(permission)
            session.flush()
            for name in ("a", "b"):
                tenant = Tenant(name=name, slug="admin-test-" + name)
                session.add(tenant)
                session.flush()
                ids[name] = tenant.id
                role = Role(tenant_id=tenant.id, name="Billing")
                role.permissions.append(permission)
                session.add(role)
                for admin in (True, False):
                    ident = name + ("-admin" if admin else "-member")
                    user = User(tenant_id=tenant.id, email=ident + "@example.com",
                                display_name=ident, password_hash="not-used-for-login")
                    if admin:
                        user.roles.append(role)
                    session.add(user)
                    session.flush()
                    headers[ident] = {"Authorization": "Bearer " + create_access_token(
                        user_id=user.id, tenant_id=tenant.id,
                    )}
        now = datetime.now(timezone.utc)
        end = int(now.timestamp()) + 10 * 86400
        start = end - 365 * 86400
        with authority.begin() as session:
            register_purchase(session, purchase_id="fixture-order", tenant_id=ids["a"],
                              plan_id="business", provider="synthetic", merchant="fixture",
                              order_ref="fixture-order", starts_at=start, ends_at=end)
            record_settlement(session, "fixture-order", VerifiedSettlement(
                "synthetic", "fixture", "fixture-order", "event-a", "payment-a", 499900,
                "INR", "settled",
            ))
        key = Ed25519PrivateKey.generate()
        envelope = issue_paid_license(authority, purchase_id="fixture-order", tenant_id=ids["a"],
                                      signer=key.sign, trusted_key=key.public_key(), now=now)
        with sandbox.begin() as session:
            register_test_order(session, record_id="sandbox-a", tenant_id=ids["a"],
                                account_id="acc_fixture", order_ref="order_fixture", plan_id="business")
        app = create_private_app(authority_factory=authority, sandbox_factory=sandbox,
                                 trusted_key=key.public_key(), license_loader=lambda _: envelope)

        def override_session():
            with core() as session:
                yield session

        app.dependency_overrides[get_session] = override_session
        with TestClient(app) as client:
            yield client, headers, authority, envelope
    finally:
        for engine in engines:
            engine.dispose()


def test_private_summary_permission_and_isolation(environment):
    client, headers, _, envelope = environment
    assert client.get(BASE + "/summary").status_code == 401
    assert client.get(BASE + "/summary", headers=headers["a-member"]).status_code == 403
    response = client.get(BASE + "/summary?tenant_id=ignored", headers=headers["a-admin"])
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["licenses"]["counts"]["active_paid"] == 1
    assert response.json()["sandbox"]["counts"]["pending"] == 1
    assert response.json()["sandbox"]["real_revenue_minor"] == 0
    assert envelope not in response.text
    foreign = client.get(BASE + "/summary", headers=headers["b-admin"]).json()
    assert sum(foreign["licenses"]["counts"].values()) == 0
    assert sum(foreign["sandbox"]["counts"].values()) == 0


def test_paid_forecast_requires_permission_signature_and_current_authority(environment):
    client, headers, authority, _ = environment
    route = BASE + "/renewal-forecast"
    assert client.get(route).status_code == 401
    assert client.get(route, headers=headers["a-member"]).status_code == 403
    assert client.get(route, headers=headers["b-admin"]).status_code == 403
    result = client.get(route, headers=headers["a-admin"])
    assert result.status_code == 200
    assert result.json()["expiring_count"] == 1
    assert result.json()["catalogue_total_minor"] == 499900
    with authority.begin() as session:
        revoke_settlement(session, "fixture-order")
    assert client.get(route, headers=headers["a-admin"]).status_code == 403


def test_static_dashboard_and_community_boundary(environment):
    client, _, _, _ = environment
    response = client.get(BASE + "/dashboard")
    assert response.status_code == 200
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "dashboard.js" in response.text
    assert client.get(BASE + "/dashboard.js").status_code == 200
    with TestClient(create_app()) as public:
        assert public.get(BASE + "/dashboard").status_code == 404
        assert public.get(BASE + "/summary").status_code == 404
