"""Verify signed license envelopes and current server-side activation state."""
import base64
import binascii
import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from universal_os.billing.entitlements import VerifiedGrant, valid_grant

ISSUER = "coderaksha-license"
AUDIENCE = "universal-os-commercial"
DOMAIN = b"universal-os-license-v1\x00"
ENCODED = re.compile(r"[A-Za-z0-9_-]+")
MAX_ENVELOPE = 8192


class LicenseDenied(Exception):
    """A generic denial; never expose tokens or provider errors in responses."""


class Claims(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Literal[1]
    issuer: Literal["coderaksha-license"]
    audience: Literal["universal-os-commercial"]
    license_id: str = Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")
    tenant_id: str = Field(min_length=1, max_length=80)
    plan_id: Literal["premium", "business", "enterprise"]
    kind: Literal["verified_payment", "authorized_trial"]
    not_before: int = Field(ge=0, le=4102444800)
    expires_at: int = Field(ge=0, le=4102444800)


def decode_part(value: str) -> bytes:
    if not ENCODED.fullmatch(value):
        raise LicenseDenied("Invalid license.")
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (ValueError, binascii.Error) as exc:
        raise LicenseDenied("Invalid license.") from exc
    if base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii") != value:
        raise LicenseDenied("Invalid license.")
    return raw


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate claim")
        result[key] = value
    return result


def verify_license(
    envelope: str,
    *,
    trusted_key: Ed25519PublicKey,
    tenant_id: str,
    activation_check: Callable[[str, str, str], bool],
    now: datetime | None = None,
) -> VerifiedGrant:
    """Accept only a signed, current grant recognized by a trusted authority.

    The activation callback must check a current authoritative record for the
    license ID, tenant ID and SHA-256 digest of the exact signed payload. It
    must reject unpaid, cancelled, revoked or superseded authorizations.
    It must not rely on a client-supplied status or a stale cache.
    """
    now = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(trusted_key, Ed25519PublicKey)
            or not isinstance(envelope, str)
            or not 1 <= len(envelope) <= MAX_ENVELOPE
            or not isinstance(now, datetime) or now.utcoffset() is None
            or not tenant_id):
        raise LicenseDenied("Invalid license.")
    try:
        encoded, signed = envelope.split(".")
        payload, signature = decode_part(encoded), decode_part(signed)
        if len(signature) != 64:
            raise LicenseDenied("Invalid license.")
        trusted_key.verify(signature, DOMAIN + payload)
        claims = Claims.model_validate(json.loads(payload, object_pairs_hook=unique_object))
    except (InvalidSignature, ValidationError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise LicenseDenied("Invalid license.") from exc

    grant = VerifiedGrant(
        claims.tenant_id, claims.plan_id, claims.kind,
        datetime.fromtimestamp(claims.not_before, tz=timezone.utc),
        datetime.fromtimestamp(claims.expires_at, tz=timezone.utc),
    )
    if not valid_grant(grant, tenant_id, now):
        raise LicenseDenied("Invalid or expired license.")
    if grant.expires_at - grant.starts_at > timedelta(days=366):
        raise LicenseDenied("Invalid license period.")

    digest = hashlib.sha256(payload).hexdigest()
    try:
        allowed = activation_check(claims.license_id, tenant_id, digest)
    except Exception as exc:
        # No payment or revocation state may be inferred from an outage.
        raise LicenseDenied("License activation unavailable.") from exc
    if allowed is not True:
        raise LicenseDenied("License activation denied.")
    return grant
