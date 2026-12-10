"""Accounting drafts and posted double-entry journals, scoped to one tenant."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.api.business_routes import (
    Code, Input, Name, change_record, create_record, find_record, list_records,
)
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import require_department
from universal_os.core.errors import AccessDenied
from universal_os.db import get_session
from universal_os.models import Customer, InvoiceDraft, JournalEntry, LedgerAccount, User

router = APIRouter(prefix="/accounting", tags=["accounting foundation"])
ACCOUNT = ("code", "name", "kind")
JOURNAL = ("reference", "entry_date", "memo", "lines", "total_minor", "status", "posted_by")
INVOICE = ("reference", "customer_id", "invoice_date", "lines", "subtotal_minor", "tax_minor", "total_minor")
MAX_LINE_MINOR = 1000000000000


class AccountCreate(Input):
    code: Code
    name: Name
    kind: Literal["asset", "liability", "equity", "income", "expense"]


class JournalLine(Input):
    account_id: str = Field(min_length=1, max_length=36)
    debit_minor: int = Field(default=0, strict=True, ge=0, le=MAX_LINE_MINOR)
    credit_minor: int = Field(default=0, strict=True, ge=0, le=MAX_LINE_MINOR)

    @model_validator(mode="after")
    def one_side(self):
        if (self.debit_minor > 0) == (self.credit_minor > 0):
            raise ValueError("Each line needs exactly one positive debit or credit.")
        return self


class JournalCreate(Input):
    reference: Code
    entry_date: date
    memo: str = Field(min_length=2, max_length=240)
    lines: list[JournalLine] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def balanced(self):
        debit = sum(line.debit_minor for line in self.lines)
        credit = sum(line.credit_minor for line in self.lines)
        if debit != credit or len({line.account_id for line in self.lines}) < 2:
            raise ValueError("Journal must balance across at least two accounts.")
        return self


class InvoiceLine(Input):
    description: Name
    quantity: int = Field(strict=True, ge=1, le=100000)
    unit_price_minor: int = Field(strict=True, ge=1, le=MAX_LINE_MINOR)
    tax_bps: int = Field(strict=True, ge=0, le=10000)


class InvoiceCreate(Input):
    reference: Code
    customer_id: str = Field(min_length=1, max_length=36)
    invoice_date: date
    lines: list[InvoiceLine] = Field(min_length=1, max_length=100)


def invoice_amounts(lines):
    """Compute INR paise with explicit half-up rounding on each line."""
    result = []
    for line in lines:
        net = line.quantity * line.unit_price_minor
        tax = (net * line.tax_bps + 5000) // 10000
        result.append({**line.model_dump(), "subtotal_minor": net,
                       "tax_minor": tax, "total_minor": net + tax})
    subtotal = sum(line["subtotal_minor"] for line in result)
    tax = sum(line["tax_minor"] for line in result)
    if subtotal + tax > 1000000000000000:
        raise HTTPException(422, detail="Invoice total exceeds supported draft limit.")
    return result, subtotal, tax


def verify_accounts(session, tenant_id, lines):
    ids = {line["account_id"] for line in lines}
    found = set(session.scalars(select(LedgerAccount.id).where(
        LedgerAccount.tenant_id == tenant_id, LedgerAccount.id.in_(ids),
    )).all())
    if ids != found:
        raise HTTPException(422, detail="Journal includes an unavailable account.")


@router.get("/accounts")
def list_accounts(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(LedgerAccount, ACCOUNT, "D03", user, session, limit, offset)


@router.post("/accounts", status_code=201)
def create_account(body: AccountCreate, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    return create_record(LedgerAccount, ACCOUNT, "D03", user, session, body.model_dump())


@router.get("/journals")
def list_journals(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(JournalEntry, JOURNAL, "D03", user, session, limit, offset)


@router.post("/journals", status_code=201)
def create_journal(body: JournalCreate, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D03", "manage")
    values = body.model_dump()
    verify_accounts(session, user.tenant_id, values["lines"])
    values["total_minor"] = sum(line.debit_minor for line in body.lines)
    return create_record(JournalEntry, JOURNAL, "D03", user, session, values)


@router.post("/journals/{record_id}/post")
def post_journal(record_id: str, user: User = Depends(get_current_user),
                 session: Session = Depends(get_session)):
    require_department(user, "D03", "approve")
    item = find_record(JournalEntry, record_id, user, session)
    if item.created_by == user.id:
        raise AccessDenied("A journal creator cannot post their own entry.")
    # Revalidate the immutable stored snapshot before posting.
    validated = JournalCreate(reference=item.reference, entry_date=item.entry_date,
                              memo=item.memo, lines=item.lines)
    verify_accounts(session, user.tenant_id, item.lines)
    if sum(line.debit_minor for line in validated.lines) != item.total_minor:
        raise HTTPException(409, detail="Stored journal total does not match its lines.")
    return change_record(JournalEntry, item, user, session, JOURNAL,
                         [JournalEntry.status == "draft", JournalEntry.created_by != user.id],
                         {"status": "posted", "posted_by": user.id}, {"status": "posted"})


@router.get("/trial-balance")
def trial_balance(through: date, user: User = Depends(get_current_user),
                  session: Session = Depends(get_session)):
    require_department(user, "D03", "read")
    # Bounded snapshot aggregation for development; use normalized ledger lines
    # and period-close controls before production-sized financial reporting.
    rows = session.scalars(select(JournalEntry).where(
        JournalEntry.tenant_id == user.tenant_id, JournalEntry.status == "posted",
        JournalEntry.entry_date <= through,
    ).order_by(JournalEntry.id).limit(10001)).all()
    if len(rows) > 10000:
        raise HTTPException(409, detail="Trial balance exceeds development aggregation limit.")
    balances = {}
    for row in rows:
        for line in row.lines:
            account = balances.setdefault(line["account_id"], [0, 0])
            account[0] += line["debit_minor"]
            account[1] += line["credit_minor"]
    total_debit = sum(values[0] for values in balances.values())
    total_credit = sum(values[1] for values in balances.values())
    return {"currency": "INR", "through": through.isoformat(), "items": [
        {"account_id": key, "debit_minor": value[0], "credit_minor": value[1],
         "net_debit_minor": value[0] - value[1]} for key, value in sorted(balances.items())
    ], "total_debit_minor": total_debit, "total_credit_minor": total_credit,
        "balanced": total_debit == total_credit}


@router.get("/invoice-drafts")
def list_invoices(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(InvoiceDraft, INVOICE, "D03", user, session, limit, offset)


@router.post("/invoice-drafts", status_code=201)
def create_invoice(body: InvoiceCreate, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D03", "manage")
    find_record(Customer, body.customer_id, user, session)
    lines, subtotal, tax = invoice_amounts(body.lines)
    values = body.model_dump(exclude={"lines"})
    values.update(lines=lines, subtotal_minor=subtotal, tax_minor=tax, total_minor=subtotal + tax)
    return create_record(InvoiceDraft, INVOICE, "D03", user, session, values)
