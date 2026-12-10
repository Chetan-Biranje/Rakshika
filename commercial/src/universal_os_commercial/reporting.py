"""Internal tenant-scoped administrative reporting without license payloads."""
from sqlalchemy import and_, case, func, select

from universal_os.billing.plans import PLANS

from universal_os_commercial.activation import Activation, Purchase, Settlement, current_epoch, require_text


def license_summary(session, tenant_id, *, now=None):
    """Only for an independently authenticated and authorized admin service.

    No role enforcement is performed here; do not expose directly as an API.
    One SQL statement derives counts from the authority at its query snapshot.
    """
    require_text(tenant_id, 80)
    epoch = current_epoch(now)
    a, p, s = Activation, Purchase, Settlement
    paid = and_(a.kind == "verified_payment", p.tenant_id == a.tenant_id,
                p.plan_id == a.plan_id, p.starts_at == a.starts_at,
                p.ends_at == a.ends_at, s.state == "settled")
    valid_trial = and_(a.kind == "authorized_trial", a.trial_tenant == a.tenant_id)
    status = case(
        (a.state == "revoked", "revoked"),
        (and_(a.kind == "verified_payment", s.state == "revoked"), "revoked"),
        (a.ends_at <= epoch, "expired"),
        (a.starts_at > epoch, "future"),
        (paid, "active_paid"),
        (valid_trial, "active_trial"),
        else_="unverified",
    )
    rows = session.execute(
        select(status.label("status"), func.count())
        .select_from(a).outerjoin(p, p.id == a.purchase_id)
        .outerjoin(s, s.purchase_id == p.id)
        .where(a.tenant_id == tenant_id).group_by(status)
    ).all()
    counts = dict.fromkeys(("active_paid", "active_trial", "expired", "revoked", "future", "unverified"), 0)
    counts.update({key: int(value) for key, value in rows})
    return {"as_of_epoch": epoch, "counts": counts}


def renewal_forecast(session, tenant_id, *, now=None):
    """Current settled active paid licenses expiring within the next 30 days."""
    require_text(tenant_id, 80)
    epoch = current_epoch(now)
    a, p, s = Activation, Purchase, Settlement
    rows = session.execute(
        select(a.plan_id, func.count()).select_from(a)
        .join(p, p.id == a.purchase_id).join(s, s.purchase_id == p.id)
        .where(a.tenant_id == tenant_id, a.kind == "verified_payment", a.state == "active",
               a.starts_at <= epoch, a.ends_at > epoch, a.ends_at <= epoch + 30 * 86400,
               p.tenant_id == a.tenant_id, p.plan_id == a.plan_id,
               p.starts_at == a.starts_at, p.ends_at == a.ends_at, s.state == "settled")
        .group_by(a.plan_id)
    ).all()
    counts = dict.fromkeys(("premium", "business", "enterprise"), 0)
    counts.update({plan: int(count) for plan, count in rows if plan in counts})
    return {"as_of_epoch": epoch, "horizon_days": 30, "by_plan": counts,
            "expiring_count": sum(counts.values()),
            "catalogue_total_minor": sum(PLANS[plan].price_inr * 100 * count for plan, count in counts.items()),
            "currency": "INR", "indicative_only": True}
