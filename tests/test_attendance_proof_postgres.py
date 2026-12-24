"""Four-worker Wakad pilot: proof of retry, conflict, audit and report properties on PostgreSQL.

Synthetic data only. Runs against the disposable local uos_integration_test database.
"""
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from universal_os.auth import create_access_token
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Permission, Role, Tenant, User

pytestmark = pytest.mark.skipif(
    not os.getenv("UNIVERSAL_OS_TEST_POSTGRES_URL"),
    reason="Dedicated PostgreSQL integration database required",
)

API = "/api/v1"
SYNC = API + "/attendance-sync"
BUSINESS = API + "/business"
REPORT = API + "/attendance-reports/approved"
SITE = "WAKAD"
DAY1, DAY2 = "2026-12-01", "2026-12-02"
WORKERS = {"W1": "Synthetic worker 1", "W2": "Synthetic worker 2",
           "W3": "Synthetic worker 3", "W4": "Synthetic worker 4"}
# Expected effective approved minutes for the pilot, written by hand from the scenario below.
EXPECTED_MINUTES = {"W1": 480, "W2": 480, "W3": 420, "W4": 480}
PERMISSIONS = {
    "supervisor": ("attendance:submit",),
    "hr_admin": ("departments:D02:manage", "attendance:assign"),
    "reviewer": ("departments:D02:approve",),
    "reader": ("departments:D02:read",),
    "no_access": (),
    "foreign_reader": ("departments:D02:read",),
}


class Pilot:
    pass


@pytest.fixture
def pilot():
    url = os.environ["UNIVERSAL_OS_TEST_POSTGRES_URL"]
    parsed = make_url(url)
    if (parsed.get_backend_name() != "postgresql"
            or parsed.database != "uos_integration_test"
            or parsed.host not in {"localhost", "127.0.0.1", "::1"}):
        pytest.fail("Use only the disposable local uos_integration_test database")
    engine = create_engine(url, pool_size=20)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    p = Pilot()
    p.engine, p.app, p.headers, p.user_ids, p.employees = engine, app, {}, {}, {}
    suffix = uuid4().hex[:12]
    with factory.begin() as session:
        home = Tenant(name="Wakad pilot", slug="wakad-" + suffix)
        foreign = Tenant(name="Foreign pilot", slug="foreign-" + suffix)
        session.add_all([home, foreign])
        session.flush()
        p.tenant_id, p.foreign_tenant_id = home.id, foreign.id
        keys = {key for grants in PERMISSIONS.values() for key in grants}
        known = {row.key: row for row in session.query(Permission).filter(Permission.key.in_(keys))}
        for key in keys - known.keys():
            known[key] = Permission(key=key, description=key)
            session.add(known[key])
        session.flush()
        for name, grants in PERMISSIONS.items():
            tenant = foreign if name.startswith("foreign") else home
            role = Role(tenant_id=tenant.id, name=name + "-" + suffix)
            role.permissions.extend(known[key] for key in grants)
            user = User(tenant_id=tenant.id, email=f"{name}-{suffix}@example.com", display_name=name,
                        password_hash="fixture-not-used-for-login")
            user.roles.append(role)
            session.add_all([role, user])
            session.flush()
            p.user_ids[name] = user.id
            p.headers[name] = {"Authorization": "Bearer " + create_access_token(
                user_id=user.id, tenant_id=tenant.id)}
    p.client = TestClient(app)
    for code, name in WORKERS.items():
        created = p.client.post(BUSINESS + "/employees", headers=p.headers["hr_admin"], json={
            "employee_code": code, "display_name": name, "job_title": "Fabricator"})
        assert created.status_code == 201, created.text
        p.employees[code] = created.json()["id"]
        assigned = p.client.post(SYNC + "/assignments", headers=p.headers["hr_admin"], json={
            "supervisor_id": p.user_ids["supervisor"], "employee_id": p.employees[code],
            "site_code": SITE})
        assert assigned.status_code == 201, assigned.text
    try:
        yield p
    finally:
        app.dependency_overrides.clear()
        try:
            with factory.begin() as session:
                session.execute(delete(Tenant).where(Tenant.id.in_([p.tenant_id, p.foreign_tenant_id])))
        finally:
            engine.dispose()


