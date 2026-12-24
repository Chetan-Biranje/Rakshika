"""Shift roster and approved attendance correction regression contracts."""
BASE = "/api/v1/business"


def test_roster_and_correction_lifecycle(department_client):
    client, headers = department_client
    hr = headers["hr_admin"]
    reviewer = headers["hr_reviewer"]
    requester = headers["hr_correction"]
    employee = client.post(BASE + "/employees", headers=hr, json={
        "employee_code": "SHIFT-01", "display_name": "Synthetic worker", "job_title": "Fabricator",
    })
    assert employee.status_code == 201
    employee_id = employee.json()["id"]
    roster = {"employee_id": employee_id, "site_code": "SITE-01", "work_date": "2026-12-02",
              "shift": "day", "planned_minutes": 480}
    assert client.post(BASE + "/shift-rosters", headers=headers["member"], json=roster).status_code == 403
    assert client.post(BASE + "/shift-rosters", headers=headers["foreign_hr"], json=roster).status_code == 404
    planned = client.post(BASE + "/shift-rosters", headers=hr, json=roster)
    assert planned.status_code == 201
    assert client.post(BASE + "/shift-rosters", headers=hr, json=roster).status_code == 409
    roster_path = BASE + "/shift-rosters/" + planned.json()["id"]
    change = {"site_code": "SITE-01", "shift": "night", "planned_minutes": 420, "expected_version": 1}
    assert client.patch(roster_path, headers=hr, json=change).status_code == 200
    assert client.patch(roster_path, headers=hr, json=change).status_code == 409
    assert client.get(BASE + "/shift-rosters", headers=headers["foreign_hr"]).json()["items"] == []
    attendance = client.post(BASE + "/attendance", headers=hr, json={
        "employee_id": employee_id, "work_date": roster["work_date"],
        "site_code": roster["site_code"], "minutes_worked": 400,
    })
    assert attendance.status_code == 201
    attendance_id = attendance.json()["id"]
    corrections = BASE + "/attendance-corrections"
    request = {"attendance_id": attendance_id, "reference": "COR-01", "new_minutes": 420,
               "reason": "Synthetic missed minutes", "expected_version": 1}
    assert client.post(corrections, headers=requester, json=request).status_code == 409
    assert client.post(BASE + "/attendance/" + attendance_id + "/decision", headers=reviewer,
                       json={"decision": "approved"}).status_code == 200
    assert client.post(corrections, headers=headers["foreign_hr"], json=request).status_code == 404
    pending = client.post(corrections, headers=requester, json=request)
    assert pending.status_code == 201
    assert pending.json()["old_minutes"] == 400
    assert pending.json()["attendance_version"] == 2
    assert client.post(corrections, headers=requester, json={
        **request, "reference": "COR-02", "expected_version": 2,
    }).status_code == 409
    decision = corrections + "/" + pending.json()["id"] + "/decision"
    review = {"decision": "approved", "note": "Synthetic correction verified"}
    assert client.post(decision, headers=requester, json=review).status_code == 403
    assert client.post(decision, headers=headers["foreign_hr"], json=review).status_code == 404
    approved = client.post(decision, headers=reviewer, json=review)
    assert approved.status_code == 200
    assert approved.json()["attendance"]["minutes_worked"] == 420
    assert approved.json()["attendance"]["version"] == 3
    assert client.post(decision, headers=reviewer, json=review).status_code == 409
    second = client.post(corrections, headers=requester, json={
        **request, "reference": "COR-03", "new_minutes": 440, "expected_version": 3,
    })
    assert second.status_code == 201
    rejected = client.post(corrections + "/" + second.json()["id"] + "/decision",
                           headers=reviewer, json={"decision": "rejected", "note": "Not supported"})
    assert rejected.status_code == 200
    assert rejected.json()["attendance"]["minutes_worked"] == 420
    assert rejected.json()["attendance"]["version"] == 5
    assert len(client.get(corrections, headers=reviewer).json()["items"]) == 2
