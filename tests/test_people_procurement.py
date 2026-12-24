"""Regression contracts for people operations and procurement.

These tests use only synthetic data and an isolated SQLite database.
"""
from datetime import date

import pytest
from pydantic import ValidationError

from universal_os.api.people_routes import AttendanceCreate, LeaveCreate, PayrollCreate, PurchaseCreate


@pytest.mark.parametrize("resource", [
    "leave-requests", "attendance", "payroll-drafts", "purchase-requests",
])
def test_private_records_require_permissions(department_client, resource):
    client, headers = department_client
    path = f"/api/v1/business/{resource}"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers["member"]).status_code == 403


def test_leave_period_rejects_reverse_dates():
    with pytest.raises(ValidationError):
        LeaveCreate(employee_id="synthetic", start_date=date(2026, 12, 3),
                    end_date=date(2026, 12, 1), category="annual")


@pytest.mark.parametrize("minutes", [-1, 1441, 2.5, True])
def test_attendance_requires_valid_integer_minutes(minutes):
    with pytest.raises(ValidationError):
        AttendanceCreate(employee_id="synthetic", work_date=date(2026, 12, 1),
                         site_code="SITE-01", minutes_worked=minutes)


def test_payroll_rejects_excess_deductions_and_nonmonthly_period():
    for period, gross, deduction in [(date(2026, 12, 1), 100, 101),
                                     (date(2026, 12, 2), 100, 10)]:
        with pytest.raises(ValidationError):
            PayrollCreate(employee_id="synthetic", period_start=period,
                          gross_minor=gross, deductions_minor=deduction)


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_purchase_requires_positive_integer_quantity(quantity):
    with pytest.raises(ValidationError):
        PurchaseCreate(reference="PO-01", inventory_id="synthetic", quantity=quantity,
                       unit_cost_minor=100, supplier_name="Synthetic supplier")
