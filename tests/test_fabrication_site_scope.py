"""Same-tenant site boundaries are independent of department privileges."""
ROOT = "/api/v1"
ORDERS = ROOT + "/fabrication/work-orders"
REPORTS = ROOT + "/fabrication/daily-reports"
GRANTS = ROOT + "/fabrication/site-grants"


def test_same_tenant_site_grants_and_revocation(department_client):
    client, headers = department_client
    manager = headers["manager"]
    admin = headers["site_admin"]
    limited = headers["restricted_site"]
    target = client.get(ROOT + "/auth/me", headers=limited).json()["id"]
    foreign = client.get(ROOT + "/auth/me", headers=headers["foreign_hr"]).json()["id"]
    grant = {"user_id": target, "site_code": "SITE-A"}
    assert client.post(GRANTS, headers=limited, json=grant).status_code == 403
    assert client.post(GRANTS, headers=admin, json={**grant, "user_id": foreign}).status_code == 404
    assert client.get(GRANTS, headers=limited).status_code == 403
    created = client.post(GRANTS, headers=admin, json=grant)
    assert created.status_code == 201
    grant_id = created.json()["id"]
    assert client.post(GRANTS, headers=admin, json=grant).status_code == 409

    def order(reference, site, actor):
        return client.post(ORDERS, headers=actor, json={
            "reference": reference, "site_code": site, "title": "Synthetic fabrication",
            "planned_date": "2026-12-02", "target_quantity": 2,
        })

    a = order("SCOPE-A", "SITE-A", limited)
    b = order("SCOPE-B", "SITE-B", manager)
    assert a.status_code == b.status_code == 201
    assert order("SCOPE-DENIED", "SITE-B", limited).status_code == 403
    assert order("SCOPE-NONE", "SITE-A", headers["no_site"]).status_code == 403
    assert client.get(ORDERS, headers=headers["no_site"]).json()["items"] == []
    assert [row["id"] for row in client.get(ORDERS, headers=limited).json()["items"]] == [a.json()["id"]]
    path = ORDERS + "/" + b.json()["id"]
    for suffix in ("/job-cards", "/materials", "/quality"):
        assert client.get(path + suffix, headers=limited).status_code == 404
    assert client.post(path + "/decision", headers=limited, json={
        "decision": "approved", "expected_version": 1,
    }).status_code == 404
    assert client.post(path + "/start", headers=limited, json={"expected_version": 1}).status_code == 404
    assert client.post(path + "/progress", headers=limited, json={
        "quantity": 1, "expected_version": 1,
    }).status_code == 404
    for site in ("SITE-A", "SITE-B"):
        report = client.post(REPORTS, headers=manager, json={
            "site_code": site, "work_date": "2026-12-02", "shift": "day", "manpower": 4,
        })
        assert report.status_code == 201
        if site == "SITE-B":
            assert client.post(REPORTS + "/" + report.json()["id"] + "/decision",
                               headers=limited, json={"decision": "approved"}).status_code == 404
    assert [row["site_code"] for row in client.get(REPORTS, headers=limited).json()["items"]] == ["SITE-A"]
    assert client.post(REPORTS, headers=limited, json={
        "site_code": "SITE-B", "work_date": "2026-12-02", "shift": "night", "manpower": 1,
    }).status_code == 403
    dashboard = client.get(ROOT + "/operations/dashboard", headers=limited).json()
    assert dashboard["metrics"]["fabrication"]["orders"]["submitted"] == 1
    assert dashboard["metrics"]["fabrication"]["pending_daily_reports"] == 1
    assert "D17" not in {item["department_id"] for item in dashboard["departments"]}
    assert client.get(ROOT + "/operations/dashboard?site_code=SITE-B",
                      headers=limited).json()["metrics"]["fabrication"]["orders"]["submitted"] == 0
    assert client.get(ROOT + "/departments/D17/work-items", headers=limited).status_code == 403
    assert client.post(ROOT + "/integrations/events/claim", headers=limited).status_code == 403
    assert client.patch(GRANTS + "/" + grant_id, headers=admin, json={"active": False}).status_code == 200
    assert client.get(ORDERS, headers=limited).json()["items"] == []
    assert client.get(ORDERS + "/" + a.json()["id"] + "/job-cards", headers=limited).status_code == 404
    assert client.get(REPORTS, headers=limited).json()["items"] == []
