from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Role, Tenant, User


def make_client() -> tuple[TestClient, str, str, str]:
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
        tenant_a = Tenant(name="A", slug="tenant-a")
        tenant_b = Tenant(name="B", slug="tenant-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        admin_role = Role(tenant_id=tenant_a.id, name="Admin")
        session.add(admin_role)
        admin = User(tenant_id=tenant_a.id, email="admin@a.test", password_hash=hash_password("test-password-long"), display_name="Admin")
        admin.roles.append(admin_role)
        member = User(tenant_id=tenant_a.id, email="member@a.test", password_hash=hash_password("test-password-long"), display_name="Member")
        other_admin = User(tenant_id=tenant_b.id, email="admin@b.test", password_hash=hash_password("test-password-long"), display_name="Other Admin")
        session.add_all([admin, member, other_admin])
        session.flush()
        # Wildcard permission is granted only to the tenant A admin role.
        from universal_os.models import Permission
        wildcard = Permission(key="*", description="Tenant A admin")
        session.add(wildcard)
        session.flush()
        admin_role.permissions.append(wildcard)
        tokens = (
            create_access_token(user_id=admin.id, tenant_id=tenant_a.id),
            create_access_token(user_id=member.id, tenant_id=tenant_a.id),
            create_access_token(user_id=other_admin.id, tenant_id=tenant_b.id),
        )
    client = TestClient(app)
    client._test_engine = engine
    client._test_factory = factory
    return client, *tokens


def test_tenant_admin_can_create_and_list_project():
    client, admin, _, _ = make_client()
    response = client.post("/api/v1/workspace/projects", headers={"Authorization": f"Bearer {admin}"}, json={"name": "Platform build"})
    assert response.status_code == 201
    project = response.json()
    listed = client.get("/api/v1/workspace/projects", headers={"Authorization": f"Bearer {admin}"})
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["items"][0]["id"] == project["id"]


def test_tenant_boundary_hides_other_tenant_project():
    client, admin_a, _, admin_b = make_client()
    created = client.post("/api/v1/workspace/projects", headers={"Authorization": f"Bearer {admin_a}"}, json={"name": "Private Project"})
    project_id = created.json()["id"]
    response = client.get(f"/api/v1/workspace/projects/{project_id}", headers={"Authorization": f"Bearer {admin_b}"})
    assert response.status_code == 404


def test_member_cannot_create_project():
    client, _, member, _ = make_client()
    response = client.post("/api/v1/workspace/projects", headers={"Authorization": f"Bearer {member}"}, json={"name": "Denied"})
    assert response.status_code == 403


def test_project_tasks_are_tenant_scoped_and_assignable():
    client, admin, _, _ = make_client()
    created = client.post("/api/v1/workspace/projects", headers={"Authorization": f"Bearer {admin}"}, json={"name": "Project"})
    project_id = created.json()["id"]
    task = client.post(f"/api/v1/workspace/projects/{project_id}/tasks", headers={"Authorization": f"Bearer {admin}"}, json={"title": "Implement API", "priority": "high"})
    assert task.status_code == 201
    assert task.json()["project_id"] == project_id
    listed = client.get(f"/api/v1/workspace/projects/{project_id}/tasks", headers={"Authorization": f"Bearer {admin}"})
    assert listed.status_code == 200
    assert listed.json()["count"] == 1


def test_unknown_project_returns_not_found():
    client, admin, _, _ = make_client()
    response = client.get("/api/v1/workspace/projects/unknown", headers={"Authorization": f"Bearer {admin}"})
    assert response.status_code == 404


def test_customer_project_approval_flow():
    client, admin, member, other_tenant = make_client()
    admin_headers = {"Authorization": f"Bearer {admin}"}
    member_headers = {"Authorization": f"Bearer {member}"}
    other_headers = {"Authorization": f"Bearer {other_tenant}"}
    with client._test_factory.begin() as session:
        role = Role(name="Other admin", tenant_id=session.query(Tenant).filter_by(slug="tenant-b").one().id)
        from universal_os.models import Permission
        role.permissions.append(session.query(Permission).filter_by(key="*").one())
        other_admin = session.query(User).filter_by(email="admin@b.test").one()
        other_admin.roles.append(role)

    customer = client.post("/api/v1/shared/customers", headers=admin_headers, json={"name": "Example studio"})
    assert customer.status_code == 201
    payload = {"name": "Website refresh", "customer_id": customer.json()["id"]}
    projects = "/api/v1/workspace/projects"
    assert client.post(projects, headers=other_headers, json=payload).status_code == 422
    project = client.post(projects, headers=admin_headers, json=payload)
    assert project.status_code == 201
    assert project.json()["customer_id"] == payload["customer_id"]
    project_id = project.json()["id"]
    task = client.post(f"{projects}/{project_id}/tasks", headers=admin_headers, json={"title": "Design review"})
    assert task.status_code == 201

    approvals = "/api/v1/shared/approvals"
    request = {"resource_type": "workspace_project", "resource_id": project_id, "title": "Website approval"}
    assert client.post(approvals, headers=other_headers, json=request).status_code == 404
    approval = client.post(approvals, headers=admin_headers, json=request)
    assert approval.status_code == 201
    decision_url = f"{approvals}/{approval.json()['id']}/decision"
    assert client.post(decision_url, headers=member_headers, json={"decision": "approved"}).status_code == 403
    assert client.post(decision_url, headers=other_headers, json={"decision": "approved"}).status_code == 404
    decision = client.post(decision_url, headers=admin_headers, json={"decision": "approved"})
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"

    personal = client.post(projects, headers=other_headers, json={"name": "Personal portfolio"})
    assert personal.status_code == 201
    assert personal.json()["customer_id"] is None
