"""Fabrication site restrictions in addition to department permissions."""
from sqlalchemy import select

from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.models import FabricationSiteGrant, FabricationWorkOrder


def has_all_sites(user):
    grants = {permission.key for role in user.roles if role.tenant_id == user.tenant_id
              for permission in role.permissions}
    return user.is_superuser or "*" in grants or "fabrication:sites:all" in grants


def site_predicates(user, site_column):
    if has_all_sites(user):
        return ()
    return (site_column.in_(select(FabricationSiteGrant.site_code).where(
        FabricationSiteGrant.tenant_id == user.tenant_id,
        FabricationSiteGrant.user_id == user.id,
        FabricationSiteGrant.active.is_(True),
    )),)


def require_site(session, user, site_code):
    if has_all_sites(user):
        return
    grant = session.scalar(select(FabricationSiteGrant.id).where(
        FabricationSiteGrant.tenant_id == user.tenant_id,
        FabricationSiteGrant.user_id == user.id,
        FabricationSiteGrant.site_code == site_code,
        FabricationSiteGrant.active.is_(True),
    ))
    if grant is None:
        raise AccessDenied("No active grant for this fabrication site.")


def find_site_order(order_id, user, session):
    order = session.scalar(select(FabricationWorkOrder).where(
        FabricationWorkOrder.id == order_id,
        FabricationWorkOrder.tenant_id == user.tenant_id,
        *site_predicates(user, FabricationWorkOrder.site_code),
    ))
    if order is None:
        raise ResourceNotFound("Work order")
    return order


def require_all_sites(user):
    if not has_all_sites(user):
        raise AccessDenied("This tenant-wide operation requires all-site access.")
