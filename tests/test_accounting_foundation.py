"""Synthetic accounting contract and authorization cases."""
from datetime import date

import pytest
from pydantic import ValidationError

from universal_os.api.accounting_routes import InvoiceLine, JournalCreate, JournalLine, invoice_amounts


def test_balanced_journal_requires_two_accounts_and_equal_amounts():
    values = dict(reference="J-01", entry_date=date(2026, 12, 1), memo="Synthetic journal")
    valid = [{"account_id": "a", "debit_minor": 100}, {"account_id": "b", "credit_minor": 100}]
    assert len(JournalCreate(**values, lines=valid).lines) == 2
    for lines in [
        [valid[0], {"account_id": "b", "credit_minor": 99}],
        [valid[0], {"account_id": "a", "credit_minor": 100}],
    ]:
        with pytest.raises(ValidationError):
            JournalCreate(**values, lines=lines)


@pytest.mark.parametrize("debit,credit", [(0, 0), (1, 1), (-1, 1), (True, 0)])
def test_journal_line_rejects_invalid_sides(debit, credit):
    with pytest.raises(ValidationError):
        JournalLine(account_id="a", debit_minor=debit, credit_minor=credit)


def test_invoice_uses_integer_paise_and_line_half_up_rounding():
    line = InvoiceLine(description="Synthetic item", quantity=1, unit_price_minor=105, tax_bps=1000)
    lines, subtotal, tax = invoice_amounts([line])
    assert subtotal == 105
    assert tax == 11
    assert lines[0]["total_minor"] == 116


@pytest.mark.parametrize("resource", ["accounts", "journals", "invoice-drafts", "trial-balance?through=2026-12-01"])
def test_accounting_requires_finance_permission(department_client, resource):
    client, headers = department_client
    path = f"/api/v1/accounting/{resource}"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers["member"]).status_code == 403
