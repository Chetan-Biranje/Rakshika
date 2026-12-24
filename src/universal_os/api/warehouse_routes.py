"""Warehouse location register and SKU storage placement metadata."""
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from universal_os.api.business_routes import Code, Input, Name, change_record, create_record, find_record, list_records, payload
from universal_os.api.dependencies import get_current_user
from universal_os.api.department_routes import record_audit, require_department
from universal_os.core.errors import ResourceNotFound
from universal_os.core.warehouse_stock import allocated_floor, allocated_quantity, claim_stock_version, reserved_floor, reserved_quantity
from universal_os.db import get_session
from universal_os.models import InventoryIdentifier, InventoryItem, InventoryPlacement, User, WarehouseBalance, WarehouseLocation, WarehouseMovement

router = APIRouter(prefix="/warehouse", tags=["warehouse foundation"])
LOCATION = ("code", "name", "active")
PLACEMENT = ("inventory_id", "location_id", "version")


class LocationCreate(Input):
    code: Code
    name: Name


class PlacementCreate(Input):
    inventory_id: str = Field(min_length=1, max_length=36)
    location_id: str = Field(min_length=1, max_length=36)


class PlacementChange(Input):
    location_id: str = Field(min_length=1, max_length=36)
    expected_version: int = Field(strict=True, ge=1, le=2147483646)


def active_location(location_id, user, session):
    location = find_record(WarehouseLocation, location_id, user, session)
    if not location.active:
        raise HTTPException(409, detail="Warehouse location is inactive.")
    return location


