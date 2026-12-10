"""Independent authority storage and synthetic settlement binding tests."""
import base64
import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from universal_os_commercial.activation import (
    VerifiedSettlement, activate, active, record_settlement, register_purchase,
    revoke_license, revoke_settlement,
)
from universal_os_commercial.authority_schema import initialize_empty_authority
from universal_os_commercial.licenses import DOMAIN, LicenseDenied, verify_license

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
START = int(NOW.timestamp())
END = START + 365 * 86400


@pytest.fixture
def factory():
    engine = create_engine("sqlite://")
    initialize_empty_authority(engine)
    try:
        yield sessionmaker(bind=engine, expire_on_commit=False)
    finally:
        engine.dispose()


def token(key, *, license_id="synthetic-license-001", tenant="tenant-a",
          kind="verified_payment", plan="business", end=END):
    payload = json.dumps({
        "version": 1, "issuer": "coderaksha-license", "audience": "universal-os-commercial",
        "license_id": license_id, "tenant_id": tenant, "plan_id": plan,
        "kind": kind, "not_before": START, "expires_at": end,
    }).encode()

    def b64(raw):
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    return b64(payload) + "." + b64(key.sign(DOMAIN + payload))


def purchase(session, ident="order-a", tenant="tenant-a"):
    return register_purchase(session, purchase_id=ident, tenant_id=tenant,
                             plan_id="business", provider="synthetic", merchant="merchant-a",
                             order_ref=ident, starts_at=START, ends_at=END)


EVIDENCE = VerifiedSettlement("synthetic", "merchant-a", "order-a", "event-a",
                              "payment-a", 499900, "INR", "settled")


def verify(factory, key, envelope, tenant="tenant-a"):
    def authority(license_id, tenant_id, digest):
        with factory() as session:
            return active(session, license_id, tenant_id, digest, now=NOW)
    return verify_license(envelope, trusted_key=key.public_key(), tenant_id=tenant,
                          activation_check=authority, now=NOW)


def test_payment_binding_and_revocation(factory):
    key = Ed25519PrivateKey.generate()
    envelope = token(key)
    with factory.begin() as session:
        assert purchase(session).amount_minor == 499900
    with factory.begin() as session:
        with pytest.raises(LicenseDenied):
            activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                     purchase_id="order-a", now=NOW)
        for bad in ({"status": "settled"}, replace(EVIDENCE, amount_minor=1),
                    replace(EVIDENCE, currency="USD"), replace(EVIDENCE, merchant="other"),
                    replace(EVIDENCE, provider="other"), replace(EVIDENCE, order_ref="other"),
                    replace(EVIDENCE, status="pending")):
            with pytest.raises(LicenseDenied):
                record_settlement(session, "order-a", bad)
        assert record_settlement(session, "order-a", EVIDENCE) is True
        assert record_settlement(session, "order-a", EVIDENCE) is True
    with factory.begin() as session:
        with pytest.raises(LicenseDenied):
            activate(session, token(key, plan="enterprise"), tenant_id="tenant-a",
                     trusted_key=key.public_key(), purchase_id="order-a", now=NOW)
        with pytest.raises(LicenseDenied):
            activate(session, token(key, tenant="tenant-b"), tenant_id="tenant-b",
                     trusted_key=key.public_key(), purchase_id="order-a", now=NOW)
        row = activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                       purchase_id="order-a", now=NOW)
        assert row.state == "active"
    assert verify(factory, key, envelope).plan_id == "business"
    with factory.begin() as session:
        assert activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                        purchase_id="order-a", now=NOW).license_id == row.license_id
    with pytest.raises(IntegrityError), factory.begin() as session:
        activate(session, token(key, license_id="synthetic-license-002"), tenant_id="tenant-a",
                 trusted_key=key.public_key(), purchase_id="order-a", now=NOW)
    with factory.begin() as session:
        revoke_settlement(session, "order-a")
        assert record_settlement(session, "order-a", EVIDENCE) is False
    with pytest.raises(LicenseDenied):
        verify(factory, key, envelope)
    with factory.begin() as session:
        with pytest.raises(LicenseDenied):
            activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                     purchase_id="order-a", now=NOW)


def test_payment_reference_cannot_activate_another_purchase(factory):
    with factory.begin() as session:
        purchase(session)
        purchase(session, "order-b", "tenant-b")
        record_settlement(session, "order-a", EVIDENCE)
    with pytest.raises(IntegrityError), factory.begin() as session:
        record_settlement(session, "order-b", replace(EVIDENCE, order_ref="order-b", event_ref="event-b"))


def test_trial_once_even_after_revocation(factory):
    key = Ed25519PrivateKey.generate()
    envelope = token(key, kind="authorized_trial", end=START + 30 * 86400)
    with factory.begin() as session:
        with pytest.raises(LicenseDenied):
            activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(), now=NOW)
        row = activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                       trial_authorized=True, now=NOW)
        license_id = row.license_id
    assert verify(factory, key, envelope).kind == "authorized_trial"
    with factory.begin() as session:
        revoke_license(session, license_id, "tenant-a")
        with pytest.raises(LicenseDenied):
            activate(session, envelope, tenant_id="tenant-a", trusted_key=key.public_key(),
                     trial_authorized=True, now=NOW)
    with pytest.raises(LicenseDenied):
        verify(factory, key, envelope)
    with pytest.raises(IntegrityError), factory.begin() as session:
        activate(session, token(key, license_id="synthetic-license-003", kind="authorized_trial",
                               end=START + 30 * 86400), tenant_id="tenant-a",
                 trusted_key=key.public_key(), trial_authorized=True, now=NOW)


def test_schema_is_separate_and_refuses_existing_database():
    engine = create_engine("sqlite://")
    try:
        initialize_empty_authority(engine)
        assert set(inspect(engine).get_table_names()) == {
            "commercial_activations", "commercial_purchases",
            "commercial_settlements", "commercial_schema_revision", "commercial_renewals",
        }
        with pytest.raises(ValueError):
            initialize_empty_authority(engine)
    finally:
        engine.dispose()
