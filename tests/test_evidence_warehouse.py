"""Evidence validation and warehouse authorization regression cases."""
import pytest
from pydantic import ValidationError

from universal_os.api.evidence_routes import EvidenceInput, cipher
from fastapi import HTTPException


@pytest.mark.parametrize("data", [
    {"notice_acknowledged": False, "latitude": 18, "longitude": 73},
    {"notice_acknowledged": True, "latitude": 18},
    {"notice_acknowledged": True, "latitude": 91, "longitude": 73},
    {"notice_acknowledged": True},
])
def test_evidence_rejects_invalid_input(data):
    with pytest.raises(ValidationError):
        EvidenceInput(**data)


def test_evidence_is_disabled_without_explicit_configuration(monkeypatch):
    monkeypatch.delenv("ATTENDANCE_EVIDENCE_ENABLED", raising=False)
    with pytest.raises(HTTPException) as error:
        cipher()
    assert error.value.status_code == 503


def test_warehouse_location_and_placement_scope(department_client):
    client, headers = department_client
    manager = headers["sales_manager"]
    root = "/api/v1/warehouse"
    assert client.get(root + "/locations").status_code == 401
    assert client.get(root + "/locations", headers=headers["member"]).status_code == 403
    locations = []
    for code in ("SYN-A", "SYN-B"):
        response = client.post(root + "/locations", headers=manager, json={"code": code, "name": code})
        assert response.status_code == 201
        locations.append(response.json())
    stock = client.post("/api/v1/business/inventory", headers=manager,
                        json={"sku": "SYN-STOCK", "name": "Synthetic stock"})
    assert stock.status_code == 201
    body = {"inventory_id": stock.json()["id"], "location_id": locations[0]["id"]}
    placement = client.post(root + "/placements", headers=manager, json=body)
    assert placement.status_code == 201
    assert client.post(root + "/placements", headers=manager, json=body).status_code == 409
    assert client.get(root + "/placements", headers=headers["other"]).json()["items"] == []
    path = root + "/placements/" + placement.json()["id"]
    change = {"location_id": locations[1]["id"], "expected_version": 1}
    assert client.patch(path, headers=headers["other"], json=change).status_code == 404
    assert client.patch(path, headers=manager, json=change).status_code == 200
    assert client.patch(path, headers=manager, json=change).status_code == 409
