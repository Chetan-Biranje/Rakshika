"""Isolated sandbox receipts and tenant-specific billing status preview.

No import of the production activation models or VerifiedSettlement.
No license issuance, checkout, charging, or automatic provider mutation.
"""
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, UniqueConstraint, inspect, select, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from universal_os.billing.plans import PLANS
from universal_os_commercial.razorpay_test import SandboxDenied, require_id, verify_webhook


class SandboxBase(DeclarativeBase):
    pass


class TestOrder(SandboxBase):
    __tablename__ = "sandbox_orders"
    __table_args__ = (
        UniqueConstraint("account_id", "order_ref", name="uq_sandbox_order"),
        UniqueConstraint("account_id", "payment_ref", name="uq_sandbox_payment"),
        CheckConstraint("state IN ('pending','captured_test','refund_review')", name="ck_sandbox_state"),
        CheckConstraint("amount_minor > 0", name="ck_sandbox_amount"),
    )
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    account_id: Mapped[str] = mapped_column(String(84))
    order_ref: Mapped[str] = mapped_column(String(86))
    plan_id: Mapped[str] = mapped_column(String(20))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    payment_ref: Mapped[str | None] = mapped_column(String(84), nullable=True)
    state: Mapped[str] = mapped_column(String(20), default="pending")


class TestReceipt(SandboxBase):
    __tablename__ = "sandbox_receipts"
    __table_args__ = (
        UniqueConstraint("account_id", "body_digest", name="uq_sandbox_receipt"),
    )
    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("sandbox_orders.id"), index=True)
    account_id: Mapped[str] = mapped_column(String(84))
    body_digest: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(24))


def initialize_empty_sandbox(engine):
    """Explicit initialization on a dedicated disposable DB, never core/authority."""
    if engine.dialect.name not in {"sqlite", "postgresql"}:
        raise SandboxDenied("Unsupported database.")
    with engine.begin() as connection:
        inspector = inspect(connection)
        if inspector.get_table_names() or inspector.get_view_names():
            raise SandboxDenied("Sandbox database must be empty.")
        SandboxBase.metadata.create_all(connection)


def register_test_order(session, *, record_id, tenant_id, account_id, order_ref, plan_id):
    if (not isinstance(record_id, str) or not 0 < len(record_id) <= 80
            or not isinstance(tenant_id, str) or not 0 < len(tenant_id) <= 80
            or plan_id not in {"premium", "business", "enterprise"}):
        raise SandboxDenied("Invalid test order.")
    row = TestOrder(id=record_id, tenant_id=tenant_id,
                    account_id=require_id(account_id, "acc"),
                    order_ref=require_id(order_ref, "order"), plan_id=plan_id,
                    amount_minor=PLANS[plan_id].price_inr * 100)
    session.add(row)
    session.flush()


def process_test_webhook(factory, raw_body, signature, *, secret, account_id, reader):
    """Trusted internal service. The reader must use this account's test credentials.

    The signed event is only a hint; reconcile current payment and order state
    via authenticated GETs before updating the isolated sandbox records.
    """
    notice = verify_webhook(raw_body, signature, secret=secret, account_id=account_id)
    payment = reader.payment(notice.payment_id)
    if not isinstance(payment, dict):
        raise SandboxDenied("Invalid payment response.")
    order_ref = require_id(payment.get("order_id"), "order")
    if payment.get("id") != notice.payment_id or payment.get("entity") != "payment":
        raise SandboxDenied("Payment identity mismatch.")
    with factory.begin() as session:
        row = session.scalar(select(TestOrder).where(
            TestOrder.account_id == account_id, TestOrder.order_ref == order_ref,
        ).with_for_update())
        if row is None:
            raise SandboxDenied("Unregistered sandbox order.")
        order = reader.order(order_ref)
        if (not isinstance(order, dict) or order.get("entity") != "order"
                or order.get("id") != order_ref
                or type(order.get("amount")) is not int or order["amount"] != row.amount_minor
                or order.get("currency") != "INR"
                or type(payment.get("amount")) is not int or payment["amount"] != row.amount_minor
                or payment.get("currency") != "INR"):
            raise SandboxDenied("Provider amount, currency or order mismatch.")
        if row.payment_ref is not None and row.payment_ref != notice.payment_id:
            raise SandboxDenied("Order already linked to another test payment.")
        refunded = payment.get("amount_refunded")
        if type(refunded) is not int or not 0 <= refunded <= row.amount_minor:
            raise SandboxDenied("Invalid refund amount.")
        # A signed processed refund permanently blocks this test order.
        # A stale captured snapshot cannot reverse that decision.
        if notice.kind == "refund.processed" or refunded > 0 or row.state == "refund_review":
            state = "refund_review"
        elif (payment.get("status") == "captured" and payment.get("captured") is True
              and order.get("status") == "paid"
              and type(order.get("amount_paid")) is int and order["amount_paid"] == row.amount_minor
              and type(order.get("amount_due")) is int and order["amount_due"] == 0):
            state = "captured_test"
        else:
            raise SandboxDenied("Current provider state is not captured and paid.")
        receipt_id = account_id + ":" + notice.body_digest
        existing = session.get(TestReceipt, receipt_id)
        if existing is not None and existing.order_id != row.id:
            raise SandboxDenied("Receipt already bound to another order.")
        row.payment_ref = notice.payment_id
        row.state = state
        if existing is None:
            session.add(TestReceipt(id=receipt_id, order_id=row.id, account_id=account_id,
                                    body_digest=notice.body_digest, kind=notice.kind))
        session.flush()
        result = {"test_mode": True, "state": state, "replayed": existing is not None,
                  "license_activated": False}
    return result


def billing_summary(session, tenant_id):
    """Internal tenant-specific counts. Caller must authorize the admin request."""
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise SandboxDenied("Tenant required.")
    rows = session.execute(select(TestOrder.state, func.count()).where(
        TestOrder.tenant_id == tenant_id,
    ).group_by(TestOrder.state)).all()
    counts = dict.fromkeys(("pending", "captured_test", "refund_review"), 0)
    counts.update({key: int(value) for key, value in rows})
    return {"test_mode": True, "counts": counts, "real_revenue_minor": 0,
            "license_activated": False}
