"""One synthetic site journey through the existing application APIs."""
from collections import Counter
from uuid import uuid4

ROOT = "/api/v1"
SITE = "DEMO-SITE"
DAY = "2026-12-02"


def test_fabrication_client_demo(department_client):
    client, headers = department_client

    def post(path, actor, body, status=200):
        response = client.post(ROOT + path, headers=headers[actor], json=body)
        assert response.status_code == status, (path, response.status_code, response.text)
        return response.json()

    def get(path, actor):
        response = client.get(ROOT + path, headers=headers[actor])
        assert response.status_code == 200, (path, response.status_code, response.text)
        return response.json()

    supervisor_id = get("/auth/me", "site_supervisor")["id"]
    for n in range(4):
        worker = post("/business/employees", "hr_admin", {
            "employee_code": f"DEMO-W{n}", "display_name": f"Synthetic worker {n + 1}",
            "job_title": "Fabricator",
        }, 201)
        post("/business/shift-rosters", "hr_admin", {
            "employee_id": worker["id"], "work_date": DAY, "site_code": SITE,
            "shift": "day", "planned_minutes": 480,
        }, 201)
        post("/attendance-sync/assignments", "hr_admin", {
            "supervisor_id": supervisor_id, "employee_id": worker["id"], "site_code": SITE,
        }, 201)
        event = {"event_id": str(uuid4()), "employee_id": worker["id"], "site_code": SITE,
                 "work_date": DAY, "minutes_worked": 450 if n == 0 else 480}
        result = post("/attendance-sync/events", "site_supervisor", event)
        assert result["replayed"] is False
        replay = post("/attendance-sync/events", "site_supervisor", event)
        assert replay["replayed"] is True
        assert replay["attendance_id"] == result["attendance_id"]
        attendance = result["attendance_id"]
        post("/business/attendance/" + attendance + "/decision", "hr_reviewer",
             {"decision": "approved"})
        if n == 0:
            correction = post("/business/attendance-corrections", "hr_correction", {
                "attendance_id": attendance, "reference": "DEMO-COR", "new_minutes": 480,
                "expected_version": 1, "reason": "Synthetic minutes correction",
            }, 201)
            corrected = post("/business/attendance-corrections/" + correction["id"] + "/decision",
                             "hr_reviewer", {"decision": "approved", "note": "Synthetic review"})
            assert corrected["attendance"]["minutes_worked"] == 480

    limited_id = get("/auth/me", "restricted_site")["id"]
    post("/fabrication/site-grants", "site_admin", {"user_id": limited_id, "site_code": SITE}, 201)
    orders = "/fabrication/work-orders"
    order = post(orders, "restricted_site", {
        "reference": "DEMO-ORDER", "site_code": SITE, "title": "Synthetic frame batch",
        "planned_date": DAY, "target_quantity": 10,
    }, 201)
    path = orders + "/" + order["id"]
    assert client.post(ROOT + path + "/decision", headers=headers["restricted_site"],
                       json={"decision": "approved", "expected_version": 1}).status_code == 403
    order = post(path + "/decision", "approver", {"decision": "approved", "expected_version": 1})
    card = post(path + "/job-cards", "restricted_site", {
        "reference": "DEMO-JOB", "operation": "Frame assembly", "team_code": "TEAM-A",
        "target_quantity": 10, "expected_version": order["version"],
    }, 201)
    card_path = path + "/job-cards/" + card["card"]["id"]
    order = post(path + "/start", "restricted_site", {"expected_version": card["order"]["version"]})
    stock = post("/business/inventory", "sales_manager", {
        "sku": "DEMO-MATERIAL", "name": "Synthetic material",
    }, 201)
    stock_id = stock["id"]
    post("/business/inventory/" + stock_id + "/adjustments", "sales_manager", {
        "delta": 20, "expected_version": 1, "reason": "Synthetic opening stock",
    })
    issued = post(path + "/materials/issue", "fabrication_store", {
        "reference": "DEMO-ISSUE", "inventory_id": stock_id, "quantity": 12,
        "expected_version": order["version"], "expected_stock_version": 2,
    }, 201)
    assert issued["stock"]["quantity"] == 8
    started = post(card_path + "/start", "restricted_site", {
        "expected_version": issued["order"]["version"], "expected_card_version": card["card"]["version"],
    })
    complete = post(card_path + "/progress", "restricted_site", {
        "expected_version": started["order"]["version"], "expected_card_version": started["card"]["version"],
        "quantity": 10,
    })
    assert complete["order"]["status"] == complete["card"]["status"] == "completed"
    returned = post(path + "/materials/return", "fabrication_store", {
        "reference": "DEMO-RETURN", "issue_id": issued["movement"]["id"], "quantity": 2,
        "expected_version": complete["order"]["version"], "expected_stock_version": issued["stock"]["version"],
    }, 201)
    assert returned["stock"]["quantity"] == 10
    stock_state = get("/warehouse/reconciliation/" + stock_id, "sales_manager")
    assert stock_state["total_quantity"] == stock_state["available_quantity"] == 10
    assert stock_state["consistent"] is True
    quality = post(path + "/quality", "quality_inspector", {
        "reference": "DEMO-QC", "checked_quantity": 10, "defect_quantity": 0,
        "findings": "Synthetic inspection of all ten pieces",
        "expected_version": returned["order"]["version"],
    }, 201)
    reviewed = post(path + "/quality/" + quality["inspection"]["id"] + "/decision",
                    "quality_reviewer", {"decision": "accepted", "note": "Synthetic independent review",
                                         "expected_version": quality["order"]["version"]})
    assert reviewed["quality_status"] == "quality_accepted"
    report = post("/fabrication/daily-reports", "restricted_site", {
        "site_code": SITE, "work_date": DAY, "shift": "day", "manpower": 4,
        "work_summary": "Synthetic batch of ten completed pieces",
    }, 201)
    approved_report = post("/fabrication/daily-reports/" + report["id"] + "/decision",
                           "approver", {"decision": "approved"})
    assert approved_report["status"] == "approved"
    dashboard = get("/operations/dashboard?site_code=" + SITE, "demo_reader")["metrics"]
    assert dashboard["human_resources"]["active_employees"] == 4
    assert dashboard["human_resources"]["pending_attendance"] == 0
    assert dashboard["human_resources"]["pending_corrections"] == 0
    assert dashboard["fabrication"]["orders"]["completed"] == 1
    assert dashboard["fabrication"]["job_cards"]["completed"] == 1
    assert dashboard["fabrication"]["pending_daily_reports"] == 0
    assert dashboard["materials"] == {"issue": 1, "return": 1}
    assert dashboard["quality"]["quality_accepted"] == 1
    assert get(orders, "other")["items"] == []
    assert get("/operations/dashboard?site_code=OTHER-SITE", "restricted_site")[
        "metrics"]["fabrication"]["orders"]["completed"] == 0
    # Local acknowledgement simulates a receiver, not an external n8n delivery.
    actions = Counter()
    seen = set()
    for _ in range(40):
        event = post("/integrations/events/claim", "demo_consumer", {})["event"]
        if event is None:
            break
        assert event["id"] not in seen
        seen.add(event["id"])
        actions[event["action"]] += 1
        assert post("/integrations/events/" + event["id"] + "/ack", "demo_consumer",
                    {"lease_id": event["lease_id"]})["acknowledged"] is True
    else:
        raise AssertionError("Synthetic event queue did not drain within the expected bound")
    assert actions == {
        "attendance.sync.submit": 4, "attendance.correction.submit": 1,
        "attendance.correction.decision": 1, "fabrication.order.submit": 1,
        "fabrication.order.decision": 1, "fabrication.order.start": 1,
        "fabrication.card.create": 1, "fabrication.card.start": 1, "fabrication.card.progress": 1,
        "fabrication.material.issue": 1, "fabrication.material.return": 1,
        "fabrication.quality.submit": 1, "fabrication.quality.decision": 1,
        "fabrication.report.submit": 1, "fabrication.report.decision": 1,
    }
    assert get("/integrations/events/blocked-count", "demo_consumer")["blocked"] == 0
