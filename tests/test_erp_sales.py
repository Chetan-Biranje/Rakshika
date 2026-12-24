"""ERP sales validation and transactional dispatch regression cases."""
from datetime import date

import pytest
from pydantic import ValidationError

from universal_os.api.erp_routes import Dispatch, OrderCreate


def test_order_rejects_duplicate_inventory_lines():
    line = {"inventory_id": "item", "quantity": 1, "unit_price_minor": 100}
    with pytest.raises(ValidationError):
        OrderCreate(reference="SO-01", customer_id="customer", order_date=date(2026, 12, 1),
                    lines=[line, line])


@pytest.mark.parametrize("version", [0, -1, True, 1.5, "1", 2147483647])
def test_dispatch_rejects_invalid_versions(version):
    with pytest.raises(ValidationError):
        Dispatch(expected_versions={"item": version})


def test_sales_requires_department_authorization(department_client):
    client, headers = department_client
    path = "/api/v1/erp/sales-orders"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers["member"]).status_code == 403


def test_dispatch_rolls_back_all_lines_on_stock_conflict(department_client):
    client, headers = department_client
    sales = headers["sales_manager"]
    approver = headers["sales_approver"]
    customer = client.post("/api/v1/shared/customers", headers=sales, json={
        "name": "Synthetic customer",
    }).json()
    stocks = []
    for sku, quantity in [("TEST-A", 5), ("TEST-B", 1)]:
        created = client.post("/api/v1/business/inventory", headers=sales, json={
            "sku": sku, "name": sku,
        })
        assert created.status_code == 201
        stock = created.json()
        changed = client.post(f"/api/v1/business/inventory/{stock['id']}/adjustments",
                              headers=sales, json={"delta": quantity, "expected_version": 1,
                                                   "reason": "Synthetic opening stock"})
        assert changed.status_code == 200
        stocks.append(changed.json())
    body = {"reference": "SO-TEST", "customer_id": customer["id"], "order_date": "2026-12-01",
            "lines": [{"inventory_id": stock["id"], "quantity": 2, "unit_price_minor": 100}
                      for stock in stocks]}
    path = "/api/v1/erp/sales-orders"
    response = client.post(path, headers=sales, json=body)
    assert response.status_code == 201
    order = response.json()
    decision = f"{path}/{order['id']}/decision"
    assert client.post(decision, headers=sales, json={"decision": "approved"}).status_code == 403
    assert client.post(decision, headers=approver, json={"decision": "approved"}).status_code == 200
    dispatch = f"{path}/{order['id']}/dispatch"
    assert client.post(dispatch, headers=sales, json={
        "expected_versions": {stock["id"]: stock["version"] for stock in stocks},
    }).status_code == 409
    current = client.get("/api/v1/business/inventory", headers=sales).json()["items"]
    by_id = {item["id"]: item for item in current}
    assert all(by_id[stock["id"]]["quantity"] == stock["quantity"] and
               by_id[stock["id"]]["version"] == stock["version"] for stock in stocks)
    orders = client.get(path, headers=sales).json()["items"]
    assert next(item for item in orders if item["id"] == order["id"])["status"] == "approved"
    restocked = client.post(f"/api/v1/business/inventory/{stocks[1]['id']}/adjustments",
                            headers=sales, json={"delta": 2, "expected_version": stocks[1]["version"],
                                                 "reason": "Synthetic replenishment"})
    assert restocked.status_code == 200
    versions = {stocks[0]["id"]: stocks[0]["version"], stocks[1]["id"]: restocked.json()["version"]}
    assert client.post(dispatch, headers=sales, json={"expected_versions": versions}).status_code == 200
    assert client.post(dispatch, headers=sales, json={"expected_versions": versions}).status_code == 409
