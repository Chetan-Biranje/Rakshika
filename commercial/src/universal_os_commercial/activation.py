"""Private activation authority; all mutations are trusted internal operations.

Use a separate authoritative database. Call each mutation inside a transaction;
never expose these functions directly to HTTP input.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import (
    BigInteger, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from universal_os.billing.plans import PLANS
from universal_os_commercial.licenses import LicenseDenied, verify_license


class AuthorityBase(DeclarativeBase):
    pass


class Purchase(AuthorityBase):
    __tablename__ = "commercial_purchases"
    __table_args__ = (
        UniqueConstraint("provider", "merchant", "order_ref", name="uq_purchase_order"),
        CheckConstraint("amount_minor > 0 AND currency = 'INR'", name="ck_purchase_amount"),
        CheckConstraint("ends_at > starts_at", name="ck_purchase_period"),
        CheckConstraint("plan_id IN ('premium','business','enterprise')", name="ck_purchase_plan"),
    )
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    plan_id: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str] = mapped_column(String(80))
    merchant: Mapped[str] = mapped_column(String(120))
    order_ref: Mapped[str] = mapped_column(String(120))
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    starts_at: Mapped[int] = mapped_column(BigInteger)
    ends_at: Mapped[int] = mapped_column(BigInteger)


class Settlement(AuthorityBase):
    __tablename__ = "commercial_settlements"
    __table_args__ = (
        UniqueConstraint("provider", "merchant", "event_ref", name="uq_settlement_event"),
        UniqueConstraint("provider", "merchant", "payment_ref", name="uq_settlement_payment"),
        CheckConstraint("state IN ('settled','revoked')", name="ck_settlement_state"),
    )
    purchase_id: Mapped[str] = mapped_column(ForeignKey("commercial_purchases.id"), primary_key=True)
    provider: Mapped[str] = mapped_column(String(80))
    merchant: Mapped[str] = mapped_column(String(120))
    event_ref: Mapped[str] = mapped_column(String(120))
    payment_ref: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(16), default="settled")
    revoked_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Activation(AuthorityBase):
    __tablename__ = "commercial_activations"
    __table_args__ = (
        UniqueConstraint("purchase_id", name="uq_activation_purchase"),
        UniqueConstraint("trial_tenant", name="uq_activation_trial_tenant"),
        CheckConstraint(
            "(kind = 'verified_payment' AND purchase_id IS NOT NULL AND trial_tenant IS NULL) OR "
            "(kind = 'authorized_trial' AND purchase_id IS NULL AND trial_tenant = tenant_id "
            "AND trial_tenant IS NOT NULL)", name="ck_activation_source",
        ),
        CheckConstraint("ends_at > starts_at", name="ck_activation_period"),
        CheckConstraint("state IN ('active','revoked')", name="ck_activation_state"),
        CheckConstraint("plan_id IN ('premium','business','enterprise')", name="ck_activation_plan"),
    )
    license_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    payload_digest: Mapped[str] = mapped_column(String(64))
    plan_id: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(24))
    purchase_id: Mapped[str | None] = mapped_column(ForeignKey("commercial_purchases.id"), nullable=True)
    trial_tenant: Mapped[str | None] = mapped_column(String(80), nullable=True)
    starts_at: Mapped[int] = mapped_column(BigInteger)
    ends_at: Mapped[int] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(16), default="active")
    revoked_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Renewal(AuthorityBase):
    """One explicitly registered successor purchase for an existing paid term."""
    __tablename__ = "commercial_renewals"
    predecessor_id: Mapped[str] = mapped_column(ForeignKey("commercial_purchases.id"), primary_key=True)
    successor_id: Mapped[str] = mapped_column(
        ForeignKey("commercial_purchases.id"), unique=True, nullable=False,
    )


@dataclass(frozen=True, slots=True)
class VerifiedSettlement:
    """Output of a future authenticated provider adapter, NOT a webhook schema.

    The adapter must independently verify provider/account, captured or settled
    payment, order metadata and event authenticity before constructing this.
    Constructing this object alone is not payment verification.
    """
    provider: str
    merchant: str
    order_ref: str
    event_ref: str
    payment_ref: str
    amount_minor: int
    currency: str
    status: Literal["settled"]


def require_text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise LicenseDenied("Invalid authority record.")


def current_epoch(now=None):
    now = datetime.now(timezone.utc) if now is None else now
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise LicenseDenied("Invalid authority clock.")
    return int(now.timestamp())


def register_purchase(session, *, purchase_id, tenant_id, plan_id, provider, merchant,
                      order_ref, starts_at, ends_at):
    """Register an immutable, server-priced, tax-exclusive annual order."""
    for value, limit in ((purchase_id, 80), (tenant_id, 80), (provider, 80),
                         (merchant, 120), (order_ref, 120)):
        require_text(value, limit)
    if plan_id not in {"premium", "business", "enterprise"}:
        raise LicenseDenied("Invalid paid plan.")
    if (type(starts_at) is not int or type(ends_at) is not int
            or not 0 <= starts_at < ends_at <= 4102444800
            or not 365 * 86400 <= ends_at - starts_at <= 366 * 86400):
        raise LicenseDenied("Invalid annual period.")
    row = Purchase(id=purchase_id, tenant_id=tenant_id, plan_id=plan_id, provider=provider,
                   merchant=merchant, order_ref=order_ref, amount_minor=PLANS[plan_id].price_inr * 100,
                   currency="INR", starts_at=starts_at, ends_at=ends_at)
    session.add(row)
    session.flush()
    return row


def locked_purchase(session, purchase_id):
    row = session.scalar(select(Purchase).where(Purchase.id == purchase_id).with_for_update())
    if row is None:
        raise LicenseDenied("Unknown purchase.")
    return row


def record_settlement(session, purchase_id, evidence):
    """Match trusted evidence to a server-created purchase; never call on raw JSON."""
    if not isinstance(evidence, VerifiedSettlement):
        raise LicenseDenied("Verified settlement required.")
    order = locked_purchase(session, purchase_id)
    for value, limit in ((evidence.event_ref, 120), (evidence.payment_ref, 120)):
        require_text(value, limit)
    if (evidence.status != "settled" or type(evidence.amount_minor) is not int
            or (evidence.provider, evidence.merchant, evidence.order_ref,
                evidence.amount_minor, evidence.currency)
            != (order.provider, order.merchant, order.order_ref, order.amount_minor, order.currency)):
        raise LicenseDenied("Settlement does not match purchase.")
    existing = session.get(Settlement, order.id)
    if existing is not None:
        if (existing.provider, existing.merchant, existing.event_ref, existing.payment_ref) == (
                evidence.provider, evidence.merchant, evidence.event_ref, evidence.payment_ref):
            return existing.state == "settled"
        raise LicenseDenied("Purchase already has a different settlement.")
    row = Settlement(purchase_id=order.id, provider=evidence.provider, merchant=evidence.merchant,
                     event_ref=evidence.event_ref, payment_ref=evidence.payment_ref)
    session.add(row)
    # Unique payment and event keys also prevent cross-purchase reuse in concurrent transactions.
    session.flush()
    return True


def activate(session, envelope, *, tenant_id, trusted_key, purchase_id=None,
             trial_authorized=False, now=None):
    """Register an externally signed grant after independent payment/trial authorization.

    The staging callback captures the signed identity, not a live access decision.
    Access is possible only after this transaction commits and active() succeeds.
    """
    captured = []

    def capture(license_id, signed_tenant, digest):
        captured.append((license_id, signed_tenant, digest))
        return True

    grant = verify_license(envelope, trusted_key=trusted_key, tenant_id=tenant_id,
                           activation_check=capture, now=now)
    license_id, _, digest = captured[0]
    start, end = int(grant.starts_at.timestamp()), int(grant.expires_at.timestamp())
    if grant.kind == "verified_payment":
        if purchase_id is None or trial_authorized:
            raise LicenseDenied("Settled purchase required.")
        order = locked_purchase(session, purchase_id)
        settlement = session.get(Settlement, purchase_id)
        if (settlement is None or settlement.state != "settled"
                or (order.tenant_id, order.plan_id, order.starts_at, order.ends_at)
                != (tenant_id, grant.plan_id, start, end)):
            raise LicenseDenied("Paid grant does not match a current settlement.")
        trial_tenant = None
    else:
        if trial_authorized is not True or purchase_id is not None:
            raise LicenseDenied("Independent trial authorization required.")
        trial_tenant = tenant_id
    existing = session.get(Activation, license_id)
    if existing is not None:
        if (existing.tenant_id, existing.payload_digest, existing.purchase_id, existing.trial_tenant) == (
                tenant_id, digest, purchase_id, trial_tenant) and existing.state == "active":
            return existing
        raise LicenseDenied("License already registered or revoked.")
    row = Activation(license_id=license_id, tenant_id=tenant_id, payload_digest=digest,
                     plan_id=grant.plan_id, kind=grant.kind, purchase_id=purchase_id,
                     trial_tenant=trial_tenant, starts_at=start, ends_at=end)
    session.add(row)
    session.flush()
    return row


def active(session, license_id, tenant_id, digest, *, now=None):
    """Current authoritative decision, no positive cache or client status."""
    epoch = current_epoch(now)
    row = session.scalar(select(Activation).where(
        Activation.license_id == license_id, Activation.tenant_id == tenant_id,
        Activation.payload_digest == digest, Activation.state == "active",
        Activation.starts_at <= epoch, Activation.ends_at > epoch,
    ).execution_options(populate_existing=True))
    if row is None:
        return False
    if row.kind == "authorized_trial":
        return row.trial_tenant == tenant_id and row.purchase_id is None
    order = session.scalar(select(Purchase).where(Purchase.id == row.purchase_id))
    settlement = session.scalar(select(Settlement).where(
        Settlement.purchase_id == row.purchase_id, Settlement.state == "settled",
    ))
    return (order is not None and settlement is not None
            and (order.tenant_id, order.plan_id, order.starts_at, order.ends_at)
            == (tenant_id, row.plan_id, row.starts_at, row.ends_at))


def authority_callback(factory):
    """One fresh session per decision, intended for the existing license verifier."""
    def check(license_id, tenant_id, digest):
        with factory() as session:
            return active(session, license_id, tenant_id, digest)
    return check


def revoke_license(session, license_id, tenant_id):
    row = session.scalar(select(Activation).where(
        Activation.license_id == license_id, Activation.tenant_id == tenant_id,
    ).with_for_update())
    if row is None:
        raise LicenseDenied("Unknown activation.")
    if row.state == "active":
        row.state, row.revoked_at = "revoked", current_epoch()
    session.flush()


def revoke_settlement(session, purchase_id):
    """Trusted refund/chargeback/cancellation handling; permanently deny its grant."""
    locked_purchase(session, purchase_id)
    row = session.get(Settlement, purchase_id)
    if row is None:
        raise LicenseDenied("Unknown settlement.")
    if row.state == "settled":
        row.state, row.revoked_at = "revoked", current_epoch()
    session.flush()
