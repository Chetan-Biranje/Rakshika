"""Keep allocated warehouse stock within the existing global stock total."""
from sqlalchemy import func, select, update

from universal_os.models import InventoryItem, StockReservation, WarehouseBalance


def allocated_quantity(session, tenant_id: str, inventory_id: str) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(WarehouseBalance.quantity), 0)).where(
        WarehouseBalance.tenant_id == tenant_id,
        WarehouseBalance.inventory_id == inventory_id,
    )))


def allocated_floor():
    return select(func.coalesce(func.sum(WarehouseBalance.quantity), 0)).where(
        WarehouseBalance.tenant_id == InventoryItem.tenant_id,
        WarehouseBalance.inventory_id == InventoryItem.id,
    ).correlate(InventoryItem).scalar_subquery()


def claim_stock_version(session, tenant_id: str, inventory_id: str, version: int) -> bool:
    # Claim the same row used by the purchase, adjustment and dispatch paths
    # before inspecting or mutating any warehouse allocations.
    result = session.execute(update(InventoryItem).where(
        InventoryItem.id == inventory_id, InventoryItem.tenant_id == tenant_id,
        InventoryItem.version == version,
    ).values(version=version + 1))
    return result.rowcount == 1


def reserved_floor():
    return select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
        StockReservation.tenant_id == InventoryItem.tenant_id,
        StockReservation.inventory_id == InventoryItem.id,
        StockReservation.status == "held",
    ).correlate(InventoryItem).scalar_subquery()


def reserved_quantity(session, tenant_id: str, inventory_id: str) -> int:
    return int(session.scalar(select(func.coalesce(func.sum(StockReservation.quantity), 0)).where(
        StockReservation.tenant_id == tenant_id,
        StockReservation.inventory_id == inventory_id,
        StockReservation.status == "held",
    )))
