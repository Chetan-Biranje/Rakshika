"""Shared capability policy; this public build has no commercial implementation.

Capabilities describe a proposed product boundary, not purchased services.
The commercial distribution must supply separately verified authorization and
implementations. The public build must never treat a subscription row as one.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from universal_os.billing.plans import PLANS
from universal_os.core.errors import AccessDenied

CORE = frozenset({
    "core.workspace", "core.fabrication", "core.attendance", "core.inventory",
    "core.security", "core.backup", "core.export",
})
PREMIUM = frozenset({"premium.workspace_extensions", "premium.managed_integrations"})
BUSINESS = frozenset({"business.advanced_automation", "business.reporting_extensions"})
ENTERPRISE = frozenset({"enterprise.identity_extensions", "enterprise.governance_extensions"})
PLAN_CAPABILITIES = {
    "open_source": CORE,
    "premium": CORE | PREMIUM,
    "business": CORE | PREMIUM | BUSINESS,
    "enterprise": CORE | PREMIUM | BUSINESS | ENTERPRISE,
}
PAID = PLAN_CAPABILITIES["enterprise"] - CORE


@dataclass(frozen=True, slots=True)
class VerifiedGrant:
    """Internal adapter output, never deserialize from a client request.

    The adapter must verify signed authorization, tenant binding, expiry,
    payment/trial provenance and revocation before constructing this value.
    No such adapter is included or registered in this public build.
    """
    tenant_id: str
    plan_id: str
    kind: str
    starts_at: datetime
    expires_at: datetime


def valid_grant(grant, tenant_id, now):
    if not isinstance(grant, VerifiedGrant) or not tenant_id or grant.tenant_id != tenant_id:
        return False
    if grant.plan_id not in PLAN_CAPABILITIES or grant.plan_id == "open_source":
        return False
    if grant.kind not in {"verified_payment", "authorized_trial"}:
        return False
    times = (now, grant.starts_at, grant.expires_at)
    if not all(isinstance(t, datetime) and t.utcoffset() is not None for t in times):
        return False
    if not grant.starts_at <= now < grant.expires_at:
        return False
    if grant.kind == "authorized_trial" and grant.expires_at - grant.starts_at > timedelta(days=30):
        return False
    return True


def effective_capabilities(tenant_id, *, installed=(), grant=None, now=None):
    """Intersect proposed plan, installed capabilities and verified authorization."""
    now = datetime.now(timezone.utc) if now is None else now
    if not valid_grant(grant, tenant_id, now):
        return CORE
    return CORE | (frozenset(installed) & PAID & PLAN_CAPABILITIES[grant.plan_id])


def public_entitlements(tenant_id):
    # Deliberately no config switch, grant loader or payment adapter in public.
    available = effective_capabilities(tenant_id)
    return {
        "edition": "community_development",
        "effective_capabilities": sorted(available),
        "commercial_available": False,
        "commercial_activation_verified": False,
        "proposed_plan_matrix": [
            {"plan_id": plan_id, "price_inr": PLANS[plan_id].price_inr,
             "capabilities": sorted(features)}
            for plan_id, features in PLAN_CAPABILITIES.items()
        ],
        "matrix_status": "proposed",
        "production_ready": False,
    }


def require_public_capability(tenant_id, capability):
    """Defense in depth for extension entry points, not a replacement for RBAC."""
    if capability not in effective_capabilities(tenant_id):
        raise AccessDenied("Capability is unavailable in this distribution.")
