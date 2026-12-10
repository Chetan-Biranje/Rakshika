"""Synthetic paid issuance, annual renewal and authority reporting."""
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from universal_os_commercial.activation import (
    Activation, VerifiedSettlement, active, record_settlement, register_purchase, revoke_settlement,
)
from universal_os_commercial.authority_schema import initialize_empty_authority
from universal_os_commercial.issuance import issue_paid_license, prepare_renewal
from universal_os_commercial.licenses import LicenseDenied, verify_license
from universal_os_commercial.reporting import license_summary

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
START = int(NOW.timestamp())
END = START + 365 * 86400


@pytest.fixture
def factory():
    engine = create_engine("sqlite://")
    initialize_empty_authority(engine)
    try:
        with sessionmaker(bind=engine).begin() as session:
            register_purchase(session, purchase_id="purchase-a", tenant_id="tenant-a",
                              plan_id="business", provider="synthetic", merchant="fixture",
                              order_ref="order-a", starts_at=START, ends_at=END)
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()


def settle(factory, purchase="purchase-a", order="order-a", suffix="a"):
    with factory.begin() as session:
        assert record_settlement(session, purchase, VerifiedSettlement(
            "synthetic", "fixture", order, "event-" + suffix, "payment-" + suffix,
            499900, "INR", "settled",
        ))


def issue(factory, key, purchase="purchase-a", tenant="tenant-a", now=NOW, signer=None):
    return issue_paid_license(factory, purchase_id=purchase, tenant_id=tenant,
                              signer=key.sign if signer is None else signer,
                              trusted_key=key.public_key(), now=now)


def verify(factory, key, envelope, now):
    def authority(license_id, tenant_id, digest):
        with factory() as session:
            return active(session, license_id, tenant_id, digest, now=now)

    return verify_license(envelope, trusted_key=key.public_key(), tenant_id="tenant-a",
                          activation_check=authority, now=now)


def test_issuance_requires_settlement_and_correct_signer(factory):
    key = Ed25519PrivateKey.generate()
    with pytest.raises(LicenseDenied):
        issue(factory, key)
    settle(factory)
    with pytest.raises(LicenseDenied):
        issue(factory, key, tenant="other")
    with pytest.raises(LicenseDenied):
        issue(factory, key, signer=Ed25519PrivateKey.generate().sign)
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Activation)) == 0
    first = issue(factory, key)
    assert issue(factory, key) == first
    assert verify(factory, key, first, NOW).plan_id == "business"
    with factory() as session:
        assert license_summary(session, "tenant-a", now=NOW)["counts"]["active_paid"] == 1
        assert sum(license_summary(session, "other", now=NOW)["counts"].values()) == 0
    with factory.begin() as session:
        revoke_settlement(session, "purchase-a")
    with pytest.raises(LicenseDenied):
        issue(factory, key)
    with pytest.raises(LicenseDenied):
        verify(factory, key, first, NOW)
    with factory() as session:
        assert license_summary(session, "tenant-a", now=NOW)["counts"]["revoked"] == 1


def test_renewal_does_not_charge_or_activate_early(factory):
    key = Ed25519PrivateKey.generate()
    kwargs = dict(predecessor_id="purchase-a", successor_id="purchase-b", tenant_id="tenant-a",
                  provider="synthetic", merchant="fixture", order_ref="order-b")
    with pytest.raises(LicenseDenied):
        prepare_renewal(factory, **kwargs)
    settle(factory)
    old = issue(factory, key)
    with pytest.raises(LicenseDenied):
        prepare_renewal(factory, **{**kwargs, "tenant_id": "other"})
    renewal = prepare_renewal(factory, **kwargs)
    assert renewal["starts_at"] == END
    assert renewal["amount_minor"] == 499900
    with pytest.raises(LicenseDenied):
        prepare_renewal(factory, **{**kwargs, "successor_id": "purchase-c", "order_ref": "order-c"})
    later = datetime.fromtimestamp(END, tz=timezone.utc)
    with pytest.raises(LicenseDenied):
        issue(factory, key, "purchase-b", now=later)
    settle(factory, "purchase-b", "order-b", "b")
    with pytest.raises(LicenseDenied):
        issue(factory, key, "purchase-b")
    with pytest.raises(LicenseDenied):
        verify(factory, key, old, later)
    renewed = issue(factory, key, "purchase-b", now=later)
    assert renewed != old
    assert verify(factory, key, renewed, later).plan_id == "business"
    with factory() as session:
        counts = license_summary(session, "tenant-a", now=later)["counts"]
        assert counts["active_paid"] == counts["expired"] == 1
