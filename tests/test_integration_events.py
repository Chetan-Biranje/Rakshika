"""Integration leases, retry limits, scope and minimal payload contract."""
from datetime import timedelta
from uuid import uuid4

from universal_os.api import integration_event_routes
from universal_os.models import utc_now

BASE = "/api/v1/integrations/events"


def create_order(client, headers, reference):
    response = client.post("/api/v1/fabrication/work-orders", headers=headers, json={
        "reference": reference, "site_code": "SYN-SITE", "title": "Synthetic order",
        "planned_date": "2026-12-02", "target_quantity": 2,
    })
    assert response.status_code == 201


def test_event_scope_and_acknowledgement(department_client, monkeypatch):
    client, headers = department_client
    worker = headers["event_consumer"]
    second = headers["event_consumer_two"]
    create_order(client, headers["manager"], "EVENT-01")
    assert client.post(BASE + "/claim").status_code == 401
    assert client.post(BASE + "/claim", headers=headers["manager"]).status_code == 403
    assert client.post(BASE + "/claim", headers=headers["event_consumer_no_department"]).status_code == 403
    assert client.post(BASE + "/claim", headers=headers["foreign_consumer"]).json()["event"] is None
    claimed = client.post(BASE + "/claim", headers=worker)
    assert claimed.status_code == 200
    event = claimed.json()["event"]
    assert event["action"] == "fabrication.order.submit"
    assert event["attempt"] == 1
    assert set(event) == {"id", "action", "created_at", "attempt", "lease_id", "lease_seconds"}
    assert client.post(BASE + "/claim", headers=second).json()["event"] is None
    ack = BASE + "/" + event["id"] + "/ack"
    lease = {"lease_id": event["lease_id"]}
    assert client.post(ack, headers=headers["foreign_consumer"], json=lease).status_code == 404
    assert client.post(ack, headers=second, json=lease).status_code == 409
    assert client.post(ack, headers=worker, json={"lease_id": str(uuid4())}).status_code == 409
    now = utc_now()
    monkeypatch.setattr(integration_event_routes, "utc_now", lambda: now + timedelta(minutes=3))
    assert client.post(ack, headers=worker, json=lease).status_code == 409
    retry = client.post(BASE + "/claim", headers=second).json()["event"]
    assert retry["id"] == event["id"]
    assert retry["attempt"] == 2
    assert retry["lease_id"] != event["lease_id"]
    assert client.post(ack, headers=worker, json=lease).status_code == 409
    new_lease = {"lease_id": retry["lease_id"]}
    assert client.post(ack, headers=second, json=new_lease).json()["acknowledged"] is True
    assert client.post(ack, headers=second, json=new_lease).json()["acknowledged"] is True
    assert client.post(BASE + "/claim", headers=worker).json()["event"] is None


def test_retry_limit_and_duplicate_transaction_rollback(department_client, monkeypatch):
    client, headers = department_client
    worker = headers["event_consumer"]
    create_order(client, headers["manager"], "EVENT-02")
    duplicate = client.post("/api/v1/fabrication/work-orders", headers=headers["manager"], json={
        "reference": "EVENT-02", "site_code": "SYN-SITE", "title": "Duplicate synthetic order",
        "planned_date": "2026-12-02", "target_quantity": 2,
    })
    assert duplicate.status_code == 409
    now = utc_now()
    event_id = None
    for attempt in range(1, 6):
        monkeypatch.setattr(integration_event_routes, "utc_now",
                            lambda: now + timedelta(minutes=3 * attempt))
        event = client.post(BASE + "/claim", headers=worker).json()["event"]
        assert event["attempt"] == attempt
        event_id = event_id or event["id"]
        assert event["id"] == event_id
    monkeypatch.setattr(integration_event_routes, "utc_now", lambda: now + timedelta(minutes=18))
    assert client.get(BASE + "/blocked-count", headers=worker).json()["blocked"] == 1
    assert client.post(BASE + "/claim", headers=worker).json()["event"] is None
    assert client.get(BASE + "/blocked-count", headers=headers["foreign_consumer"]).json()["blocked"] == 0
