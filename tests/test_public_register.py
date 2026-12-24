"""Tests for public self-service registration and strict tenant isolation."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.config import get_settings
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base


def _make_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app()

    def _override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override_session
    return TestClient(app)


def test_public_register_creates_isolated_workspaces(monkeypatch):
    monkeypatch.setenv("ALLOW_PUBLIC_SIGNUP", "true")
    get_settings.cache_clear()
    client = _make_client()

    r1 = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Alice Researcher", "email": "alice@example.org", "password": "StrongPassword123!"},
    )
    assert r1.status_code == 201, r1.text
    t1 = r1.json()["access_token"]
    h1 = {"Authorization": f"Bearer {t1}"}

    r2 = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Bob Scientist", "email": "bob@example.org", "password": "AnotherStrongPassword123!"},
    )
    assert r2.status_code == 201, r2.text
    t2 = r2.json()["access_token"]
    h2 = {"Authorization": f"Bearer {t2}"}

    # Alice creates a project; Bob must NOT see it (strict tenant isolation)
    created = client.post("/api/v1/research/projects", json={"title": "Alice Secret Study"}, headers=h1)
    assert created.status_code == 201, created.text

    bob_list = client.get("/api/v1/research/projects", headers=h2)
    assert bob_list.status_code == 200
    assert bob_list.json()["items"] == []

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Alice Again", "email": "ALICE@example.org", "password": "StrongPassword123!"},
    )
    assert dup.status_code == 409


def test_public_register_validates_password_and_toggle(monkeypatch):
    monkeypatch.setenv("ALLOW_PUBLIC_SIGNUP", "true")
    get_settings.cache_clear()
    client = _make_client()

    short = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Short Pw", "email": "short@example.org", "password": "short"},
    )
    assert short.status_code == 422

    monkeypatch.setenv("ALLOW_PUBLIC_SIGNUP", "false")
    get_settings.cache_clear()
    disabled = client.post(
        "/api/v1/auth/register",
        json={"display_name": "Locked Out", "email": "locked@example.org", "password": "StrongPassword123!"},
    )
    assert disabled.status_code == 403
    assert client.get("/api/v1/auth/signup/status").json() == {"enabled": False}
    get_settings.cache_clear()
