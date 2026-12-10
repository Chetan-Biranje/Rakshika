"""Fabrication work order authorization and progress regression tests."""
import pytest

BASE = "/api/v1/fabrication/work-orders"
ORDER = {
    "reference": "FAB-001", "site_code": "SITE-01",
    "title": "Synthetic frame assembly", "planned_date": "2026-12-02",
    "target_quantity": 10,
}


def test_work_order_lifecycle(department_client):
    client, headers = department_client
    manager = headers["manager"]
    approver = headers["approver"]
    other = headers["other"]
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers=headers["member"]).status_code == 403
    assert client.post(BASE, headers=headers["member"], json=ORDER).status_code == 403
    created = client.post(BASE, headers=manager, json=ORDER)
    assert created.status_code == 201
    item = created.json()
    assert item["status"] == "submitted"
    assert item["completed_quantity"] == 0
    assert item["version"] == 1
    assert client.post(BASE, headers=manager, json=ORDER).status_code == 409
    assert client.post(BASE, headers=manager, json={**ORDER, "reference": "fab-001"}).status_code == 422
    assert client.get(BASE, headers=other).json()["items"] == []
    path = BASE + "/" + item["id"]

    def post(suffix, actor, **body):
        return client.post(path + "/" + suffix, headers=actor, json=body)

    assert post("decision", manager, decision="approved", expected_version=1).status_code == 403
    assert post("decision", other, decision="approved", expected_version=1).status_code == 404
    assert post("start", manager, expected_version=1).status_code == 409
    assert post("decision", approver, decision="approved", expected_version=1).status_code == 200
    assert post("decision", approver, decision="rejected", expected_version=2).status_code == 409
    assert post("start", manager, expected_version=1).status_code == 409
    started = post("start", manager, expected_version=2)
    assert started.status_code == 200
    assert started.json()["version"] == 3
    assert post("progress", other, quantity=1, expected_version=3).status_code == 404
    assert post("progress", manager, quantity=11, expected_version=3).status_code == 409
    partial = post("progress", manager, quantity=4, expected_version=3)
    assert partial.status_code == 200
    assert partial.json()["completed_quantity"] == 4
    assert partial.json()["status"] == "in_progress"
    assert post("progress", manager, quantity=4, expected_version=3).status_code == 409
    done = post("progress", manager, quantity=6, expected_version=4)
    assert done.status_code == 200
    assert done.json()["completed_quantity"] == 10
    assert done.json()["status"] == "completed"
    assert done.json()["version"] == 5
    assert post("progress", manager, quantity=1, expected_version=5).status_code == 409


@pytest.mark.parametrize("quantity", [0, -1, True, "10", 1000001])
def test_invalid_work_order_quantities(department_client, quantity):
    client, headers = department_client
    response = client.post(BASE, headers=headers["manager"], json={
        **ORDER, "target_quantity": quantity,
    })
    assert response.status_code == 422


def test_rejected_order_cannot_start(department_client):
    client, headers = department_client
    created = client.post(BASE, headers=headers["manager"], json=ORDER)
    assert created.status_code == 201
    path = BASE + "/" + created.json()["id"]
    decision = client.post(path + "/decision", headers=headers["approver"],
                           json={"decision": "rejected", "expected_version": 1})
    assert decision.status_code == 200
    assert client.post(path + "/start", headers=headers["manager"],
                       json={"expected_version": 2}).status_code == 409
