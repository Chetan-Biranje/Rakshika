from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import hash_password, verify_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
        tenant = Tenant(name="Example Org", slug="example-org")
        session.add(tenant)
        session.flush()
        role = Role(tenant_id=tenant.id, name="Reader")
        permission = Permission(key="products:read", description="Read product catalog")
        session.add_all([role, permission])
        session.flush()
        role.permissions.append(permission)
        user = User(
            tenant_id=tenant.id,
            email="admin@example.com",
            password_hash=hash_password("correct-horse-battery"),
            display_name="Example Admin",
        )
        user.roles.append(role)
        session.add(user)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_password_hash_is_not_plaintext_and_verifies():
    hashed = hash_password("correct-horse-battery")
    assert hashed != "correct-horse-battery"
    assert verify_password("correct-horse-battery", hashed)
    assert not verify_password("wrong-password", hashed)


def test_password_policy_requires_twelve_characters():
    with pytest.raises(ValueError):
        hash_password("short")


def test_login_and_authenticated_profile(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_slug": "example-org",
            "email": "admin@example.com",
            "password": "correct-horse-battery",
        },
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    profile = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["email"] == "admin@example.com"
    assert profile.json()["roles"] == ["Reader"]


def test_login_rejects_wrong_password(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_slug": "example-org",
            "email": "admin@example.com",
            "password": "wrong-password",
        },
    )
    assert response.status_code == 401


def test_login_requires_correct_tenant_slug(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "tenant_slug": "another-org",
            "email": "admin@example.com",
            "password": "correct-horse-battery",
        },
    )
    assert response.status_code == 401


def test_profile_rejects_missing_token(client: TestClient):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401


def test_logout_revokes_only_current_access_token(client: TestClient):
    payload = {"tenant_slug": "example-org", "email": "admin@example.com",
               "password": "correct-horse-battery"}
    first = client.post("/api/v1/auth/login", json=payload).json()["access_token"]
    second = client.post("/api/v1/auth/login", json=payload).json()["access_token"]
    headers = {"Authorization": f"Bearer {first}"}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second}"}).status_code == 200


def _login(client):
    response = client.post("/api/v1/auth/login", json={
        "tenant_slug": "example-org", "email": "admin@example.com",
        "password": "correct-horse-battery"})
    assert response.status_code == 200
    return response.json()


def test_refresh_rotates_and_replay_revokes_session(client):
    initial = _login(client)
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": initial["refresh_token"]})
    assert response.status_code == 200
    rotated = response.json()
    assert rotated["refresh_token"] != initial["refresh_token"]
    assert rotated["session_id"] == initial["session_id"]
    headers = {"Authorization": "Bearer " + rotated["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": initial["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rotated["refresh_token"]}).status_code == 401


def test_logout_revokes_refresh_and_other_access_tokens_in_same_session(client):
    initial = _login(client)
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": initial["refresh_token"]}).json()
    assert client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer " + initial["access_token"]}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + rotated["access_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rotated["refresh_token"]}).status_code == 401


def test_session_listing_and_revocation(client):
    first = _login(client)
    second = _login(client)
    headers = {"Authorization": "Bearer " + first["access_token"]}
    sessions = client.get("/api/v1/auth/sessions", headers=headers).json()["items"]
    assert {item["id"] for item in sessions} == {first["session_id"], second["session_id"]}
    assert all("refresh_token" not in item for item in sessions)
    assert client.delete("/api/v1/auth/sessions/" + second["session_id"], headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + second["access_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200


def test_unknown_refresh_does_not_revoke_existing_session(client):
    initial = _login(client)
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid" * 8}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + initial["access_token"]}).status_code == 200
