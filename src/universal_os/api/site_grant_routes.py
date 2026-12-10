"""Site grants are administrative and never confer department permissions."""
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Input
from universal_os.api.dependencies import require_permission
from universal_os.api.department_routes import record_audit, require_department
from universal_os.core.errors import AccessDenied, ResourceNotFound
from universal_os.core.site_scope import require_all_sites
from universal_os.db import get_session
from universal_os.models import FabricationSiteGrant, User

router = APIRouter(prefix="/fabrication/site-grants", tags=["fabrication site access"])
administrator = require_permission("fabrication:sites:manage")


class GrantCreate(Input):
    user_id: str = Field(min_length=1, max_length=36)
    site_code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,63}$")


class GrantStatus(Input):
    active: bool = Field(strict=True)


def authorize(user):
    require_department(user, "D17", "manage")
    require_all_sites(user)


def grant_payload(row):
    return {"id": row.id, "user_id": row.user_id,
            "site_code": row.site_code, "active": row.active}


@router.get("")
def list_grants(limit: int = Query(50, ge=1, le=100),
                offset: int = Query(0, ge=0, le=10000),
                user: User = Depends(administrator), session: Session = Depends(get_session)):
    authorize(user)
    rows = session.scalars(select(FabricationSiteGrant).where(
        FabricationSiteGrant.tenant_id == user.tenant_id,
    ).order_by(FabricationSiteGrant.id).offset(offset).limit(limit + 1)).all()
    return {"items": [grant_payload(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


@router.post("", status_code=201)
def create_grant(body: GrantCreate, user: User = Depends(administrator),
                 session: Session = Depends(get_session)):
    authorize(user)
    if body.user_id == user.id:
        raise AccessDenied("Administrators cannot grant sites to themselves.")
    target = session.scalar(select(User).where(
        User.tenant_id == user.tenant_id, User.id == body.user_id,
        User.is_active.is_(True),
    ))
    if target is None:
        raise ResourceNotFound("User")
    row = FabricationSiteGrant(id=str(uuid4()), tenant_id=user.tenant_id,
                               **body.model_dump())
    session.add(row)
    record_audit(session, user, "fabrication.site.grant", row.__tablename__, row.id, {})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Site grant already exists or conflicts.") from exc
    session.refresh(row)
    return grant_payload(row)


@router.patch("/{grant_id}")
def change_grant(grant_id: str, body: GrantStatus, user: User = Depends(administrator),
                 session: Session = Depends(get_session)):
    authorize(user)
    row = session.scalar(select(FabricationSiteGrant).where(
        FabricationSiteGrant.id == grant_id, FabricationSiteGrant.tenant_id == user.tenant_id,
    ).with_for_update())
    if row is None:
        raise ResourceNotFound("Site grant")
    if row.user_id == user.id:
        raise AccessDenied("Administrators cannot modify their own site grants.")
    row.active = body.active
    record_audit(session, user, "fabrication.site.grant.change", row.__tablename__, row.id,
                 {"active": body.active})
    session.commit()
    session.refresh(row)
    return grant_payload(row)
