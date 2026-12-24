"""Tenant administration APIs for organization profile, users, roles, permissions and audit logs."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.auth import hash_password
from universal_os.api.dependencies import (
    require_any_permission, require_permission, user_permissions,
)
from universal_os.core.audit import write_audit_event
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.db import get_session
from universal_os.identity_sessions import revoke_user_sessions
from universal_os.models import ApiKey, AuditEvent, Permission, Role, Tenant, TenantModule, User, utc_now

router = APIRouter(prefix="/admin", tags=["tenant administration"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TenantUpdate(StrictModel):
    name: str = Field(min_length=2, max_length=160)


class UserCreate(StrictModel):
    email: EmailStr
    display_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=1024)
    role_ids: list[str] = Field(default_factory=list, max_length=25)


class UserUpdate(StrictModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    is_active: bool | None = Field(default=None, strict=True)
    role_ids: list[str] | None = Field(default=None, max_length=25)


class RoleCreate(StrictModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=240)
    permission_keys: list[str] = Field(default_factory=list, max_length=100)


class RoleUpdate(StrictModel):
    description: str | None = Field(default=None, max_length=240)
    permission_keys: list[str] | None = Field(default=None, max_length=100)


def _user_payload(item: User) -> dict:
    return {
        "id": item.id,
        "email": item.email,
        "display_name": item.display_name,
        "is_active": item.is_active,
        "roles": sorted(role.name for role in item.roles if role.tenant_id == item.tenant_id),
        "role_ids": sorted(role.id for role in item.roles if role.tenant_id == item.tenant_id),
        "created_at": item.created_at.isoformat(),
    }


def _role_payload(item: Role) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "permissions": sorted(perm.key for perm in item.permissions),
    }


def _load_tenant_roles(session: Session, tenant_id: str, role_ids: list[str]) -> list[Role]:
    unique_ids = list(dict.fromkeys(role_ids))
    if not unique_ids:
        return []
    roles = list(
        session.scalars(
            select(Role).where(Role.tenant_id == tenant_id, Role.id.in_(unique_ids))
        ).all()
    )
    if len(roles) != len(unique_ids):
        raise HTTPException(status_code=422, detail="One or more roles do not belong to this organization.")
    return roles


def _guard_privilege_escalation(caller: User, roles: list[Role]) -> None:
    caller_perms = user_permissions(caller)
    if caller.is_superuser or "*" in caller_perms:
        return
    requested_keys = {perm.key for role in roles for perm in role.permissions}
    if "*" in requested_keys or not requested_keys <= caller_perms:
        raise AccessDenied("Cannot grant roles containing permissions outside your own access.")


def _resolve_permissions(session: Session, caller: User, keys: list[str]) -> list[Permission]:
    unique_keys = sorted({key.strip() for key in keys if key.strip()})
    if not unique_keys:
        return []
    caller_perms = user_permissions(caller)
    if not caller.is_superuser and "*" not in caller_perms:
        if "*" in unique_keys or not set(unique_keys) <= caller_perms:
            raise AccessDenied("Cannot assign permissions you do not hold.")
    existing = {
        perm.key: perm
        for perm in session.scalars(select(Permission).where(Permission.key.in_(unique_keys))).all()
    }
    for key in unique_keys:
        if key not in existing:
            if len(key) > 120 or " " in key:
                raise HTTPException(status_code=422, detail=f"Invalid permission key: {key}")
            perm = Permission(id=str(uuid4()), key=key, description=key)
            session.add(perm)
            existing[key] = perm
    session.flush()
    return [existing[key] for key in unique_keys]


@router.get("/tenant")
def get_tenant_summary(
    user: User = Depends(require_any_permission("tenants:read", "tenants:manage", "users:read", "users:manage")),
    session: Session = Depends(get_session),
) -> dict:
    tenant = session.get(Tenant, user.tenant_id)
    if tenant is None:
        raise ResourceNotFound("Tenant")
    user_count = int(
        session.scalar(select(func.count()).select_from(User).where(User.tenant_id == user.tenant_id)) or 0
    )
    active_users = int(
        session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.tenant_id == user.tenant_id, User.is_active.is_(True))
        )
        or 0
    )
    role_count = int(
        session.scalar(select(func.count()).select_from(Role).where(Role.tenant_id == user.tenant_id)) or 0
    )
    enabled_modules = int(
        session.scalar(
            select(func.count())
            .select_from(TenantModule)
            .where(TenantModule.tenant_id == user.tenant_id, TenantModule.enabled.is_(True))
        )
        or 0
    )
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "is_active": tenant.is_active,
        "created_at": tenant.created_at.isoformat(),
        "counts": {
            "users": user_count,
            "active_users": active_users,
            "roles": role_count,
            "enabled_modules": enabled_modules,
        },
    }


@router.patch("/tenant")
def update_tenant(
    payload: TenantUpdate,
    user: User = Depends(require_permission("tenants:manage")),
    session: Session = Depends(get_session),
) -> dict:
    tenant = session.get(Tenant, user.tenant_id)
    if tenant is None:
        raise ResourceNotFound("Tenant")
    tenant.name = payload.name.strip()
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="admin.tenant.update",
        resource_type="tenant",
        resource_id=tenant.id,
        metadata={"name": tenant.name},
    )
    session.commit()
    return {"id": tenant.id, "name": tenant.name, "slug": tenant.slug, "is_active": tenant.is_active}


@router.get("/users")
def list_users(
    q: str | None = Query(default=None, max_length=120),
    is_active: bool | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_any_permission("users:read", "users:manage")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(User).where(User.tenant_id == user.tenant_id)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.email.ilike(pattern), User.display_name.ilike(pattern)))
    rows = session.scalars(
        query.order_by(User.created_at.desc(), User.id).offset(offset).limit(limit + 1)
    ).all()
    items = [_user_payload(item) for item in rows[:limit]]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    user: User = Depends(require_permission("users:manage")),
    session: Session = Depends(get_session),
) -> dict:
    roles = _load_tenant_roles(session, user.tenant_id, payload.role_ids)
    _guard_privilege_escalation(user, roles)
    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    created = User(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        email=str(payload.email).strip().lower(),
        password_hash=password_hash,
        display_name=payload.display_name.strip(),
    )
    created.roles.extend(roles)
    session.add(created)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="admin.user.create",
        resource_type="user",
        resource_id=created.id,
        metadata={"role_ids": [role.id for role in roles]},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="A user with this email already exists in the organization.") from exc
    session.refresh(created)
    return _user_payload(created)


@router.patch("/users/{target_user_id}")
def update_user(
    target_user_id: str,
    payload: UserUpdate,
    user: User = Depends(require_permission("users:manage")),
    session: Session = Depends(get_session),
) -> dict:
    target = session.scalar(
        select(User).where(User.id == target_user_id, User.tenant_id == user.tenant_id)
    )
    if target is None:
        raise ResourceNotFound("User")
    if payload.is_active is False and target.id == user.id:
        raise AccessDenied("Administrators cannot deactivate their own account.")
    if payload.display_name is not None:
        target.display_name = payload.display_name.strip()
    if payload.is_active is not None:
        target.is_active = payload.is_active
    revoked_sessions = 0
    revoked_api_keys = 0
    if payload.is_active is False:
        revoked_sessions = revoke_user_sessions(session, target.id, user.tenant_id)
        revoked_keys = session.execute(
            update(ApiKey)
            .where(
                ApiKey.user_id == target.id,
                ApiKey.tenant_id == user.tenant_id,
                ApiKey.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now())
        )
        revoked_api_keys = int(revoked_keys.rowcount or 0)
    if payload.role_ids is not None:
        roles = _load_tenant_roles(session, user.tenant_id, payload.role_ids)
        _guard_privilege_escalation(user, roles)
        target.roles = roles
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="admin.user.update",
        resource_type="user",
        resource_id=target.id,
        metadata={
            "is_active": target.is_active,
            "revoked_sessions": revoked_sessions,
            "revoked_api_keys": revoked_api_keys,
        },
    )
    session.commit()
    session.refresh(target)
    return _user_payload(target)


@router.get("/roles")
def list_roles(
    user: User = Depends(require_any_permission("roles:read", "roles:manage")),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(
        select(Role).where(Role.tenant_id == user.tenant_id).order_by(Role.name)
    ).all()
    items = [_role_payload(item) for item in rows]
    return {"items": items, "count": len(items)}


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    user: User = Depends(require_permission("roles:manage")),
    session: Session = Depends(get_session),
) -> dict:
    permissions = _resolve_permissions(session, user, payload.permission_keys)
    role = Role(
        id=str(uuid4()),
        tenant_id=user.tenant_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    role.permissions.extend(permissions)
    session.add(role)
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="admin.role.create",
        resource_type="role",
        resource_id=role.id,
        metadata={"permissions": [perm.key for perm in permissions]},
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Role name already exists in this organization.") from exc
    session.refresh(role)
    return _role_payload(role)


@router.patch("/roles/{role_id}")
def update_role(
    role_id: str,
    payload: RoleUpdate,
    user: User = Depends(require_permission("roles:manage")),
    session: Session = Depends(get_session),
) -> dict:
    role = session.scalar(
        select(Role).where(Role.id == role_id, Role.tenant_id == user.tenant_id)
    )
    if role is None:
        raise ResourceNotFound("Role")
    _guard_privilege_escalation(user, [role])
    if payload.description is not None:
        role.description = payload.description.strip()
    if payload.permission_keys is not None:
        permissions = _resolve_permissions(session, user, payload.permission_keys)
        role.permissions = permissions
    write_audit_event(
        session,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="admin.role.update",
        resource_type="role",
        resource_id=role.id,
        metadata={"permissions": [perm.key for perm in role.permissions]},
    )
    session.commit()
    session.refresh(role)
    return _role_payload(role)


@router.get("/permissions")
def list_permissions(
    user: User = Depends(require_any_permission("roles:read", "roles:manage")),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.scalars(select(Permission).order_by(Permission.key)).all()
    items = [{"id": item.id, "key": item.key, "description": item.description} for item in rows]
    return {"items": items, "count": len(items)}


@router.get("/audit-events")
def list_audit_events(
    action: str | None = Query(default=None, max_length=120),
    resource_type: str | None = Query(default=None, max_length=80),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    user: User = Depends(require_permission("audit:read")),
    session: Session = Depends(get_session),
) -> dict:
    query = select(AuditEvent).where(AuditEvent.tenant_id == user.tenant_id)
    if action and action.strip():
        query = query.where(AuditEvent.action == action.strip())
    if resource_type and resource_type.strip():
        query = query.where(AuditEvent.resource_type == resource_type.strip())
    rows = session.scalars(
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id)
        .offset(offset)
        .limit(limit + 1)
    ).all()
    items = [
        {
            "id": item.id,
            "actor_user_id": item.actor_user_id,
            "action": item.action,
            "resource_type": item.resource_type,
            "resource_id": item.resource_id,
            "metadata": item.metadata_json,
            "created_at": item.created_at.isoformat(),
        }
        for item in rows[:limit]
    ]
    return {
        "items": items,
        "count": len(items),
        "next_offset": offset + limit if len(rows) > limit else None,
    }
