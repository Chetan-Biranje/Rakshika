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


def test_raksha_review_only_sends_selected_notes(monkeypatch):
    import io
    import json

    from universal_os.api import research_routes

    client, admin, member, _ = make_client()
    path = "/api/v1/research/review"
    payload = {"question": "What is supported?", "evidence": "E1: The test passed."}
    monkeypatch.setenv("RAKSHA_OPENAI_API_KEY", "fixture-key")
    monkeypatch.setenv("RAKSHA_OPENAI_MODEL", "fixture-model")
    submitted = []

    class Provider:
        def open(self, request, timeout):
            assert request.full_url == "https://api.openai.com/v1/responses"
            assert timeout == 30
            submitted.append(json.loads(request.data))
            return io.BytesIO(json.dumps({"output": [
                {"type": "message", "content": [{"type": "output_text", "text": "Review E1."}]}
            ]}).encode())

    monkeypatch.setattr(research_routes, "build_opener", lambda _: Provider())
    denied = client.post(path, headers={"Authorization": f"Bearer {member}"}, json=payload)
    assert denied.status_code == 403
    result = client.post(path, headers={"Authorization": f"Bearer {admin}"}, json=payload)
    assert result.json() == {"review": "Review E1."}
    assert len(submitted) == 1
    assert submitted[0]["store"] is False
    assert json.loads(submitted[0]["input"]) == {
        "question": payload["question"], "selected_evidence": payload["evidence"],
    }
