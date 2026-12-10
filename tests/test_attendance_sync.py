"""Synthetic supervisor attendance synchronization contracts."""
from uuid import uuid4



def test_assignment_scope_and_retry_conflicts(department_client):
    client, headers = department_client
    hr = headers["hr_admin"]
    supervisor = headers["site_supervisor"]
    employee_response = client.post("/api/v1/business/employees", headers=hr, json={
        "employee_code": "SYN-01", "display_name": "Synthetic worker", "job_title": "Fabricator",
    })
    assert employee_response.status_code == 201
    employee = employee_response.json()
    profile = client.get("/api/v1/auth/me", headers=supervisor)
    assert profile.status_code == 200
    path = "/api/v1/attendance-sync"
    body = {"event_id": str(uuid4()), "employee_id": employee["id"], "site_code": "SITE-01",
            "work_date": "2026-12-01", "minutes_worked": 480}
    assert client.post(path + "/events", headers=supervisor, json=body).status_code == 403
    assignment = {"supervisor_id": profile.json()["id"], "employee_id": employee["id"],
                  "site_code": "SITE-01"}
    assert client.post(path + "/assignments", headers=supervisor, json=assignment).status_code == 403
    result = client.post(path + "/assignments", headers=hr, json=assignment)
    assert result.status_code == 201
    assignment_id = result.json()["id"]
    assert client.get(path + "/assignments", headers=supervisor).json()["items"][0]["id"] == assignment_id
    for actor in ("unassigned_supervisor", "foreign_supervisor"):
        assert client.get(path + "/assignments", headers=headers[actor]).json()["items"] == []
        assert client.post(path + "/events", headers=headers[actor], json=body).status_code == 403
    first = client.post(path + "/events", headers=supervisor, json=body)
    assert first.status_code == 200
    assert first.json()["replayed"] is False
    replay = client.post(path + "/events", headers=supervisor, json=body)
    assert replay.status_code == 200
    assert replay.json()["replayed"] is True
    assert replay.json()["attendance_id"] == first.json()["attendance_id"]
    assert client.post(path + "/events", headers=supervisor, json={
        **body, "minutes_worked": 481,
    }).status_code == 409
    assert client.post(path + "/events", headers=supervisor, json={
        **body, "event_id": str(uuid4()),
    }).status_code == 409
    assert client.post(path + "/events", headers=supervisor, json={
        **body, "event_id": str(uuid4()), "site_code": "SITE-02",
    }).status_code == 403
    assert client.patch(path + "/assignments/" + assignment_id, headers=hr,
                        json={"active": False}).status_code == 200
    assert client.post(path + "/events", headers=supervisor, json=body).status_code == 403
