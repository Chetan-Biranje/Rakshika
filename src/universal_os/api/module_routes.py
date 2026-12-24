"""Workspace catalog and tenant-scoped module entitlements."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from universal_os.api.dependencies import get_current_user, require_permission
from universal_os.catalog.departments import department_directory
from universal_os.catalog.department_work import WORK_KINDS, department_access
from universal_os.catalog.modules import ModuleStatus, module_registry
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import ResourceNotFound
from universal_os.core.site_scope import has_all_sites
from universal_os.db import get_session
from universal_os.models import TenantModule, User

router = APIRouter(tags=["workspace modules"])


class ModuleEntitlementUpdate(BaseModel):
    enabled: bool
    configuration: dict[str, Any] = Field(default_factory=dict)


def _entitlement_payload(entitlement: TenantModule) -> dict:
    return {
        "module_id": entitlement.module_id,
        "enabled": entitlement.enabled,
        "configuration": entitlement.configuration,
        "created_at": entitlement.created_at.isoformat(),
        "updated_at": entitlement.updated_at.isoformat(),
    }


@router.get("/modules")
def list_modules(category: str | None = Query(default=None, min_length=1)) -> dict:
    modules = module_registry.list(category=category)
    return {"items": [module_registry.serialize(item) for item in modules], "count": len(modules)}


@router.get("/tenants/me/modules")
def list_tenant_modules(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(TenantModule).where(TenantModule.tenant_id == user.tenant_id)
    ).all()
    entitlements = {row.module_id: row for row in rows}
    items = []
    for module in module_registry.list():
        payload = module_registry.serialize(module)
        entitlement = entitlements.get(module.module_id)
        payload["enabled"] = bool(entitlement and entitlement.enabled)
        payload["configuration"] = entitlement.configuration if entitlement else {}
        items.append(payload)
    return {"items": items, "count": len(items)}


@router.put("/tenants/me/modules/{module_id}")
def set_tenant_module(
    module_id: str,
    payload: ModuleEntitlementUpdate,
    user: User = Depends(require_permission("modules:manage")),
    session: Session = Depends(get_session),
) -> dict:
    try:
        module = module_registry.get(module_id)
    except ResourceNotFound as exc:
        raise HTTPException(status_code=404, detail={"code": exc.code, "message": exc.message}) from exc

    if payload.enabled and module.status != ModuleStatus.AVAILABLE:
        raise HTTPException(
            status_code=409,
            detail={"code": "MODULE_NOT_AVAILABLE", "message": "This workspace module is not available yet."},
        )

    entitlement = session.scalar(
        select(TenantModule).where(
            TenantModule.tenant_id == user.tenant_id,
            TenantModule.module_id == module_id,
        )
    )
    if entitlement is None:
        entitlement = TenantModule(
            tenant_id=user.tenant_id,
            module_id=module_id,
            enabled=payload.enabled,
            configuration=payload.configuration,
        )
        session.add(entitlement)
    else:
        entitlement.enabled = payload.enabled
        entitlement.configuration = payload.configuration
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="tenant.module.update",
        resource_type="tenant_module",
        resource_id=module_id,
        metadata={"enabled": payload.enabled},
    )
    session.commit()
    session.refresh(entitlement)
    return _entitlement_payload(entitlement)


@router.get("/tenants/me/launcher")
def tenant_launcher(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Return enabled, available workspaces without exposing tenant configuration."""
    enabled_ids = _enabled_module_ids(user, session)
    items = [
        module_registry.serialize(module)
        for module in module_registry.list()
        if module.module_id in enabled_ids and module.status == ModuleStatus.AVAILABLE
    ]
    return {"items": items, "count": len(items)}


def _enabled_module_ids(user: User, session: Session) -> set[str]:
    return set(session.scalars(
        select(TenantModule.module_id).where(
            TenantModule.tenant_id == user.tenant_id,
            TenantModule.enabled.is_(True),
        )
    ).all())


@router.get("/tenants/me/departments")
def list_departments(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Return the department directory with this tenant's shared workspace state."""
    items = department_directory(_enabled_module_ids(user, session))
    for item in items:
        department_id = item["department_id"]
        access = department_access(user, department_id)
        item["work_queue_access"] = access
        if department_id == "D17":
            item["fabrication_site_limited"] = not has_all_sites(user)
        item["work_queue_kinds"] = (
            list(WORK_KINDS[department_id])
            if access["read"] and not item.get("fabrication_site_limited")
            else []
        )
    return {"items": items, "count": len(items)}