def event(pilot, code, day, minutes, event_id=None):
    return {"event_id": event_id or str(uuid4()), "employee_id": pilot.employees[code],
            "site_code": SITE, "work_date": day, "minutes_worked": minutes}


def sync(pilot, body):
    return pilot.client.post(SYNC + "/events", headers=pilot.headers["supervisor"], json=body)


def decide_attendance(pilot, attendance_id, decision):
    response = pilot.client.post(BUSINESS + f"/attendance/{attendance_id}/decision",
                                 headers=pilot.headers["reviewer"], json={"decision": decision})
    assert response.status_code == 200, response.text
    return response.json()


def submit_correction(pilot, attendance_id, reference, minutes, version=1):
    response = pilot.client.post(BUSINESS + "/attendance-corrections", headers=pilot.headers["hr_admin"],
                                 json={"attendance_id": attendance_id, "reference": reference,
                                       "new_minutes": minutes, "reason": "Synthetic review",
                                       "expected_version": version})
    assert response.status_code == 201, response.text
    return response.json()


def decide_correction(pilot, correction_id, decision):
    response = pilot.client.post(BUSINESS + f"/attendance-corrections/{correction_id}/decision",
                                 headers=pilot.headers["reviewer"],
                                 json={"decision": decision, "note": "Synthetic decision"})
    assert response.status_code == 200, response.text
    return response.json()


def count(pilot, sql, **params):
    with pilot.engine.connect() as conn:
        return conn.execute(text(sql), {"t": pilot.tenant_id, **params}).scalar_one()


def run_pilot(pilot):
    """Day 1 for four workers plus two day-2 records that must stay out of the report."""
    ids = {}
    for code, minutes in (("W1", 480), ("W2", 450), ("W3", 420), ("W4", 480)):
        response = sync(pilot, event(pilot, code, DAY1, minutes))
        assert response.status_code == 200, response.text
        ids[code] = response.json()["attendance_id"]
    ids["W1d2"] = sync(pilot, event(pilot, "W1", DAY2, 470)).json()["attendance_id"]
    ids["W3d2"] = sync(pilot, event(pilot, "W3", DAY2, 300)).json()["attendance_id"]
    for key in ("W1", "W2", "W3", "W4"):
        decide_attendance(pilot, ids[key], "approved")
    decide_attendance(pilot, ids["W3d2"], "rejected")  # W1d2 stays submitted
    corrected = submit_correction(pilot, ids["W2"], "COR-W2", 480)
    decide_correction(pilot, corrected["id"], "approved")
    ids["cor_w2"] = corrected["id"]
    ids["cor_w3"] = submit_correction(pilot, ids["W3"], "COR-W3", 400)["id"]  # stays pending
    rejected = submit_correction(pilot, ids["W4"], "COR-W4", 300)
    decide_correction(pilot, rejected["id"], "rejected")
    ids["cor_w4"] = rejected["id"]
    return ids


def get_report(pilot, who="reader", site=SITE, start=DAY1, end=DAY2):
    return pilot.client.get(REPORT, headers=pilot.headers[who],
                            params={"site_code": site, "start_date": start, "end_date": end})


# 1. Retries ------------------------------------------------------------------------------

def test_sequential_retries_create_one_record(pilot):
    body = event(pilot, "W1", DAY1, 480)
    responses = [sync(pilot, body) for _ in range(5)]
    assert [r.status_code for r in responses] == [200] * 5
    assert [r.json()["replayed"] for r in responses] == [False, True, True, True, True]
    assert len({r.json()["attendance_id"] for r in responses}) == 1
    assert count(pilot, "select count(*) from hr_attendance_records where tenant_id=:t") == 1
    assert count(pilot, "select count(*) from attendance_sync_receipts where tenant_id=:t") == 1
    assert count(pilot, "select count(*) from audit_events where tenant_id=:t "
                        "and action='attendance.sync.submit'") == 1


