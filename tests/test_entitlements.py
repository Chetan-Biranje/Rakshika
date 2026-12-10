from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from universal_os.billing.entitlements import (
    BUSINESS, CORE, ENTERPRISE, PAID, PREMIUM, VerifiedGrant,
    effective_capabilities, require_public_capability,
)
from universal_os.core.errors import AccessDenied

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
GRANT = VerifiedGrant("tenant-a", "enterprise", "authorized_trial", NOW, NOW + timedelta(days=30))


@pytest.mark.parametrize("grant", [
    None,
    {"tenant_id": "tenant-a", "plan_id": "enterprise", "status": "active"},
    replace(GRANT, tenant_id="tenant-b"),
    replace(GRANT, plan_id="unknown"),
    replace(GRANT, kind="unverified_payment"),
    replace(GRANT, starts_at=NOW + timedelta(seconds=1)),
    replace(GRANT, expires_at=NOW),
    replace(GRANT, expires_at=NOW + timedelta(days=31)),
    replace(GRANT, starts_at=NOW.replace(tzinfo=None)),
])
def test_invalid_grants_fail_closed(grant):
    assert effective_capabilities("tenant-a", installed=PAID, grant=grant, now=NOW) == CORE


def test_plan_intersection_and_exact_expiry():
    premium = replace(GRANT, plan_id="premium")
    assert effective_capabilities("tenant-a", installed=PAID, grant=premium, now=NOW) == CORE | PREMIUM
    business = replace(GRANT, plan_id="business")
    assert effective_capabilities("tenant-a", installed=PAID, grant=business, now=NOW) == CORE | PREMIUM | BUSINESS
    assert effective_capabilities("tenant-a", installed=ENTERPRISE, grant=GRANT, now=NOW) == CORE | ENTERPRISE
    assert effective_capabilities("tenant-a", installed=(), grant=GRANT, now=NOW) == CORE
    assert effective_capabilities("tenant-a", installed=PAID, grant=GRANT, now=GRANT.expires_at) == CORE


def test_public_guard_denies_extensions_and_unknown_features():
    require_public_capability("tenant-a", "core.security")
    for capability in ("enterprise.identity_extensions", "unknown"):
        with pytest.raises(AccessDenied):
            require_public_capability("tenant-a", capability)
