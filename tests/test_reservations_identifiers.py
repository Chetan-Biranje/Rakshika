"""Identifier scope and reservation input contracts (synthetic fixtures)."""
import pytest
from pydantic import ValidationError

from universal_os.api.erp_routes import Dispatch
from universal_os.api.warehouse_routes import IdentifierCreate


@pytest.mark.parametrize("value", ["", "https://example.test", "<script>", "a" * 129])
def test_identifier_rejects_unsupported_values(value):
    with pytest.raises(ValidationError):
        IdentifierCreate(inventory_id="synthetic", kind="qr", value=value)


def test_identifier_scope_and_uniqueness(department_client):
    client, headers = department_client
    manager = headers["sales_manager"]
    root = "/api/v1/warehouse"
    item = client.post("/api/v1/business/inventory", headers=manager,
                       json={"sku": "SCAN-01", "name": "Synthetic stock"})
    assert item.status_code == 201
    body = {"inventory_id": item.json()["id"], "kind": "barcode", "value": "0012345"}
    assert client.post(root + "/identifiers", headers=manager, json=body).status_code == 201
    assert client.post(root + "/identifiers", headers=manager, json=body).status_code == 409
    path = root + "/identifier-lookup?value=0012345"
    assert client.get(path, headers=manager).json()["inventory"]["id"] == item.json()["id"]
    assert client.get(path, headers=headers["other"]).status_code == 404
    assert client.get(path, headers=headers["member"]).status_code == 403


@pytest.mark.parametrize("versions", [{}, {"item": True}, {"item": 0}, {"item": "2"}])
def test_reservation_reuses_strict_stock_version_contract(versions):
    with pytest.raises(ValidationError):
        Dispatch(expected_versions=versions)


def test_reservation_protects_stock_and_consumes_once(department_client):
    client, headers = department_client
    sales = headers["sales_manager"]
    approver = headers["sales_approver"]
    customer = client.post("/api/v1/shared/customers", headers=sales,
                           json={"name": "Synthetic buyer"})
    assert customer.status_code == 201
    stock = client.post("/api/v1/business/inventory", headers=sales,
                        json={"sku": "HOLD-01", "name": "Synthetic material"})
    assert stock.status_code == 201
    stock_id = stock.json()["id"]
    adjust = f"/api/v1/business/inventory/{stock_id}/adjustments"
    assert client.post(adjust, headers=sales, json={
        "delta": 10, "expected_version": 1, "reason": "Opening stock",
    }).status_code == 200
    orders = "/api/v1/erp/sales-orders"

    def approved_order(reference, quantity):
        response = client.post(orders, headers=sales, json={
            "reference": reference, "customer_id": customer.json()["id"],
            "order_date": "2026-12-02",
            "lines": [{"inventory_id": stock_id, "quantity": quantity, "unit_price_minor": 100}],
        })
        assert response.status_code == 201
        path = orders + "/" + response.json()["id"]
        assert client.post(path + "/decision", headers=approver,
                           json={"decision": "approved"}).status_code == 200
        return path

    first = approved_order("HOLD-ORDER-A", 6)
    second = approved_order("HOLD-ORDER-B", 5)
    third = approved_order("HOLD-ORDER-C", 4)

    def versions(version):
        return {"expected_versions": {stock_id: version}}

    reconcile = f"/api/v1/warehouse/reconciliation/{stock_id}"
    assert client.post(first + "/reserve", headers=headers["member"], json=versions(2)).status_code == 403
    assert client.post(first + "/reserve", headers=headers["other"], json=versions(2)).status_code == 404
    assert client.post(first + "/reserve", headers=sales, json=versions(2)).status_code == 201
    assert client.post(first + "/reserve", headers=sales, json=versions(3)).status_code == 409
    assert client.post(second + "/reserve", headers=sales, json=versions(3)).status_code == 409
    assert client.post(second + "/dispatch", headers=sales, json=versions(3)).status_code == 409
    assert client.post(adjust, headers=sales, json={
        "delta": -5, "expected_version": 3, "reason": "Would consume held stock",
    }).status_code == 409
    location = client.post("/api/v1/warehouse/locations", headers=sales,
                           json={"code": "HOLD-WH", "name": "Synthetic warehouse"})
    assert location.status_code == 201
    assert client.post("/api/v1/warehouse/movements", headers=sales, json={
        "reference": "HOLD-ALLOCATE", "inventory_id": stock_id,
        "destination_location_id": location.json()["id"],
        "quantity": 5, "expected_stock_version": 3,
    }).status_code == 409
    current = client.get(reconcile, headers=sales).json()
    assert (current["stock_version"], current["reserved_quantity"], current["available_quantity"]) == (3, 6, 4)
    assert client.post(third + "/reserve", headers=sales, json=versions(3)).status_code == 201
    assert client.post(third + "/release-reservation", headers=sales, json=versions(4)).status_code == 200
    assert client.post(third + "/release-reservation", headers=sales, json=versions(5)).status_code == 409
    assert client.post(first + "/dispatch", headers=sales, json=versions(4)).status_code == 409
    assert client.post(first + "/dispatch", headers=sales, json=versions(5)).status_code == 200
    assert client.post(first + "/dispatch", headers=sales, json=versions(6)).status_code == 409
    assert client.get(first + "/reservations", headers=sales).json()["items"][0]["status"] == "consumed"
    final = client.get(reconcile, headers=sales).json()
    assert (final["total_quantity"], final["reserved_quantity"], final["available_quantity"]) == (4, 0, 4)
    assert final["stock_version"] == 6
    assert final["consistent"] is True