def test_concurrent_retries_create_one_record(pilot):
    body = event(pilot, "W1", DAY1, 480)
    workers = 12
    barrier = Barrier(workers, timeout=30)

    def call(_):
        client = TestClient(pilot.app)
        barrier.wait()
        return client.post(SYNC + "/events", headers=pilot.headers["supervisor"], json=body)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        responses = list(pool.map(call, range(workers)))
    assert [r.status_code for r in responses] == [200] * workers
    assert sum(1 for r in responses if r.json()["replayed"] is False) == 1
    assert len({r.json()["attendance_id"] for r in responses}) == 1
    assert count(pilot, "select count(*) from hr_attendance_records where tenant_id=:t") == 1
    assert count(pilot, "select count(*) from attendance_sync_receipts where tenant_id=:t") == 1
    assert count(pilot, "select count(*) from audit_events where tenant_id=:t "
                        "and action='attendance.sync.submit'") == 1


# 2. Conflicts ----------------------------------------------------------------------------

def test_same_event_id_with_different_data_returns_409(pilot):
    body = event(pilot, "W2", DAY1, 450)
    first = sync(pilot, body)
    assert first.status_code == 200
    changed = sync(pilot, {**body, "minutes_worked": 480})
    assert changed.status_code == 409
    assert changed.json()["detail"] == "Event ID was already used with different data."
    assert count(pilot, "select minutes_worked from hr_attendance_records where tenant_id=:t") == 450


def test_second_event_for_same_day_returns_409_and_is_resolved_by_correction(pilot):
    first = sync(pilot, event(pilot, "W2", DAY1, 450))
    attendance_id = first.json()["attendance_id"]
    clash = sync(pilot, event(pilot, "W2", DAY1, 480))
    assert clash.status_code == 409
    assert clash.json()["detail"] == "Attendance conflicts with an existing daily record."
    assert count(pilot, "select count(*) from hr_attendance_records where tenant_id=:t") == 1
    assert count(pilot, "select minutes_worked from hr_attendance_records where tenant_id=:t") == 450
    # Resolution path: approve the stored record, then correct it through the existing workflow.
    decide_attendance(pilot, attendance_id, "approved")
    correction = submit_correction(pilot, attendance_id, "COR-CLASH", 480)
    result = decide_correction(pilot, correction["id"], "approved")
    assert result["attendance"]["minutes_worked"] == 480
    assert result["correction"]["old_minutes"] == 450
    assert count(pilot, "select count(*) from hr_attendance_records where tenant_id=:t") == 1


def test_concurrent_different_events_for_same_day_leave_one_record(pilot):
    bodies = [event(pilot, "W2", DAY1, 400 + n) for n in range(8)]
    barrier = Barrier(len(bodies), timeout=30)

    def call(body):
        client = TestClient(pilot.app)
        barrier.wait()
        return client.post(SYNC + "/events", headers=pilot.headers["supervisor"], json=body)

    with ThreadPoolExecutor(max_workers=len(bodies)) as pool:
        responses = list(pool.map(call, bodies))
    codes = sorted(r.status_code for r in responses)
    assert codes == [200] + [409] * 7
    winner = next(b for b, r in zip(bodies, responses) if r.status_code == 200)
    assert count(pilot, "select count(*) from hr_attendance_records where tenant_id=:t") == 1
    assert count(pilot, "select minutes_worked from hr_attendance_records where tenant_id=:t") \
        == winner["minutes_worked"]
    assert count(pilot, "select count(*) from attendance_sync_receipts where tenant_id=:t") == 1


# 3. Audit --------------------------------------------------------------------------------

