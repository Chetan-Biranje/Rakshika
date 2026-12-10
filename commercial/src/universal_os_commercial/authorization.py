"""Private capability checks composed with the existing permission policy."""
from universal_os.billing.entitlements import PAID, effective_capabilities
from universal_os.core.errors import AccessDenied

from universal_os_commercial.licenses import LicenseDenied, verify_license


def require_commercial_capability(
    user, capability, *, permission, installed, envelope, trusted_key, activation_check,
):
    """Use only server-owned manifest, key, activation adapter and required permission."""
    grants = {
        item.key for role in user.roles if role.tenant_id == user.tenant_id
        for item in role.permissions
    }
    if (not user.is_active or not user.tenant.is_active
            or user.tenant.id != user.tenant_id
            or not (user.is_superuser or "*" in grants or permission in grants)):
        raise AccessDenied()
    if capability not in PAID or capability not in installed:
        raise AccessDenied("Commercial capability unavailable.")
    try:
        grant = verify_license(envelope, trusted_key=trusted_key,
                               tenant_id=user.tenant_id, activation_check=activation_check)
    except LicenseDenied:
        raise AccessDenied("Commercial authorization unavailable.") from None
    if capability not in effective_capabilities(user.tenant_id, installed=installed, grant=grant):
        raise AccessDenied("Commercial authorization unavailable.")
