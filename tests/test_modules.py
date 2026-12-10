from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, TenantModule, User


@pytest.fixture
def module_client() -> Generator[tuple[TestClient, str, str], None, None]:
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
        tenant_a = Tenant(name="Tenant A", slug="tenant-a")
        tenant_b = Tenant(name="Tenant B", slug="tenant-b")
        session.add_all([tenant_a, tenant_b])
        session.flush()
        permission = Permission(key="modules:manage", description="Manage workspace modules")
        session.add(permission)
        session.flush()
        role = Role(tenant_id=tenant_a.id, name="Tenant Admin")
        role.permissions.append(permission)
        session.add(role)
        admin = User(tenant_id=tenant_a.id, email="admin@a.test", password_hash=hash_password("test-password-long"), display_name="Admin")
        admin.roles.append(role)
        member = User(tenant_id=tenant_a.id, email="member@a.test", password_hash=hash_password("test-password-long"), display_name="Member")
        session.add_all([admin, member])
        session.flush()
        tenant_b_entitlement = TenantModule(tenant_id=tenant_b.id, module_id="workspace.cybersecurity", enabled=True, configuration={"scope": "tenant-b"})
        session.add(tenant_b_entitlement)
        admin_token = create_access_token(user_id=admin.id, tenant_id=tenant_a.id)
        member_token = create_access_token(user_id=member.id, tenant_id=tenant_a.id)

    with TestClient(app) as client:
        yield client, admin_token, member_token
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_catalog_includes_modules_and_status(module_client):
    client, _, _ = module_client
    response = client.get("/api/v1/modules")
    assert response.status_code == 200
    assert response.json()["count"] >= 10
    assert {item["module_id"] for item in response.json()["items"]} >= {
        "workspace.developer", "workspace.cybersecurity", "workspace.healthcare"
    }


def test_tenant_admin_can_enable_available_module(module_client):
    client, admin_token, _ = module_client
    response = client.put(
        "/api/v1/tenants/me/modules/workspace.cybersecurity",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"enabled": True, "configuration": {"view": "research"}},
    )
    assert response.status_code == 200
    assert response.json()["enabled"] is True


def test_member_cannot_manage_modules(module_client):
    client, _, member_token = module_client
    response = client.put(
        "/api/v1/tenants/me/modules/workspace.cybersecurity",
        headers={"Authorization": f"Bearer {member_token}"},
        json={"enabled": True},
    )
    assert response.status_code == 403


def test_unavailable_module_cannot_be_enabled(module_client):
    client, admin_token, _ = module_client
    response = client.put(
        "/api/v1/tenants/me/modules/workspace.healthcare",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"enabled": True},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "MODULE_NOT_AVAILABLE"


def test_tenant_modules_are_isolated(module_client):
    client, admin_token, _ = module_client
    response = client.get(
        "/api/v1/tenants/me/modules",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    cyber = next(item for item in response.json()["items"] if item["module_id"] == "workspace.cybersecurity")
    assert cyber["enabled"] is False

def test_launcher_requires_authentication(module_client):
    client, _, _ = module_client
    assert client.get("/api/v1/tenants/me/launcher").status_code == 401


def test_launcher_excludes_other_tenant_and_disabled_modules(module_client):
    client, admin_token, _ = module_client
    headers = {"Authorization": f"Bearer {admin_token}"}
    response = client.get("/api/v1/tenants/me/launcher", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"items": [], "count": 0}


def test_launcher_returns_enabled_modules_without_configuration(module_client):
    client, admin_token, member_token = module_client
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    member_headers = {"Authorization": f"Bearer {member_token}"}
    path = "/api/v1/tenants/me/modules/workspace.developer"
    enabled = client.put(
        path, headers=admin_headers,
        json={"enabled": True, "configuration": {"internal": "not-for-launcher"}},
    )
    assert enabled.status_code == 200
    result = client.get("/api/v1/tenants/me/launcher", headers=member_headers)
    assert result.status_code == 200
    assert result.json()["count"] == 1
    item = result.json()["items"][0]
    assert item["module_id"] == "workspace.developer"
    assert item["status"] == "available"
    assert "configuration" not in item

    assert client.put(path, headers=admin_headers, json={"enabled": False}).status_code == 200
    assert client.get("/api/v1/tenants/me/launcher", headers=member_headers).json() == {
        "items": [], "count": 0,
    }


def test_department_directory_requires_authentication(module_client):
    client, _, _ = module_client
    assert client.get("/api/v1/tenants/me/departments").status_code == 401


def test_department_directory_reflects_only_own_tenant_entitlements(module_client):
    client, admin_token, member_token = module_client
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    member_headers = {"Authorization": f"Bearer {member_token}"}
    path = "/api/v1/tenants/me/departments"

    response = client.get(path, headers=member_headers)
    assert response.status_code == 200
    items = response.json()["items"]
    assert response.json()["count"] == 25
    assert [item["department_id"] for item in items] == [
        f"D{number:02d}" for number in range(1, 26)
    ]
    by_id = {item["department_id"]: item for item in items}
    assert by_id["D09"]["shared_workspace"]["enabled"] is False
    assert by_id["D22"]["shared_workspace"] is None
    assert all(item["domain_workflow_status"] == "planned" for item in items)

    assert client.put(
        "/api/v1/tenants/me/modules/workspace.developer",
        headers=admin_headers,
        json={"enabled": True, "configuration": {"internal": "not-for-directory"}},
    ).status_code == 200
    result = client.get(path, headers=member_headers)
    assert result.status_code == 200
    by_id = {item["department_id"]: item for item in result.json()["items"]}
    assert by_id["D08"]["shared_workspace"]["enabled"] is True
    assert by_id["D11"]["shared_workspace"]["enabled"] is True
    assert "configuration" not in by_id["D08"]["shared_workspace"]
    assert by_id["D09"]["shared_workspace"]["enabled"] is False
    assert by_id["D16"]["shared_workspace"]["status"] == "planned"


def test_department_directory_does_not_advertise_unavailable_workspace_as_enabled():
    from universal_os.catalog.departments import department_directory

    items = {item["department_id"]: item for item in department_directory({
        "workspace.healthcare", "workspace.developer", "workspace.unknown",
    })}
    assert items["D16"]["shared_workspace"]["enabled"] is False
    assert items["D08"]["shared_workspace"]["enabled"] is True
    assert items["D08"]["domain_workflow_status"] == "planned"
