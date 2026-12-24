"""Site attendance validation and privacy-oriented location classification."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from universal_os.api.site_routes import LocationEvidence, MembershipCreate, Submission, classify_location


def test_location_is_optional_and_classification_is_advisory():
    site = SimpleNamespace(latitude_e6=0, longitude_e6=0, radius_m=100)
    assert classify_location(site, None) == "not_provided"
    assert classify_location(site, LocationEvidence(
        consent=True, latitude_e6=0, longitude_e6=0, accuracy_m=10,
    )) == "within_radius"
    assert classify_location(site, LocationEvidence(
        consent=True, latitude_e6=0, longitude_e6=0, accuracy_m=200,
    )) == "uncertain"
    assert classify_location(site, LocationEvidence(
        consent=True, latitude_e6=1000000, longitude_e6=0, accuracy_m=10,
    )) == "outside_radius"


def test_location_without_consent_is_rejected():
    with pytest.raises(ValidationError):
        LocationEvidence(consent=False, latitude_e6=0, longitude_e6=0, accuracy_m=10)


def test_membership_requires_employee_for_worker_only():
    for role, employee in [("worker", None), ("supervisor", "employee")]:
        with pytest.raises(ValidationError):
            MembershipCreate(user_id="user", employee_id=employee, role=role)


@pytest.mark.parametrize("minutes", [-1, 1441, True, 1.5])
def test_submission_minutes_are_bounded_integers(minutes):
    with pytest.raises(ValidationError):
        Submission(event_id=uuid4(), work_date="2026-12-01", minutes_worked=minutes)


def test_site_admin_and_authenticated_site_listing(department_client):
    client, headers = department_client
    assert client.get("/api/v1/sites/mine").status_code == 401
    assert client.get("/api/v1/sites/mine", headers=headers["member"]).json() == {"items": []}
    assert client.post("/api/v1/sites", headers=headers["member"], json={
        "code": "SYNTHETIC", "name": "Synthetic site",
        "latitude_e6": 0, "longitude_e6": 0, "radius_m": 100,
    }).status_code == 403
