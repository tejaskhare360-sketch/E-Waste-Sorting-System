from datetime import timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..constants import InventoryAvailability, SortingStatus
from ..dependencies import get_db
from ..models import Inventory, SortedItem
from ..schemas import InventoryPatch, InventoryRead

router = APIRouter(tags=["inventory"])


def _to_response(inventory: Inventory) -> InventoryRead:
    item = inventory.item
    timestamp = item.timestamp
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    created_at = inventory.created_at
    if created_at.tzinfo is None or created_at.utcoffset() is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    updated_at = inventory.updated_at
    if updated_at.tzinfo is None or updated_at.utcoffset() is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    return InventoryRead(
        item_id=inventory.item_id,
        category=item.category.name,
        ai_confidence=item.ai_confidence,
        sorting_status=SortingStatus(item.sorting_status),
        item_timestamp=timestamp,
        availability=InventoryAvailability(inventory.availability),
        created_at=created_at,
        updated_at=updated_at,
    )


def _inventory_query():
    return select(Inventory).options(
        joinedload(Inventory.item).joinedload(SortedItem.category)
    )


@router.get("/inventory", response_model=list[InventoryRead])
def list_inventory(
    availability: InventoryAvailability | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[InventoryRead]:
    statement = _inventory_query()
    if availability is not None:
        statement = statement.where(Inventory.availability == availability.value)
    statement = statement.order_by(Inventory.created_at.desc(), Inventory.item_id)
    statement = statement.offset(offset).limit(limit)
    return [_to_response(item) for item in db.scalars(statement).all()]


@router.get("/inventory/{item_id}", response_model=InventoryRead)
def get_inventory_item(
    item_id: UUID,
    db: Session = Depends(get_db),
) -> InventoryRead:
    inventory = db.scalar(
        _inventory_query().where(Inventory.item_id == str(item_id))
    )
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    return _to_response(inventory)


@router.patch("/inventory/{item_id}", response_model=InventoryRead)
def update_inventory_item(
    item_id: UUID,
    payload: InventoryPatch,
    db: Session = Depends(get_db),
) -> InventoryRead:
    inventory = db.scalar(
        _inventory_query().where(Inventory.item_id == str(item_id))
    )
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    inventory.availability = payload.availability.value
    db.commit()
    return _to_response(inventory)
