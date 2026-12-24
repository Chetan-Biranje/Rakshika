"""Material ledger protects allocated and held stock."""
BASE = "/api/v1/fabrication/work-orders"


def test_material_issue_return_and_reservation_floor(department_client):
    client, headers = department_client
    manager = headers["manager"]
    store = headers["fabrication_store"]
    sales = headers["sales_manager"]
    order = client.post(BASE, headers=manager, json={
        "reference": "MAT-ORDER", "site_code": "SITE-01", "title": "Synthetic fabrication",
        "planned_date": "2026-12-02", "target_quantity": 10,
    })
    assert order.status_code == 201
    path = BASE + "/" + order.json()["id"]
    assert client.post(path + "/decision", headers=headers["approver"], json={
        "decision": "approved", "expected_version": 1,
    }).status_code == 200
    assert client.post(path + "/start", headers=manager, json={"expected_version": 2}).status_code == 200
    stock = client.post("/api/v1/business/inventory", headers=sales,
                        json={"sku": "MAT-01", "name": "Synthetic material"})
    assert stock.status_code == 201
    stock_id = stock.json()["id"]
    assert client.post(f"/api/v1/business/inventory/{stock_id}/adjustments", headers=sales, json={
        "delta": 10, "expected_version": 1, "reason": "Opening stock",
    }).status_code == 200
    location = client.post("/api/v1/warehouse/locations", headers=sales,
                           json={"code": "MAT-WH", "name": "Synthetic warehouse"})
    assert location.status_code == 201
    assert client.post("/api/v1/warehouse/movements", headers=sales, json={
        "reference": "MAT-ALLOCATE", "inventory_id": stock_id,
        "destination_location_id": location.json()["id"], "quantity": 2,
        "expected_stock_version": 2,
    }).status_code == 201
    customer = client.post("/api/v1/shared/customers", headers=sales,
                           json={"name": "Synthetic buyer"})
    assert customer.status_code == 201
    sale = client.post("/api/v1/erp/sales-orders", headers=sales, json={
        "reference": "MAT-SALE", "customer_id": customer.json()["id"], "order_date": "2026-12-02",
        "lines": [{"inventory_id": stock_id, "quantity": 3, "unit_price_minor": 100}],
    })
    assert sale.status_code == 201
    sale_path = "/api/v1/erp/sales-orders/" + sale.json()["id"]
    assert client.post(sale_path + "/decision", headers=headers["sales_approver"],
                       json={"decision": "approved"}).status_code == 200
    assert client.post(sale_path + "/reserve", headers=sales,
                       json={"expected_versions": {stock_id: 3}}).status_code == 201
    materials = path + "/materials"
    issue = {"reference": "MAT-ISSUE", "inventory_id": stock_id, "quantity": 5,
             "expected_version": 3, "expected_stock_version": 4}
    for actor in (manager, sales, headers["member"]):
        assert client.post(materials + "/issue", headers=actor, json=issue).status_code == 403
    assert client.post(materials + "/issue", headers=headers["other"], json=issue).status_code == 404
    assert client.post(materials + "/issue", headers=store,
                       json={**issue, "quantity": 6}).status_code == 409
    issued = client.post(materials + "/issue", headers=store, json=issue)
    assert issued.status_code == 201
    assert issued.json()["stock"]["quantity"] == 5
    assert issued.json()["order"]["version"] == 4
    issue_id = issued.json()["movement"]["id"]
    assert client.post(materials + "/issue", headers=store, json=issue).status_code == 409
    returned = {"reference": "MAT-RETURN", "issue_id": issue_id, "quantity": 2,
                "expected_version": 4, "expected_stock_version": 5}
    assert client.post(materials + "/return", headers=store,
                       json={**returned, "quantity": 6}).status_code == 409
    result = client.post(materials + "/return", headers=store, json=returned)
    assert result.status_code == 201
    assert result.json()["stock"]["quantity"] == 7
    assert result.json()["order"]["version"] == 5
    assert client.post(materials + "/return", headers=store, json={
        **returned, "reference": "MAT-OVER-RETURN", "quantity": 4,
        "expected_version": 5, "expected_stock_version": 6,
    }).status_code == 409
    # Fresh versions must not allow reuse of an immutable transfer reference.
    assert client.post(materials + "/return", headers=store, json={
        **returned, "quantity": 1, "expected_version": 5, "expected_stock_version": 6,
    }).status_code == 409
    ledger = client.get(materials, headers=store).json()
    assert len(ledger["items"]) == 2
    assert ledger["order"]["version"] == 5
    stock_state = client.get(f"/api/v1/warehouse/reconciliation/{stock_id}", headers=sales).json()
    assert (stock_state["total_quantity"], stock_state["allocated_quantity"],
            stock_state["reserved_quantity"], stock_state["available_quantity"],
            stock_state["stock_version"]) == (7, 2, 3, 2, 6)
    assert stock_state["consistent"] is True
