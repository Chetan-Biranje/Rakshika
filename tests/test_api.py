# ruff: noqa: I001
from fastapi.testclient import TestClient

from universal_os.main import create_app


client = TestClient(create_app())


def test_liveness():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers.get("x-request-id")


def test_readiness_checks_database_but_does_not_claim_production_ready():
    response = client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["checks"]["database"] == "ok"
    assert payload["checks"]["queue"] == "not_configured"
    assert payload["production_ready"] is False


def test_product_catalog():
    response = client.get("/api/v1/products")
    assert response.status_code == 200
    assert response.json()["count"] >= 1


def test_unknown_product_is_404():
    response = client.get("/api/v1/products/unknown.product")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "RESOURCE_NOT_FOUND"
