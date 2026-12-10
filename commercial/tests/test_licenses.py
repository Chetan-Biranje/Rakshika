"""Synthetic signatures and authoritative activation denial tests."""
import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from universal_os.core.errors import AccessDenied
from universal_os_commercial.authorization import require_commercial_capability
from universal_os_commercial.licenses import DOMAIN, LicenseDenied, verify_license

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


@pytest.fixture
def signed():
    key = Ed25519PrivateKey.generate()
    claims = {
        "version": 1, "issuer": "coderaksha-license", "audience": "universal-os-commercial",
        "license_id": "synthetic-license-001", "tenant_id": "tenant-a",
        "plan_id": "business", "kind": "authorized_trial",
        "not_before": int(NOW.timestamp()), "expires_at": int((NOW + timedelta(days=30)).timestamp()),
    }

    def sign(**updates):
        payload = json.dumps({**claims, **updates}, separators=(",", ":")).encode()
        return b64(payload) + "." + b64(key.sign(DOMAIN + payload)), hashlib.sha256(payload).hexdigest()

    return key, sign


def test_verified_activation_and_exact_payload_binding(signed):
    key, sign = signed
    envelope, digest = sign()
    calls = []

    def authority(*args):
        calls.append(args)
        return args == ("synthetic-license-001", "tenant-a", digest)

    grant = verify_license(envelope, trusted_key=key.public_key(), tenant_id="tenant-a",
                           activation_check=authority, now=NOW)
    assert grant.plan_id == "business"
    assert len(calls) == 1
    changed, _ = sign(plan_id="enterprise")
    with pytest.raises(LicenseDenied):
        verify_license(changed, trusted_key=key.public_key(), tenant_id="tenant-a",
                       activation_check=authority, now=NOW)


@pytest.mark.parametrize("updates", [
    {"tenant_id": "foreign"},
    {"issuer": "unknown"},
    {"audience": "other-product"},
    {"plan_id": "unknown"},
    {"kind": "unverified_payment"},
    {"not_before": int((NOW + timedelta(seconds=1)).timestamp())},
    {"expires_at": int(NOW.timestamp())},
    {"expires_at": int((NOW + timedelta(days=31)).timestamp())},
    {"expires_at": "9999999999"},
    {"extra": True},
])
def test_invalid_claims_never_reach_authority(signed, updates):
    key, sign = signed
    envelope, _ = sign(**updates)

    def authority(*_):
        pytest.fail("Invalid license reached activation authority")

    with pytest.raises(LicenseDenied):
        verify_license(envelope, trusted_key=key.public_key(), tenant_id="tenant-a",
                       activation_check=authority, now=NOW)


def test_bad_signature_wrong_key_revocation_and_outage(signed):
    key, sign = signed
    envelope, _ = sign()
    payload, signature = envelope.split(".")
    changed = payload + "." + ("A" if signature[0] != "A" else "B") + signature[1:]

    def unavailable(*_):
        raise RuntimeError("Synthetic outage")

    for token, public_key, authority in (
        (changed, key.public_key(), lambda *_: True),
        (envelope, Ed25519PrivateKey.generate().public_key(), lambda *_: True),
        (envelope, key.public_key(), lambda *_: False),
        (envelope, key.public_key(), lambda *_: 1),
        (envelope, key.public_key(), unavailable),
        ("bad.token.extra", key.public_key(), lambda *_: True),
    ):
        with pytest.raises(LicenseDenied):
            verify_license(token, trusted_key=public_key, tenant_id="tenant-a",
                           activation_check=authority, now=NOW)


def test_duplicate_json_claim_denied(signed):
    key, _ = signed
    payload = b'{"version":1,"version":1}'
    envelope = b64(payload) + "." + b64(key.sign(DOMAIN + payload))
    with pytest.raises(LicenseDenied):
        verify_license(envelope, trusted_key=key.public_key(), tenant_id="tenant-a",
                       activation_check=lambda *_: True, now=NOW)


def test_private_guard_requires_role_and_installed_entitled_feature(signed):
    key, sign = signed
    # Use a fresh validity window because the public guard uses real UTC time.
    now = datetime.now(timezone.utc)
    envelope, digest = sign(not_before=int(now.timestamp()) - 1,
                            expires_at=int((now + timedelta(days=1)).timestamp()))
    role = SimpleNamespace(tenant_id="tenant-a", permissions=[SimpleNamespace(key="reports:read")])
    user = SimpleNamespace(tenant_id="tenant-a", is_active=True, is_superuser=False,
                           tenant=SimpleNamespace(id="tenant-a", is_active=True), roles=[role])
    args = dict(permission="reports:read", installed={"business.reporting_extensions"},
                envelope=envelope, trusted_key=key.public_key(),
                activation_check=lambda _, tenant, value: tenant == "tenant-a" and value == digest)
    require_commercial_capability(user, "business.reporting_extensions", **args)
    with pytest.raises(AccessDenied):
        require_commercial_capability(user, "enterprise.governance_extensions", **args)
    with pytest.raises(AccessDenied):
        require_commercial_capability(user, "business.reporting_extensions", **{**args, "installed": set()})
    role.tenant_id = "foreign"
    with pytest.raises(AccessDenied):
        require_commercial_capability(user, "business.reporting_extensions", **args)
