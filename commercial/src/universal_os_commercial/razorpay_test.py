"""Read-only Razorpay test-mode reconciliation; never authorizes paid licenses."""
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from collections.abc import Mapping

import httpx

from universal_os_commercial.licenses import unique_object

MAX_BODY = 256 * 1024
ID = re.compile(r"(?:pay|order|acc)_[A-Za-z0-9]{1,80}")
SIGNATURE = re.compile(r"[0-9a-fA-F]{64}")


class SandboxDenied(Exception):
    """Safe rejection without revealing webhook bodies, signatures or credentials."""


def require_id(value, prefix):
    if not isinstance(value, str) or not ID.fullmatch(value) or not value.startswith(prefix + "_"):
        raise SandboxDenied("Invalid sandbox identifier.")
    return value


@dataclass(frozen=True, slots=True)
class Notice:
    kind: str
    payment_id: str
    body_digest: str


def verify_webhook(raw_body, signature, *, secret, account_id):
    """Authenticate exact bytes before parsing. Secret must be server configured."""
    require_id(account_id, "acc")
    if (not isinstance(secret, bytes) or len(secret) < 16
            or not isinstance(raw_body, bytes) or not 0 < len(raw_body) <= MAX_BODY
            or not isinstance(signature, str) or not SIGNATURE.fullmatch(signature)):
        raise SandboxDenied("Invalid webhook.")
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.lower()):
        raise SandboxDenied("Invalid webhook signature.")
    try:
        event = json.loads(raw_body, object_pairs_hook=unique_object)
        if event["entity"] != "event" or event["account_id"] != account_id:
            raise SandboxDenied("Webhook account mismatch.")
        kind = event["event"]
        if kind == "payment.captured":
            entity = event["payload"]["payment"]["entity"]
            payment_id = require_id(entity["id"], "pay")
            if (entity["entity"] != "payment" or entity["status"] != "captured"
                    or entity["captured"] is not True):
                raise SandboxDenied("Not a captured payment notice.")
        elif kind == "refund.processed":
            entity = event["payload"]["refund"]["entity"]
            payment_id = require_id(entity["payment_id"], "pay")
            if entity["entity"] != "refund" or entity["status"] != "processed":
                raise SandboxDenied("Not a processed refund notice.")
        else:
            raise SandboxDenied("Unsupported sandbox event.")
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError) as exc:
        raise SandboxDenied("Invalid webhook payload.") from exc
    # Header event IDs are not part of the signed body. Bind deduplication to
    # authenticated bytes and independently enforce order/payment uniqueness.
    return Notice(kind, payment_id, hashlib.sha256(raw_body).hexdigest())


class TestReader:
    """Trusted server-side GET-only client using explicitly supplied test credentials."""

    def __init__(self, *, key_id, key_secret, transport=None):
        if (not isinstance(key_id, str) or not re.fullmatch(r"rzp_test_[A-Za-z0-9]{1,100}", key_id)
                or not isinstance(key_secret, str) or not key_secret):
            raise SandboxDenied("Razorpay test credentials required.")
        self._client = httpx.Client(
            base_url="https://api.razorpay.com/v1/",
            auth=(key_id, key_secret), timeout=10.0, follow_redirects=False,
            trust_env=False, transport=transport,
        )

    def close(self):
        self._client.close()

    def _get(self, path):
        try:
            response = self._client.get(path)
            response.raise_for_status()
            if len(response.content) > MAX_BODY:
                raise SandboxDenied("Oversized provider response.")
            result = json.loads(response.content, object_pairs_hook=unique_object)
            if not isinstance(result, Mapping):
                raise SandboxDenied("Invalid provider response.")
            return result
        except (httpx.HTTPError, ValueError, TypeError, RecursionError, UnicodeError) as exc:
            raise SandboxDenied("Test provider reconciliation unavailable.") from exc

    def payment(self, payment_id):
        return self._get("payments/" + require_id(payment_id, "pay"))

    def order(self, order_id):
        return self._get("orders/" + require_id(order_id, "order"))
