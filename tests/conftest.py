"""Shared isolated department API fixture."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


@pytest.fixture
def department_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    headers = {}
    with factory.begin() as session:
        a = Tenant(name="A organization", slug="department-a")
        b = Tenant(name="B organization", slug="department-b")
        session.add_all([a, b])
        session.flush()
        keys = ("departments:D17:manage", "departments:D17:approve", "departments:D08:manage",
                "departments:D04:manage", "departments:D04:approve", "departments:D06:manage",
                "customers:manage", "departments:D02:manage", "attendance:assign", "attendance:submit",
                "departments:D17:read", "departments:D11:manage", "departments:D11:approve",
                "departments:D02:approve", "integrations:events:consume",
                "fabrication:sites:all", "fabrication:sites:manage",
                "departments:D02:read", "departments:D06:read", "departments:D11:read")
        workflow_departments = ("D02", "D03", "D08", "D15")
        workflow_manage = tuple(f"departments:{dept}:manage" for dept in workflow_departments)
        workflow_approve = tuple(f"departments:{dept}:approve" for dept in workflow_departments)
        keys = tuple(dict.fromkeys((*keys, *workflow_manage, *workflow_approve)))
        permissions = {key: Permission(key=key, description=key) for key in keys}
        session.add_all(permissions.values())
        session.flush()
        for name, tenant, grants in (
            ("workflow_author", a, (*workflow_manage, *workflow_approve)),
            ("workflow_reviewer", a, workflow_approve),
            ("foreign_workflow_reviewer", b, workflow_approve),
            ("submitter", a, (keys[0], keys[2])),
            ("approver", a, (keys[1],)),
            ("member", a, ()),
            ("other", b, keys[:7]),
            ("hr_admin", a, (keys[7], keys[8])),
            ("hr_reviewer", a, (keys[13],)),
            ("hr_correction", a, (keys[7], keys[13])),
            ("foreign_hr", b, (keys[7], keys[13])),
            ("site_supervisor", a, (keys[9],)),
            ("unassigned_supervisor", a, (keys[9],)),
            ("foreign_supervisor", b, (keys[9],)),
            ("manager", a, keys[:3]),
            ("site_admin", a, (keys[0], keys[15], keys[16])),
            ("restricted_site", a, (keys[0], keys[1], keys[5], keys[11], keys[12], keys[14])),
            ("no_site", a, (keys[0],)),
            ("fabrication_store", a, (keys[0], keys[5])),
            ("event_consumer", a, (keys[10], keys[14])),
            ("demo_reader", a, (keys[10], keys[17], keys[18], keys[19])),
            ("demo_consumer", a, (keys[10], keys[14], keys[17], keys[18], keys[19])),
            ("event_consumer_two", a, (keys[10], keys[14])),
            ("foreign_consumer", b, (keys[10], keys[14])),
            ("event_consumer_no_department", a, (keys[14],)),
            ("quality_inspector", a, (keys[10], keys[11], keys[12])),
            ("quality_reviewer", a, (keys[10], keys[12])),
            ("foreign_quality", b, (keys[10], keys[11], keys[12])),
            ("sales_manager", a, (keys[3], keys[4], keys[5], keys[6])),
            ("sales_approver", a, (keys[4],)),
        ):
            role = Role(tenant_id=tenant.id, name=name)
            role.permissions.extend(permissions[key] for key in grants)
            if name not in {"restricted_site", "no_site", "site_admin"} and any(
                key.startswith("departments:D17:") for key in grants
            ):
                role.permissions.append(permissions[keys[15]])
            user = User(tenant_id=tenant.id, email=f"{name}@example.com",
                        display_name=name, password_hash="fixture-not-used-for-login")
            user.roles.append(role)
            session.add_all([role, user])
            session.flush()
            headers[name] = {"Authorization": "Bearer " + create_access_token(
                user_id=user.id, tenant_id=tenant.id,
            )}
    try:
        with TestClient(app) as client:
            yield client, headers
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
