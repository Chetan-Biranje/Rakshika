"""Razorpay-shaped synthetic events, no live network or payments."""
import hashlib
import hmac
import json

import httpx
import pytest
from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import sessionmaker

from universal_os_commercial.razorpay_test import SandboxDenied, TestReader as Reader, verify_webhook
from universal_os_commercial.sandbox_billing import (
    TestReceipt as Receipt, billing_summary, initialize_empty_sandbox,
    process_test_webhook, register_test_order,
)

SECRET = b"synthetic-webhook-fixture-only"
ACCOUNT = "acc_fixture"
PAYMENT = "pay_fixture"
ORDER = "order_fixture"


def event(kind="payment.captured", account=ACCOUNT):
    if kind == "refund.processed":
        payload = {"refund": {"entity": {"entity": "refund", "status": "processed",
                                        "payment_id": PAYMENT}}}
    else:
        payload = {"payment": {"entity": {"id": PAYMENT, "entity": "payment",
                                        "status": "captured", "captured": True}}}
    return json.dumps({"entity": "event", "account_id": account, "event": kind,
                       "payload": payload}, separators=(",", ":")).encode()


def sign(raw):
    return hmac.new(SECRET, raw, hashlib.sha256).hexdigest()


@pytest.fixture
def factory():
    engine = create_engine("sqlite://")
    initialize_empty_sandbox(engine)
    try:
        assert set(inspect(engine).get_table_names()) == {"sandbox_orders", "sandbox_receipts"}
        with pytest.raises(SandboxDenied):
            initialize_empty_sandbox(engine)
        factory = sessionmaker(bind=engine)
        with factory.begin() as session:
            register_test_order(session, record_id="test-order-a", tenant_id="tenant-a",
                                account_id=ACCOUNT, order_ref=ORDER, plan_id="business")
        yield factory
    finally:
        engine.dispose()


class FixtureReader:
    def __init__(self):
        self.p = {"id": PAYMENT, "entity": "payment", "order_id": ORDER, "amount": 499900,
                  "currency": "INR", "status": "captured", "captured": True, "amount_refunded": 0}
        self.o = {"id": ORDER, "entity": "order", "amount": 499900, "currency": "INR",
                  "status": "paid", "amount_paid": 499900, "amount_due": 0}

    def payment(self, ident):
        assert ident == PAYMENT
        return dict(self.p)

    def order(self, ident):
        assert ident == ORDER
        return dict(self.o)


def process(factory, reader, raw=None):
    raw = event() if raw is None else raw
    return process_test_webhook(factory, raw, sign(raw), secret=SECRET,
                                account_id=ACCOUNT, reader=reader)


def test_verified_capture_and_monotonic_refund(factory):
    reader = FixtureReader()
    result = process(factory, reader)
    assert result == {"test_mode": True, "state": "captured_test", "replayed": False,
                      "license_activated": False}
    assert process(factory, reader)["replayed"] is True
    assert process(factory, reader, event("refund.processed"))["state"] == "refund_review"
    assert process(factory, reader)["state"] == "refund_review"
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Receipt)) == 2
        summary = billing_summary(session, "tenant-a")
        assert summary["counts"]["refund_review"] == 1
        assert summary["real_revenue_minor"] == 0
        assert sum(billing_summary(session, "tenant-b")["counts"].values()) == 0


def test_refund_first_then_capture_stays_blocked(factory):
    reader = FixtureReader()
    assert process(factory, reader, event("refund.processed"))["state"] == "refund_review"
    assert process(factory, reader)["state"] == "refund_review"


@pytest.mark.parametrize("field,value", [
    ("amount", 1), ("currency", "USD"), ("status", "authorized"),
    ("captured", False), ("order_id", "order_foreign"), ("amount_refunded", -1),
])
def test_mismatched_payment_never_updates(factory, field, value):
    reader = FixtureReader()
    reader.p[field] = value
    with pytest.raises(SandboxDenied):
        process(factory, reader)
    with factory() as session:
        assert billing_summary(session, "tenant-a")["counts"]["pending"] == 1
        assert session.scalar(select(func.count()).select_from(Receipt)) == 0


def test_webhook_authentication_and_duplicate_keys():
    raw = event()
    assert verify_webhook(raw, sign(raw), secret=SECRET, account_id=ACCOUNT).payment_id == PAYMENT
    for invalid, signature in (
        (raw + b" ", sign(raw)), (raw, "0" * 64),
        (event(account="acc_other"), sign(event(account="acc_other"))),
        (event("payment.authorized"), sign(event("payment.authorized"))),
    ):
        with pytest.raises(SandboxDenied):
            verify_webhook(invalid, signature, secret=SECRET, account_id=ACCOUNT)
    duplicated = b'{"entity":"event","entity":"event"}'
    with pytest.raises(SandboxDenied):
        verify_webhook(duplicated, sign(duplicated), secret=SECRET, account_id=ACCOUNT)


def test_reader_uses_test_credentials_and_fixed_get_paths():
    paths = []

    def fixture(request):
        assert request.method == "GET"
        assert request.url.host == "api.razorpay.com"
        paths.append(request.url.path)
        return httpx.Response(200, json={"fixture": True})

    with pytest.raises(SandboxDenied):
        Reader(key_id="rzp_live_fixture", key_secret="fixture")
    reader = Reader(key_id="rzp_test_fixture", key_secret="fixture",
                    transport=httpx.MockTransport(fixture))
    try:
        assert reader.payment(PAYMENT)["fixture"] is True
        assert reader.order(ORDER)["fixture"] is True
        with pytest.raises(SandboxDenied):
            reader.payment("pay_../orders")
    finally:
        reader.close()
    assert paths == ["/v1/payments/pay_fixture", "/v1/orders/order_fixture"]
