from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


def build_shared_client():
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
        tenant_a = Tenant(name="A", slug="shared-a")
        tenant_b = Tenant(name="B", slug="shared-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        permissions = [Permission(key=key, description=key) for key in ("*", "customers:manage", "documents:manage", "approvals:create", "approvals:manage")]
        session.add_all(permissions)
        session.flush()
        role = Role(tenant_id=tenant_a.id, name="Admin")
        role.permissions.extend(permissions)
        role_b = Role(tenant_id=tenant_b.id, name="Admin")
        role_b.permissions.extend(permissions)
        session.add_all([role, role_b])
        admin_a = User(tenant_id=tenant_a.id, email="admin@shared-a.test", password_hash=hash_password("long-test-password"), display_name="Admin A")
        admin_a.roles.append(role)
        admin_b = User(tenant_id=tenant_b.id, email="admin@shared-b.test", password_hash=hash_password("long-test-password"), display_name="Admin B")
        admin_b.roles.append(role_b)
        session.add_all([admin_a, admin_b])
        session.flush()
        token_a = create_access_token(user_id=admin_a.id, tenant_id=tenant_a.id)
        token_b = create_access_token(user_id=admin_b.id, tenant_id=tenant_b.id)
    client = TestClient(app)
    client._test_engine = engine
    return client, token_a, token_b


def test_customer_records_are_tenant_isolated():
    client, token_a, token_b = build_shared_client()
    created = client.post("/api/v1/shared/customers", headers={"Authorization": f"Bearer {token_a}"}, json={"name": "Acme Ltd", "email": "ops@acme.example"})
    assert created.status_code == 201
    assert client.get("/api/v1/shared/customers", headers={"Authorization": f"Bearer {token_a}"}).json()["count"] == 1
    assert client.get("/api/v1/shared/customers", headers={"Authorization": f"Bearer {token_b}"}).json()["count"] == 0


def test_document_metadata_does_not_accept_path_traversal():
    client, token_a, _ = build_shared_client()
    response = client.post("/api/v1/shared/documents", headers={"Authorization": f"Bearer {token_a}"}, json={"title": "Policy", "storage_key": "../secret.txt", "content_type": "text/plain", "size_bytes": 10})
    assert response.status_code == 422


def test_approval_request_can_be_decided_once():
    client, token_a, _ = build_shared_client()
    created = client.post("/api/v1/shared/approvals", headers={"Authorization": f"Bearer {token_a}"}, json={"resource_type": "purchase.order", "resource_id": "PO-1", "title": "Approve purchase"})
    assert created.status_code == 201
    approval_id = created.json()["id"]
    decision = client.post(f"/api/v1/shared/approvals/{approval_id}/decision", headers={"Authorization": f"Bearer {token_a}"}, json={"decision": "approved", "note": "Reviewed"})
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    second = client.post(f"/api/v1/shared/approvals/{approval_id}/decision", headers={"Authorization": f"Bearer {token_a}"}, json={"decision": "rejected"})
    assert second.status_code == 409


def test_approval_requests_are_tenant_isolated():
    client, token_a, token_b = build_shared_client()
    created = client.post("/api/v1/shared/approvals", headers={"Authorization": f"Bearer {token_a}"}, json={"resource_type": "contract", "resource_id": "C-1", "title": "Review contract"})
    approval_id = created.json()["id"]
    result = client.post(f"/api/v1/shared/approvals/{approval_id}/decision", headers={"Authorization": f"Bearer {token_b}"}, json={"decision": "approved"})
    assert result.status_code == 404