@router.get("/locations")
def locations(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
              user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(WarehouseLocation, LOCATION, "D06", user, session, limit, offset)


@router.post("/locations", status_code=201)
def create_location(body: LocationCreate, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    return create_record(WarehouseLocation, LOCATION, "D06", user, session, body.model_dump())


@router.get("/placements")
def placements(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
               user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(InventoryPlacement, PLACEMENT, "D06", user, session, limit, offset)


@router.post("/placements", status_code=201)
def create_placement(body: PlacementCreate, user: User = Depends(get_current_user),
                     session: Session = Depends(get_session)):
    require_department(user, "D06", "manage")
    find_record(InventoryItem, body.inventory_id, user, session)
    active_location(body.location_id, user, session)
    return create_record(InventoryPlacement, PLACEMENT, "D06", user, session, body.model_dump())


@router.patch("/placements/{record_id}")
def relocate_label(record_id: str, body: PlacementChange, user: User = Depends(get_current_user),
                   session: Session = Depends(get_session)):
    require_department(user, "D06", "manage")
    item = find_record(InventoryPlacement, record_id, user, session)
    active_location(body.location_id, user, session)
    return change_record(InventoryPlacement, item, user, session, PLACEMENT,
                         [InventoryPlacement.version == body.expected_version],
                         {"location_id": body.location_id, "version": body.expected_version + 1},
                         {"from_location": item.location_id, "to_location": body.location_id})


class MovementCreate(Input):
    reference: Code
    inventory_id: str = Field(min_length=1, max_length=36)
    source_location_id: str | None = Field(default=None, min_length=1, max_length=36)
    destination_location_id: str | None = Field(default=None, min_length=1, max_length=36)
    quantity: int = Field(strict=True, ge=1, le=1000000000)
    expected_stock_version: int = Field(strict=True, ge=1, le=2147483646)

    @model_validator(mode="after")
    def distinct_locations(self):
        if self.source_location_id == self.destination_location_id:
            raise ValueError("Choose different source and destination locations.")
        return self


MOVEMENT = ("reference", "inventory_id", "source_location_id", "destination_location_id",
            "quantity", "stock_version")


def balance_payload(row):
    return {"id": row.id, "inventory_id": row.inventory_id,
            "location_id": row.location_id, "quantity": row.quantity}


def location_balance(session, user, inventory_id, location_id):
    return session.scalar(select(WarehouseBalance).where(
        WarehouseBalance.tenant_id == user.tenant_id,
        WarehouseBalance.inventory_id == inventory_id,
        WarehouseBalance.location_id == location_id,
    ))


@router.get("/balances")
def list_balances(inventory_id: str | None = None,
                  limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D06", "read")
    query = select(WarehouseBalance).where(WarehouseBalance.tenant_id == user.tenant_id)
    if inventory_id is not None:
        query = query.where(WarehouseBalance.inventory_id == inventory_id)
    rows = session.scalars(query.order_by(WarehouseBalance.id).offset(offset).limit(limit + 1)).all()
    return {"items": [balance_payload(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/reconciliation/{inventory_id}")
def reconcile_stock(inventory_id: str, user: User = Depends(get_current_user),
                    session: Session = Depends(get_session)):
    require_department(user, "D06", "read")
    row = session.execute(select(
        InventoryItem.id, InventoryItem.quantity, InventoryItem.version,
        allocated_floor().label("allocated"), reserved_floor().label("reserved"),
    ).where(InventoryItem.tenant_id == user.tenant_id, InventoryItem.id == inventory_id)).one_or_none()
    if row is None:
        raise ResourceNotFound("Inventory")
    allocated = int(row.allocated)
    reserved = int(row.reserved)
    return {"inventory_id": row.id, "total_quantity": row.quantity,
            "allocated_quantity": allocated, "unallocated_quantity": row.quantity - allocated,
            "reserved_quantity": reserved, "available_quantity": row.quantity - allocated - reserved,
            "stock_version": row.version, "consistent": allocated + reserved <= row.quantity}


@router.get("/movements")
def list_movements(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                   user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(WarehouseMovement, MOVEMENT, "D06", user, session, limit, offset)


@router.post("/movements", status_code=201)
def move_stock(body: MovementCreate, user: User = Depends(get_current_user),
               session: Session = Depends(get_session)):
    require_department(user, "D06", "manage")
    item = find_record(InventoryItem, body.inventory_id, user, session)
    for location_id in (body.source_location_id, body.destination_location_id):
        if location_id is not None:
            active_location(location_id, user, session)
    if not claim_stock_version(session, user.tenant_id, item.id, body.expected_stock_version):
        session.rollback()
        raise HTTPException(409, detail="Stock changed; reload before moving.")
    session.refresh(item)
    allocated = allocated_quantity(session, user.tenant_id, item.id)
    reserved = reserved_quantity(session, user.tenant_id, item.id)
    if allocated + reserved > item.quantity:
        session.rollback()
        raise HTTPException(409, detail="Existing allocation inconsistency requires review.")
    if body.source_location_id is None:
        available = item.quantity - allocated - reserved
        source = None
    else:
        source = location_balance(session, user, item.id, body.source_location_id)
        available = source.quantity if source else 0
    if body.quantity > available:
        session.rollback()
        raise HTTPException(409, detail="Insufficient source stock.")
    if source is not None:
        source.quantity -= body.quantity
    if body.destination_location_id is not None:
        destination = location_balance(session, user, item.id, body.destination_location_id)
        if destination is None:
            destination = WarehouseBalance(id=str(uuid4()), tenant_id=user.tenant_id,
                                           inventory_id=item.id, location_id=body.destination_location_id,
                                           quantity=0)
            session.add(destination)
        destination.quantity += body.quantity
    movement = WarehouseMovement(id=str(uuid4()), tenant_id=user.tenant_id, created_by=user.id,
                                 stock_version=item.version,
                                 **body.model_dump(exclude={"expected_stock_version"}))
    session.add(movement)
    record_audit(session, user, "warehouse.move", "warehouse_movements", movement.id,
                 {"inventory_id": item.id, "quantity": body.quantity})
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(409, detail="Movement conflicts with existing data or reference.") from exc
    session.refresh(movement)
    return payload(movement, MOVEMENT)


class IdentifierCreate(Input):
    inventory_id: str = Field(min_length=1, max_length=36)
    kind: Literal["barcode", "qr"]
    value: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


IDENTIFIER = ("inventory_id", "kind", "value")


@router.get("/identifiers")
def identifiers(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    return list_records(InventoryIdentifier, IDENTIFIER, "D06", user, session, limit, offset)


@router.post("/identifiers", status_code=201)
def register_identifier(body: IdentifierCreate, user: User = Depends(get_current_user),
                        session: Session = Depends(get_session)):
    require_department(user, "D06", "manage")
    find_record(InventoryItem, body.inventory_id, user, session)
    return create_record(InventoryIdentifier, IDENTIFIER, "D06", user, session, body.model_dump())


@router.get("/identifier-lookup")
def lookup_identifier(value: str = Query(min_length=1, max_length=128),
                      user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    require_department(user, "D06", "read")
    row = session.scalar(select(InventoryIdentifier).where(
        InventoryIdentifier.tenant_id == user.tenant_id, InventoryIdentifier.value == value,
    ))
    if row is None:
        raise ResourceNotFound("Identifier")
    stock = find_record(InventoryItem, row.inventory_id, user, session)
    return {"identifier": payload(row, IDENTIFIER),
            "inventory": payload(stock, ("sku", "name", "quantity", "version"))}
