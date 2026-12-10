"""Trusted operator/service issuance; signing keys remain outside the application.

No HTTP routes, key loading, payment provider calls or automated charges.
"""
import base64
import hashlib
import json

from sqlalchemy import select

from universal_os_commercial.activation import (
    Activation, Renewal, Settlement, activate, current_epoch, locked_purchase, register_purchase,
)
from universal_os_commercial.licenses import AUDIENCE, DOMAIN, ISSUER, Claims, LicenseDenied


def encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def paid_license_id(order):
    # Stable public identifier, not a secret. Retrying the same purchase does
    # not create another license or alter its signed claims.
    identity = json.dumps([order.tenant_id, order.id], separators=(",", ":")).encode()
    return "paid-" + hashlib.sha256(b"uos-purchase-v1\x00" + identity).hexdigest()


def prepare_renewal(factory, *, predecessor_id, successor_id, tenant_id,
                    provider, merchant, order_ref, term_days=365):
    """Register the next same-tier term after a settled predecessor.

    This does not make a provider order, collect payment, or activate anything.
    A successor may be prepared early, but issuance waits until its start.
    """
    if type(term_days) is not int or term_days not in (365, 366):
        raise LicenseDenied("Invalid annual renewal term.")
    with factory.begin() as session:
        previous = locked_purchase(session, predecessor_id)
        settlement = session.get(Settlement, previous.id)
        if previous.tenant_id != tenant_id or settlement is None or settlement.state != "settled":
            raise LicenseDenied("Renewal predecessor unavailable.")
        prior_grant = session.scalar(select(Activation).where(
            Activation.purchase_id == previous.id,
            Activation.tenant_id == tenant_id,
            Activation.state == "active",
        ))
        if prior_grant is None or session.get(Renewal, previous.id) is not None:
            raise LicenseDenied("Previous paid activation required; successor must be unique.")
        if successor_id == predecessor_id:
            raise LicenseDenied("Renewal requires a new purchase.")
        order = register_purchase(
            session, purchase_id=successor_id, tenant_id=tenant_id, plan_id=previous.plan_id,
            provider=provider, merchant=merchant, order_ref=order_ref,
            starts_at=previous.ends_at, ends_at=previous.ends_at + term_days * 86400,
        )
        session.add(Renewal(predecessor_id=previous.id, successor_id=order.id))
        session.flush()
        result = {"purchase_id": order.id, "starts_at": order.starts_at,
                  "ends_at": order.ends_at, "amount_minor": order.amount_minor,
                  "currency": order.currency}
    return result


def issue_paid_license(factory, *, purchase_id, tenant_id, signer, trusted_key, now=None):
    """Sign an immutable paid grant using a trusted external signer callback.

    The caller must authorize operator access and provide a server-owned signer
    and trusted public key. The callback receives only exact domain-bound bytes.
    Return the envelope only after the activation transaction has committed.
    """
    with factory.begin() as session:
        order = locked_purchase(session, purchase_id)
        settlement = session.get(Settlement, order.id)
        if (order.tenant_id != tenant_id or settlement is None or settlement.state != "settled"
                or not order.starts_at <= current_epoch(now) < order.ends_at):
            raise LicenseDenied("Current settled purchase required.")
        license_id = paid_license_id(order)
        previous = session.scalar(select(Activation).where(Activation.purchase_id == order.id))
        if previous is not None and (previous.license_id != license_id or previous.state != "active"):
            raise LicenseDenied("Existing activation cannot be reissued.")
        claims = Claims(
            version=1, issuer=ISSUER, audience=AUDIENCE, license_id=license_id,
            tenant_id=tenant_id, plan_id=order.plan_id, kind="verified_payment",
            not_before=order.starts_at, expires_at=order.ends_at,
        )
        payload = json.dumps(claims.model_dump(), sort_keys=True, separators=(",", ":")).encode()
        try:
            signature = signer(DOMAIN + payload)
        except Exception as exc:
            raise LicenseDenied("License signer unavailable.") from exc
        if not isinstance(signature, bytes) or len(signature) != 64:
            raise LicenseDenied("Invalid signer response.")
        envelope = encode(payload) + "." + encode(signature)
        # Verifies the returned signature and exact paid binding before commit.
        activate(session, envelope, tenant_id=tenant_id, trusted_key=trusted_key,
                 purchase_id=order.id, now=now)
    return envelope
