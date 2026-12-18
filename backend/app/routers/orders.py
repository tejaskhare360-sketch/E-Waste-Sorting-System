from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..constants import InventoryAvailability, OrderStatus
from ..dependencies import get_db
from ..models import Inventory, Order, SortedItem
from ..schemas import OrderCreate, OrderRead

router = APIRouter(tags=["orders"])


@router.post("/orders", response_model=OrderRead, status_code=201)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)) -> OrderRead:
    inventory = db.scalar(
        select(Inventory)
        .options(joinedload(Inventory.item).joinedload(SortedItem.category))
        .where(Inventory.item_id == str(payload.item_id))
    )
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if inventory.availability != InventoryAvailability.AVAILABLE.value:
        raise HTTPException(status_code=409, detail="Inventory item is not available")

    order = Order(
        order_id=str(uuid4()),
        item_id=inventory.item_id,
        status=OrderStatus.PLACED.value,
    )
    inventory.availability = InventoryAvailability.RESERVED.value
    db.add(order)
    db.commit()
    return OrderRead(
        order_id=order.order_id,
        item_id=order.item_id,
        status=OrderStatus(order.status),
        created_at=order.created_at,
    )


@router.get("/orders", response_model=list[OrderRead])
def list_orders(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[OrderRead]:
    orders = db.scalars(
        select(Order)
        .order_by(Order.created_at.desc(), Order.order_id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        OrderRead(
            order_id=order.order_id,
            item_id=order.item_id,
            status=OrderStatus(order.status),
            created_at=order.created_at,
        )
        for order in orders
    ]
