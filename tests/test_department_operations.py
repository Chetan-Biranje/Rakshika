"""Department operation access, transitions and approval regression cases."""
from datetime import date

import pytest

def test_department_scope_and_optimistic_status(department_client):
    client, headers = department_client
    path = "/api/v1/departments/D08/work-items"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers["member"]).status_code == 403
    assert client.get("/api/v1/departments/D03/work-items", headers=headers["submitter"]).status_code == 403
    invalid = client.post(path, headers=headers["submitter"], json={
        "kind": "site_task", "title": "Wrong category",
    })
    assert invalid.status_code == 422
    response = client.post(path, headers=headers["submitter"], json={
        "kind": "development_task", "title": "Review integration",
    })
    assert response.status_code == 201
    item = response.json()
    assert client.get(path, headers=headers["other"]).json()["items"] == []
    status_path = f"{path}/{item['id']}/status"
    assert client.patch(status_path, headers=headers["other"], json={
        "status": "in_progress", "expected_version": 1,
    }).status_code == 404
    assert client.patch(status_path, headers=headers["submitter"], json={
        "status": "completed", "expected_version": 1,
    }).status_code == 409
    changed = client.patch(status_path, headers=headers["submitter"], json={
        "status": "in_progress", "expected_version": 1,
    })
    assert changed.status_code == 200
    assert changed.json()["version"] == 2
    assert client.patch(status_path, headers=headers["submitter"], json={
        "status": "completed", "expected_version": 1,
    }).status_code == 409
    assert client.patch(status_path, headers=headers["submitter"], json={
        "status": "completed", "expected_version": 2,
    }).status_code == 200


def test_fabrication_duplicate_scope_and_separation_of_duties(department_client):
    client, headers = department_client
    path = "/api/v1/fabrication/daily-reports"
    payload = {"site_code": "WAKAD-01", "work_date": date(2026, 12, 1).isoformat(),
               "shift": "day", "manpower": 4, "work_summary": "Synthetic fixture"}
    assert client.get(path, headers=headers["member"]).status_code == 403
    response = client.post(path, headers=headers["manager"], json=payload)
    assert response.status_code == 201
    item = response.json()
    assert client.post(path, headers=headers["submitter"], json={
        **payload, "site_code": "wakad-01",
    }).status_code == 409
    assert client.get(path, headers=headers["other"]).json()["items"] == []
    decision = f"{path}/{item['id']}/decision"
    assert client.post(decision, headers=headers["other"], json={"decision": "approved"}).status_code == 404
    assert client.post(decision, headers=headers["manager"], json={"decision": "approved"}).status_code == 403
    assert client.post(decision, headers=headers["submitter"], json={"decision": "approved"}).status_code == 403
    approved = client.post(decision, headers=headers["approver"], json={"decision": "approved"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert client.post(decision, headers=headers["approver"], json={"decision": "rejected"}).status_code == 409


def test_directory_exposes_queue_kinds_only_for_accessible_departments(department_client):
    client, headers = department_client
    path = "/api/v1/tenants/me/departments"
    response = client.get(path, headers=headers["submitter"])
    assert response.status_code == 200
    items = {item["department_id"]: item for item in response.json()["items"]}
    assert set(items) == {f"D{number:02}" for number in range(1, 26)}
    assert items["D08"]["work_queue_kinds"] == ["development_task", "release_review"]
    assert items["D17"]["work_queue_kinds"] == ["site_task", "work_order_review"]
    assert all(not item["work_queue_kinds"] for key, item in items.items() if key not in {"D08", "D17"})

    restricted = client.get(path, headers=headers["restricted_site"]).json()["items"]
    engineering = next(item for item in restricted if item["department_id"] == "D17")
    assert engineering["work_queue_access"]["read"] is True
    assert engineering["fabrication_site_limited"] is True
    assert engineering["work_queue_kinds"] == []


@pytest.mark.parametrize(("department", "kind"), [
    ("D02", "onboarding_task"),
    ("D03", "reconciliation_task"),
    ("D08", "release_review"),
    ("D15", "assignment_review"),
])
def test_shared_review_lifecycle(department_client, department, kind):
    client, headers = department_client
    author = headers["workflow_author"]
    reviewer = headers["workflow_reviewer"]
    foreign = headers["foreign_workflow_reviewer"]
    queue = f"/api/v1/departments/{department}/work-items"
    response = client.post(queue, headers=author, json={
        "kind": kind, "title": "Synthetic review", "review_required": True,
    })
    assert response.status_code == 201
    item = response.json()
    path = f"{queue}/{item['id']}"
    assert client.patch(path + "/status", headers=author, json={
        "status": "in_progress", "expected_version": 1,
    }).status_code == 200
    assert client.patch(path + "/status", headers=author, json={
        "status": "completed", "expected_version": 2,
    }).status_code == 409
    assert client.patch(path + "/status", headers=author, json={
        "status": "in_review", "expected_version": 2,
    }).status_code == 200
    pending = client.get(queue, headers=reviewer, params={"status": "in_review"}).json()["items"]
    assert pending[0]["can_review"] is True
    decision = {"decision": "changes_requested", "expected_version": 3}
    assert client.post(path + "/review", headers=author, json=decision).status_code == 403
    assert client.post(path + "/review", headers=foreign, json=decision).status_code == 404
    returned = client.post(path + "/review", headers=reviewer, json=decision)
    assert returned.status_code == 200
    assert returned.json()["status"] == "in_progress"
    assert client.patch(path + "/status", headers=author, json={
        "status": "in_review", "expected_version": 4,
    }).status_code == 200
    assert client.post(path + "/review", headers=reviewer, json=decision).status_code == 409
    approved = client.post(path + "/review", headers=reviewer, json={
        "decision": "approved", "expected_version": 5,
    })
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"
    assert approved.json()["version"] == 6
