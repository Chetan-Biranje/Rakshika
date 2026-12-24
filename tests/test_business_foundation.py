"""Business module contract cases using the isolated department fixture."""

from universal_os.api.business_routes import ExpenseCreate, StockAdjustment
from pydantic import ValidationError
import pytest


@pytest.mark.parametrize("amount", [0, -1, 1.5, True])
def test_expense_rejects_invalid_minor_units(amount):
    with pytest.raises(ValidationError):
        ExpenseCreate(reference="EXP-01", amount_minor=amount, description="Synthetic expense")


def test_stock_adjustment_requires_integer_version_and_delta():
    with pytest.raises(ValidationError):
        StockAdjustment(delta=1.5, expected_version=1, reason="Synthetic movement")
    with pytest.raises(ValidationError):
        StockAdjustment(delta=2, expected_version=0, reason="Synthetic movement")


@pytest.mark.parametrize("resource", ["employees", "leads", "expenses", "inventory"])
def test_business_routes_require_department_permission(department_client, resource):
    client, headers = department_client
    path = f"/api/v1/business/{resource}"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers["member"]).status_code == 403