def audit_rows(pilot, action, resource_id):
    with pilot.engine.connect() as conn:
        return conn.execute(text(
            "select actor_user_id, metadata_json from audit_events "
            "where tenant_id=:t and action=:a and resource_id=:r"),
            {"t": pilot.tenant_id, "a": action, "r": resource_id}).all()


def test_every_approval_and_correction_leaves_an_audit_entry(pilot):
    ids = run_pilot(pilot)
    supervisor, hr_admin, reviewer = (pilot.user_ids[n] for n in ("supervisor", "hr_admin", "reviewer"))
    for key in ("W1", "W2", "W3", "W4", "W1d2", "W3d2"):
        submitted = audit_rows(pilot, "attendance.sync.submit", ids[key])
        assert len(submitted) == 1 and submitted[0][0] == supervisor
    for key, decision in (("W1", "approved"), ("W2", "approved"), ("W3", "approved"),
                          ("W4", "approved"), ("W3d2", "rejected")):
        rows = audit_rows(pilot, "business.record.update", ids[key])
        assert [(r[0], r[1]["decision"]) for r in rows] == [(reviewer, decision)]
    assert audit_rows(pilot, "business.record.update", ids["W1d2"]) == []  # never decided
    for key, attendance in (("cor_w2", "W2"), ("cor_w3", "W3"), ("cor_w4", "W4")):
        filed = audit_rows(pilot, "attendance.correction.submit", ids[key])
        assert len(filed) == 1 and filed[0][0] == hr_admin
        assert filed[0][1] == {"attendance_id": ids[attendance]}
    for key, decision, new_minutes in (("cor_w2", "approved", 480), ("cor_w4", "rejected", 480)):
        decided = audit_rows(pilot, "attendance.correction.decision", ids[key])
        assert len(decided) == 1 and decided[0][0] == reviewer
        assert decided[0][1]["decision"] == decision and decided[0][1]["new_minutes"] == new_minutes
    assert audit_rows(pilot, "attendance.correction.decision", ids["cor_w3"]) == []  # still pending


# 4. Report -------------------------------------------------------------------------------

def test_report_uses_effective_approved_record_for_each_worker(pilot):
    ids = run_pilot(pilot)
    response = get_report(pilot)
    assert response.status_code == 200, response.text
    report = response.json()["report"]
    by_code = {w["employee_code"]: w for w in report["workers"]}
    assert set(by_code) == set(WORKERS)
    for code, minutes in EXPECTED_MINUTES.items():
        assert by_code[code]["total_minutes"] == minutes
        assert [d["attendance_id"] for d in by_code[code]["days"]] == [ids[code]]
        assert by_code[code]["display_name"] == WORKERS[code]
    assert report["totals"] == {"workers": 4, "attendance_days": 4, "minutes": 1860}
    assert report["site_code"] == SITE
    assert report["period"] == {"start_date": DAY1, "end_date": DAY2}
    # Independent calculation straight from the database.
    row = count_row(pilot)
    assert (row.minutes, row.days, row.workers) == (1860, 4, 4)
    ledger = count(pilot, """
        select sum(coalesce((select c.new_minutes from hr_attendance_corrections c
                             where c.attendance_id = r.id and c.status = 'approved'
                             order by c.decided_at desc limit 1), r.minutes_worked))
        from hr_attendance_records r where r.tenant_id=:t and r.status='approved'""")
    assert ledger == 1860


def count_row(pilot):
    with pilot.engine.connect() as conn:
        return conn.execute(text(
            "select coalesce(sum(minutes_worked),0) as minutes, count(*) as days, "
            "count(distinct employee_id) as workers from hr_attendance_records "
            "where tenant_id=:t and site_code=:s and status='approved' "
            "and work_date between :a and :b"),
            {"t": pilot.tenant_id, "s": SITE, "a": DAY1, "b": DAY2}).one()


