"""Read-only dashboard counts respect department and tenant boundaries."""
BASE = "/api/v1/operations/dashboard"


def test_dashboard_scope_and_site_filter(department_client):
    client, headers = department_client
    manager = headers["manager"]
    assert client.get(BASE).status_code == 401
    assert client.get(BASE, headers=headers["member"]).status_code == 403
    assert client.get(BASE + "?site_code=invalid!", headers=manager).status_code == 422
    for reference, site in (("DASH-01", "SITE-A"), ("DASH-02", "SITE-B")):
        created = client.post("/api/v1/fabrication/work-orders", headers=manager, json={
            "reference": reference, "site_code": site, "title": "Synthetic frame",
            "planned_date": "2026-12-02", "target_quantity": 10,
        })
        assert created.status_code == 201
    report = client.post("/api/v1/fabrication/daily-reports", headers=manager, json={
        "site_code": "SITE-A", "work_date": "2026-12-02", "shift": "day",
        "manpower": 4, "work_summary": "Synthetic site report",
    })
    assert report.status_code == 201
    work = client.post("/api/v1/departments/D17/work-items", headers=manager, json={
        "kind": "site_task", "title": "Synthetic queue item",
    })
    assert work.status_code == 201
    data = client.get(BASE, headers=manager).json()
    assert data["metrics"]["fabrication"]["orders"]["submitted"] == 2
    assert data["metrics"]["fabrication"]["pending_daily_reports"] == 1
    assert set(data["metrics"]) == {"fabrication"}
    departments = {row["department_id"]: row for row in data["departments"]}
    assert set(departments) == {"D08", "D17"}
    assert departments["D17"]["work_items"]["open"] == 1
    filtered = client.get(BASE + "?site_code=SITE-B", headers=manager).json()
    assert filtered["metrics"]["fabrication"]["orders"]["submitted"] == 1
    assert filtered["metrics"]["fabrication"]["pending_daily_reports"] == 0
    assert filtered["departments"] == data["departments"]
    foreign = client.get(BASE, headers=headers["other"]).json()
    assert foreign["metrics"]["fabrication"]["orders"]["submitted"] == 0
    assert foreign["metrics"]["fabrication"]["pending_daily_reports"] == 0
    assert foreign["metrics"]["materials"] == {"issue": 0, "return": 0}
    hr = client.get(BASE, headers=headers["hr_admin"]).json()
    assert set(hr["metrics"]) == {"human_resources"}
    assert hr["metrics"]["human_resources"]["active_employees"] == 0
    assert [row["department_id"] for row in hr["departments"]] == ["D02"]
    quality = client.get(BASE, headers=headers["quality_reviewer"]).json()
    assert set(quality["metrics"]) == {"fabrication", "quality"}
    assert quality["metrics"]["quality"]["not_inspected"] == 0
    assert data["production_ready"] is False


def test_dashboard_latest_quality_attempt(department_client):
    client, headers = department_client
    manager = headers["manager"]
    inspector = headers["quality_inspector"]
    reviewer = headers["quality_reviewer"]
    root = "/api/v1/fabrication/work-orders"
    order = client.post(root, headers=manager, json={
        "reference": "DASH-QC", "site_code": "QC-SITE", "title": "Synthetic inspection",
        "planned_date": "2026-12-02", "target_quantity": 2,
    })
    assert order.status_code == 201
    path = root + "/" + order.json()["id"]
    assert client.post(path + "/decision", headers=headers["approver"], json={
        "decision": "approved", "expected_version": 1,
    }).status_code == 200
    assert client.post(path + "/start", headers=manager, json={"expected_version": 2}).status_code == 200
    assert client.post(path + "/progress", headers=manager, json={
        "quantity": 2, "expected_version": 3,
    }).status_code == 200

    def counts():
        return client.get(BASE, headers=reviewer).json()["metrics"]["quality"]

    assert counts()["not_inspected"] == 1
    first = client.post(path + "/quality", headers=inspector, json={
        "reference": "DASH-QC-1", "checked_quantity": 2, "defect_quantity": 1,
        "findings": "Synthetic defect", "expected_version": 4,
    })
    assert first.status_code == 201
    assert counts()["awaiting_review"] == 1
    assert client.post(path + "/quality/" + first.json()["inspection"]["id"] + "/decision",
                       headers=reviewer, json={"decision": "accepted", "note": "Findings reviewed",
                                               "expected_version": 5}).status_code == 200
    assert counts()["reinspection_required"] == 1
    second = client.post(path + "/quality", headers=inspector, json={
        "reference": "DASH-QC-2", "checked_quantity": 2, "defect_quantity": 0,
        "findings": "Synthetic recheck", "corrective_action": "Synthetic correction",
        "expected_version": 6,
    })
    assert second.status_code == 201
    assert client.post(path + "/quality/" + second.json()["inspection"]["id"] + "/decision",
                       headers=reviewer, json={"decision": "accepted", "note": "Recheck reviewed",
                                               "expected_version": 7}).status_code == 200
    assert counts() == {"not_inspected": 0, "awaiting_review": 0,
                        "reinspection_required": 0, "quality_accepted": 1}
    assert client.get(BASE + "?site_code=OTHER-SITE", headers=reviewer).json()["metrics"]["quality"]["quality_accepted"] == 0
