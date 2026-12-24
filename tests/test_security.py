import pytest

from universal_os.core.errors import AccessDenied, TenantContextMissing
from universal_os.core.security import build_principal, require_permission, require_tenant_scope


def test_permission_granted():
    principal = build_principal("user-1", "tenant-1", ["products:read"])
    assert require_permission(principal, "products:read") is principal


def test_permission_denied_by_default():
    principal = build_principal("user-1", "tenant-1", [])
    with pytest.raises(AccessDenied):
        require_permission(principal, "products:delete")


def test_cross_tenant_access_is_denied():
    principal = build_principal("user-1", "tenant-1", ["records:read"])
    with pytest.raises(AccessDenied):
        require_tenant_scope(principal, "tenant-2")


def test_missing_tenant_context_is_rejected():
    with pytest.raises(TenantContextMissing):
        require_tenant_scope(None, "tenant-1")


def test_principal_requires_identity_and_tenant():
    with pytest.raises(ValueError):
        build_principal("", "tenant-1", [])
