"""Deny-by-default permission and tenant-scope policy."""

from collections.abc import Iterable
from dataclasses import dataclass

from universal_os.core.errors import AccessDenied, TenantContextMissing


@dataclass(frozen=True, slots=True)
class Principal:
    subject_id: str
    tenant_id: str
    permissions: frozenset[str]
    roles: frozenset[str] = frozenset()


def require_permission(principal: Principal | None, permission: str) -> Principal:
    if principal is None or permission not in principal.permissions:
        raise AccessDenied()
    return principal


def require_tenant_scope(principal: Principal | None, resource_tenant_id: str) -> Principal:
    if principal is None or not principal.tenant_id:
        raise TenantContextMissing()
    if principal.tenant_id != resource_tenant_id:
        raise AccessDenied("The resource is outside the active tenant scope.")
    return principal


def build_principal(
    subject_id: str,
    tenant_id: str,
    permissions: Iterable[str],
    roles: Iterable[str] = (),
) -> Principal:
    if not subject_id.strip() or not tenant_id.strip():
        raise ValueError("subject_id and tenant_id are required")
    return Principal(
        subject_id=subject_id,
        tenant_id=tenant_id,
        permissions=frozenset(permissions),
        roles=frozenset(roles),
    )
