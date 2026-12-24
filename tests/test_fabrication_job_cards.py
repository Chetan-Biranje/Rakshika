"""Job-card allocation and atomic parent progress contracts."""
BASE = "/api/v1/fabrication/work-orders"


def test_job_card_quantity_and_scope(department_client):
    client, headers = department_client
    manager, approver, other = (headers[key] for key in ("manager", "approver", "other"))
    created = client.post(BASE, headers=manager, json={
        "reference": "JC-ORDER", "site_code": "SITE-01", "title": "Synthetic assembly",
        "planned_date": "2026-12-02", "target_quantity": 10,
    })
    assert created.status_code == 201
    path = BASE + "/" + created.json()["id"]
    cards = path + "/job-cards"

    def add(reference, quantity, version, actor=manager):
        return client.post(cards, headers=actor, json={
            "reference": reference, "operation": "Frame assembly", "team_code": "TEAM-A",
            "target_quantity": quantity, "expected_version": version,
        })

    assert add("JC-A", 6, 1).status_code == 409
    assert client.post(path + "/decision", headers=approver, json={
        "decision": "approved", "expected_version": 1,
    }).status_code == 200
    assert add("JC-A", 6, 2, other).status_code == 404
    first = add("JC-A", 6, 2)
    assert first.status_code == 201
    a = cards + "/" + first.json()["card"]["id"]
    assert add("JC-B", 5, 3).status_code == 409
    assert add("JC-A", 4, 3).status_code == 409
    second = add("JC-B", 4, 3)
    assert second.status_code == 201
    b = cards + "/" + second.json()["card"]["id"]
    assert client.get(cards, headers=other).status_code == 404
    assert client.get(cards, headers=headers["member"]).status_code == 403
    assert client.post(path + "/start", headers=manager, json={"expected_version": 4}).status_code == 200

    def change(card, suffix, version, card_version, actor=manager, **extra):
        return client.post(card + "/" + suffix, headers=actor, json={
            "expected_version": version, "expected_card_version": card_version, **extra,
        })

    assert client.post(path + "/progress", headers=manager, json={
        "quantity": 1, "expected_version": 5,
    }).status_code == 409
    assert change(a, "start", 5, 1, other).status_code == 404
    assert change(a, "start", 5, 1).status_code == 200
    assert change(a, "progress", 6, 2, quantity=7).status_code == 409
    partial = change(a, "progress", 6, 2, quantity=2)
    assert partial.status_code == 200
    assert partial.json()["order"]["completed_quantity"] == 2
    assert partial.json()["card"]["completed_quantity"] == 2
    assert change(a, "progress", 7, 2, quantity=2).status_code == 409
    done = change(a, "progress", 7, 3, quantity=4)
    assert done.status_code == 200
    assert done.json()["card"]["status"] == "completed"
    assert done.json()["order"]["status"] == "in_progress"
    assert change(b, "start", 8, 1).status_code == 200
    final = change(b, "progress", 9, 2, quantity=4)
    assert final.status_code == 200
    assert final.json()["order"]["completed_quantity"] == 10
    assert final.json()["order"]["status"] == "completed"
    assert final.json()["order"]["version"] == 10
    assert change(b, "progress", 10, 3, quantity=1).status_code == 409
    listing = client.get(cards, headers=manager).json()
    assert sum(card["completed_quantity"] for card in listing["items"]) == 10
