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


def test_request_id_is_forwarded_only_when_valid():
    from uuid import UUID

    valid = "a" * 128
    response = client.get("/health/live", headers={"X-Request-ID": valid})
    assert response.headers["X-Request-ID"] == valid

    for invalid in ("a" * 129, "contains whitespace"):
        response = client.get("/health/live", headers={"X-Request-ID": invalid})
        assert UUID(response.headers["X-Request-ID"]).version == 4


def test_cors_allows_bearer_header_without_credentials():
    response = client.options("/api/v1/auth/me", headers={
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "authorization" in response.headers["Access-Control-Allow-Headers"].lower()
    assert "Access-Control-Allow-Credentials" not in response.headers
