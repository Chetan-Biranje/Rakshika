# ruff: noqa: I001
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from universal_os.main import create_app


client = TestClient(create_app())


def test_liveness():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers.get("x-request-id")


def test_readiness_checks_database_but_does_not_claim_production_ready(monkeypatch):
    from sqlalchemy import create_engine

    engine = create_engine("sqlite://")
    monkeypatch.setattr("universal_os.main.get_engine", lambda: engine)
    try:
        response = client.get("/health/ready")
        assert response.status_code == 200
        payload = response.json()
        assert payload["checks"]["database"] == "ok"
        assert payload["checks"]["queue"] == "not_configured"
        assert payload["production_ready"] is False
    finally:
        engine.dispose()


@pytest.mark.parametrize("failure_at", ["connect", "context_entry"])
def test_readiness_returns_503_when_database_unavailable(monkeypatch, failure_at):
    from sqlalchemy.exc import SQLAlchemyError

    engine = MagicMock()
    failure = engine.connect if failure_at == "connect" else engine.connect.return_value.__enter__
    failure.side_effect = SQLAlchemyError("db unavailable")
    monkeypatch.setattr("universal_os.main.get_engine", lambda: engine)

    response = client.get("/health/ready")
    failure.assert_called_once_with()
    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["checks"]["database"] == "unavailable"
    assert payload["production_ready"] is False


def test_product_catalog():
    response = client.get("/api/v1/products")
    assert response.status_code == 200
    assert response.json()["count"] >= 1


def test_unknown_product_is_404():
    response = client.get("/api/v1/products/unknown.product")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "RESOURCE_NOT_FOUND"
