"""Quality inspection history, independent review and reinspection."""
BASE = "/api/v1/fabrication/work-orders"


def test_quality_review_and_reinspection(department_client):
    client, headers = department_client
    manager = headers["manager"]
    inspector = headers["quality_inspector"]
    reviewer = headers["quality_reviewer"]
    created = client.post(BASE, headers=manager, json={
        "reference": "QC-ORDER", "site_code": "SITE-01", "title": "Synthetic assembly",
        "planned_date": "2026-12-02", "target_quantity": 10,
    })
    assert created.status_code == 201
    path = BASE + "/" + created.json()["id"]
    quality = path + "/quality"
    body = {"reference": "QC-01", "checked_quantity": 10, "defect_quantity": 2,
            "findings": "Synthetic dimensional defect", "expected_version": 1}
    assert client.post(quality, headers=inspector, json=body).status_code == 409
    assert client.post(path + "/decision", headers=headers["approver"], json={
        "decision": "approved", "expected_version": 1,
    }).status_code == 200
    assert client.post(path + "/start", headers=manager, json={"expected_version": 2}).status_code == 200
    assert client.post(path + "/progress", headers=manager, json={
        "quantity": 10, "expected_version": 3,
    }).status_code == 200
    body["expected_version"] = 4
    assert client.get(quality, headers=headers["member"]).status_code == 403
    assert client.get(quality, headers=headers["foreign_quality"]).status_code == 404
    assert client.post(quality, headers=manager, json=body).status_code == 403
    assert client.post(quality, headers=reviewer, json=body).status_code == 403
    assert client.post(quality, headers=inspector, json={**body, "checked_quantity": 9}).status_code == 422
    assert client.post(quality, headers=inspector, json={**body, "defect_quantity": 11}).status_code == 422
    first = client.post(quality, headers=inspector, json=body)
    assert first.status_code == 201
    assert first.json()["quality_status"] == "awaiting_review"
    assert first.json()["inspection"]["result"] == "fail"
    decision = quality + "/" + first.json()["inspection"]["id"] + "/decision"
    review = {"decision": "accepted", "note": "Defects confirmed", "expected_version": 5}
    assert client.post(decision, headers=inspector, json=review).status_code == 403
    assert client.post(quality, headers=inspector, json={
        **body, "reference": "QC-PENDING", "expected_version": 5,
    }).status_code == 409
    accepted = client.post(decision, headers=reviewer, json=review)
    assert accepted.status_code == 200
    assert accepted.json()["quality_status"] == "reinspection_required"
    assert client.post(decision, headers=reviewer, json={**review, "expected_version": 6}).status_code == 409
    again = {**body, "reference": "QC-02", "defect_quantity": 0,
             "findings": "Synthetic dimensional recheck", "expected_version": 6}
    assert client.post(quality, headers=inspector, json=again).status_code == 422
    second = client.post(quality, headers=inspector, json={
        **again, "corrective_action": "Documented synthetic correction",
    })
    assert second.status_code == 201
    assert second.json()["inspection"]["attempt"] == 2
    final = client.post(quality + "/" + second.json()["inspection"]["id"] + "/decision",
                        headers=reviewer, json={**review, "note": "Full inspection reviewed",
                                                "expected_version": 7})
    assert final.status_code == 200
    assert final.json()["quality_status"] == "quality_accepted"
    assert final.json()["order"]["completed_quantity"] == 10
    assert client.post(quality, headers=inspector, json={
        **again, "reference": "QC-03", "expected_version": 8, "corrective_action": "No additional work",
    }).status_code == 409
    listing = client.get(quality, headers=reviewer).json()
    assert listing["quality_status"] == "quality_accepted"
    assert [row["attempt"] for row in listing["items"]] == [2, 1]
