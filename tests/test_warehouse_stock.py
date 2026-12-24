"""Warehouse allocation and aggregate stock consistency contracts."""
import pytest
from pydantic import ValidationError

from universal_os.api.warehouse_routes import MovementCreate


@pytest.mark.parametrize("source,destination", [(None, None), ("same", "same")])
def test_movement_requires_distinct_locations(source, destination):
    with pytest.raises(ValidationError):
        MovementCreate(reference="MOV-01", inventory_id="synthetic", quantity=1,
                       source_location_id=source, destination_location_id=destination,
                       expected_stock_version=1)


def test_warehouse_allocation_conserves_quantity(department_client):
    client, headers = department_client
    manager = headers["sales_manager"]
    root = "/api/v1/warehouse"
    locations = []
    for code in ("WH-A", "WH-B"):
        response = client.post(root + "/locations", headers=manager, json={"code": code, "name": code})
        assert response.status_code == 201
        locations.append(response.json()["id"])
    created = client.post("/api/v1/business/inventory", headers=manager,
                          json={"sku": "WH-TEST", "name": "Synthetic stock"})
    assert created.status_code == 201
    stock_id = created.json()["id"]
    adjustment = f"/api/v1/business/inventory/{stock_id}/adjustments"
    assert client.post(adjustment, headers=manager, json={
        "delta": 10, "expected_version": 1, "reason": "Synthetic initial stock",
    }).status_code == 200
    path = root + "/reconciliation/" + stock_id
    move = {"reference": "MOVE-A", "inventory_id": stock_id, "quantity": 6,
            "destination_location_id": locations[0], "expected_stock_version": 2}
    assert client.post(root + "/movements", headers=manager, json=move).status_code == 201
    assert client.post(root + "/movements", headers=manager, json=move).status_code == 409
    assert client.get(path, headers=headers["other"]).status_code == 404
    assert client.get(path, headers=headers["member"]).status_code == 403
    result = client.get(path, headers=manager).json()
    assert result["total_quantity"] == 10
    assert result["allocated_quantity"] == 6
    assert result["unallocated_quantity"] == 4
    assert result["stock_version"] == 3
    assert client.post(adjustment, headers=manager, json={
        "delta": -5, "expected_version": 3, "reason": "Cannot remove allocated stock",
    }).status_code == 409
    assert client.post(root + "/movements", headers=manager, json={
        **move, "reference": "MOVE-B", "source_location_id": locations[0],
        "destination_location_id": locations[1], "quantity": 7, "expected_stock_version": 3,
    }).status_code == 409
    assert client.get(path, headers=manager).json()["stock_version"] == 3
    assert client.post(root + "/movements", headers=manager, json={
        **move, "reference": "MOVE-C", "source_location_id": locations[0],
        "destination_location_id": locations[1], "quantity": 2, "expected_stock_version": 3,
    }).status_code == 201
    balances = client.get(root + "/balances", headers=manager).json()["items"]
    assert {row["location_id"]: row["quantity"] for row in balances} == {
        locations[0]: 4, locations[1]: 2,
    }
    assert client.post(root + "/movements", headers=manager, json={
        **move, "reference": "MOVE-D", "source_location_id": locations[1],
        "destination_location_id": None, "quantity": 2, "expected_stock_version": 4,
    }).status_code == 201
    assert client.post(adjustment, headers=manager, json={
        "delta": -6, "expected_version": 5, "reason": "Synthetic withdrawal",
    }).status_code == 200
    final = client.get(path, headers=manager).json()
    assert final["total_quantity"] == final["allocated_quantity"] == 4
    assert final["unallocated_quantity"] == 0
    assert final["consistent"] is True