def test_pending_and_rejected_corrections_do_not_change_the_report(pilot):
    ids = run_pilot(pilot)
    settled = get_report(pilot).json()
    # W3 has a pending correction to 400 and W4 a rejected one to 300; neither is in the report.
    minutes = {w["employee_code"]: w["total_minutes"] for w in settled["report"]["workers"]}
    assert minutes["W3"] == 420 and minutes["W4"] == 480
    pending_row = count(pilot, "select version from hr_attendance_records where id=:i", i=ids["W3"])
    assert pending_row == 2  # the pending correction bumped the version, which the digest must ignore
    # Approving the pending correction is what changes the report and its digest.
    decide_correction(pilot, ids["cor_w3"], "approved")
    after = get_report(pilot).json()
    after_minutes = {w["employee_code"]: w["total_minutes"] for w in after["report"]["workers"]}
    assert after_minutes["W3"] == 400
    assert after["report"]["totals"]["minutes"] == 1840
    assert after["digest"] != settled["digest"]


def test_submitting_and_rejecting_corrections_leaves_the_digest_unchanged(pilot):
    ids = {}
    for code, minutes in (("W1", 480), ("W2", 450)):
        ids[code] = sync(pilot, event(pilot, code, DAY1, minutes)).json()["attendance_id"]
        decide_attendance(pilot, ids[code], "approved")
    before = get_report(pilot).json()
    pending = submit_correction(pilot, ids["W1"], "COR-A", 300)
    assert get_report(pilot).json()["digest"] == before["digest"]
    decide_correction(pilot, pending["id"], "rejected")
    again = submit_correction(pilot, ids["W1"], "COR-B", 200, version=3)
    assert get_report(pilot).json()["digest"] == before["digest"]
    decide_correction(pilot, again["id"], "rejected")
    final = get_report(pilot).json()
    assert final["digest"] == before["digest"] and final["report"] == before["report"]


def test_report_digest_is_reproducible_for_the_same_data(pilot):
    run_pilot(pilot)
    first, second = get_report(pilot).json(), get_report(pilot).json()
    assert first["report"] == second["report"]
    assert first["digest"] == second["digest"]
    recomputed = hashlib.sha256(json.dumps(
        first["report"], sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert first["digest"] == recomputed
    assert first["digest_algorithm"] == "sha256-canonical-json-v1"
    # The period and site are part of the report, so changing either changes the digest even
    # though day 2 holds no approved record and the worker rows stay the same.
    narrower = get_report(pilot, end=DAY1).json()
    assert narrower["report"]["workers"] == first["report"]["workers"]
    assert narrower["digest"] != first["digest"]
    assert get_report(pilot, site="OTHER").json()["digest"] != first["digest"]


def test_report_access_is_tenant_scoped_and_validated(pilot):
    run_pilot(pilot)
    assert get_report(pilot, who="no_access").status_code == 403
    foreign = get_report(pilot, who="foreign_reader")
    assert foreign.status_code == 200
    assert foreign.json()["report"]["workers"] == []
    assert foreign.json()["report"]["totals"] == {"workers": 0, "attendance_days": 0, "minutes": 0}
    assert get_report(pilot, start=DAY2, end=DAY1).status_code == 422
    assert get_report(pilot, start="2026-01-01", end="2026-12-31").status_code == 422
    assert pilot.client.get(REPORT, headers=pilot.headers["reader"],
                            params={"start_date": DAY1, "end_date": DAY2}).status_code == 422
    assert pilot.client.get(REPORT, params={"site_code": SITE, "start_date": DAY1,
                                            "end_date": DAY2}).status_code in {401, 403}


def test_report_generation_is_audited_with_its_digest(pilot):
    run_pilot(pilot)
    body = get_report(pilot).json()
    with pilot.engine.connect() as conn:
        rows = conn.execute(text(
            "select actor_user_id, resource_type, metadata_json from audit_events "
            "where tenant_id=:t and action='attendance.report.generate'"), {"t": pilot.tenant_id}).all()
    assert len(rows) == 1
    assert rows[0][0] == pilot.user_ids["reader"]
    assert rows[0][2]["digest"] == body["digest"]
    assert rows[0][2]["site_code"] == SITE
