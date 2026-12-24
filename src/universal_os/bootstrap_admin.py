"""Bootstrap the first tenant administrator after applying migrations."""
import os
import re
import sys
from sqlalchemy import select
from universal_os.auth import hash_password
from universal_os.db import get_session_factory
from universal_os.models import Permission, Role, Tenant, User

def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Required environment variable is missing: {name}")
    return value

def main() -> int:
    tenant_name = required("BOOTSTRAP_TENANT_NAME")
    tenant_slug = required("BOOTSTRAP_TENANT_SLUG").lower()
    admin_email = required("BOOTSTRAP_ADMIN_EMAIL").lower()
    admin_password = required("BOOTSTRAP_ADMIN_PASSWORD")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,78}[a-z0-9]", tenant_slug):
        raise SystemExit("Tenant slug must be 3-80 lowercase letters, numbers or hyphens.")
    if "@" not in admin_email:
        raise SystemExit("BOOTSTRAP_ADMIN_EMAIL must be a valid email address.")
    password_hash = hash_password(admin_password)
    factory = get_session_factory()
    with factory.begin() as session:
        if session.scalar(select(Tenant).where(Tenant.slug == tenant_slug)):
            raise SystemExit("Tenant slug already exists; bootstrap refused.")
        tenant = Tenant(name=tenant_name, slug=tenant_slug)
        session.add(tenant)
        session.flush()
        role = Role(tenant_id=tenant.id, name="Tenant Administrator")
        session.add(role)
        session.flush()
        permission = session.scalar(select(Permission).where(Permission.key == "*"))
        if permission is None:
            permission = Permission(
                key="*",
                description="Tenant administrator wildcard permission, scoped through tenant roles.",
            )
            session.add(permission)
            session.flush()
        role.permissions.append(permission)
        user = User(
            tenant_id=tenant.id,
            email=admin_email,
            password_hash=password_hash,
            display_name=admin_email.split("@", 1)[0],
            is_superuser=False,
        )
        user.roles.append(role)
        session.add(user)
    print(f"Created tenant '{tenant_slug}' and administrator '{admin_email}'.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
