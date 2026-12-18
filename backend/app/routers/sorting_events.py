from datetime import timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..constants import SortingStatus
from ..dependencies import get_db
from ..models import Inventory, SortedItem, WasteCategory, utc_now
from ..schemas import SortingEventCreate, SortingEventRead

router = APIRouter(tags=["sorting events"])


def _to_response(item: SortedItem) -> SortingEventRead:
    timestamp = item.timestamp
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return SortingEventRead(
        item_id=item.item_id,
        category=item.category.name,
        ai_confidence=item.ai_confidence,
        sorting_status=SortingStatus(item.sorting_status),
        timestamp=timestamp,
    )


@router.post("/sorting-events", response_model=SortingEventRead, status_code=201)
def create_sorting_event(
    payload: SortingEventCreate,
    db: Session = Depends(get_db),
) -> SortingEventRead:
    category = db.scalar(
        select(WasteCategory).where(WasteCategory.name == payload.category.value)
    )
    if category is None:
        # The category table is seeded at startup; absence indicates bad DB state.
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="Waste categories are unavailable")

    item = SortedItem(
        item_id=str(payload.item_id or uuid4()),
        category=category,
        ai_confidence=payload.ai_confidence,
        sorting_status=payload.sorting_status.value,
        timestamp=payload.timestamp or utc_now(),
    )
    db.add(item)
    db.flush()

    if payload.sorting_status == SortingStatus.SUCCESS:
        db.add(Inventory(item_id=item.item_id, availability="available"))

    db.commit()
    return _to_response(item)


@router.get("/sorting-events", response_model=list[SortingEventRead])
def list_sorting_events(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[SortingEventRead]:
    statement = (
        select(SortedItem)
        .options(joinedload(SortedItem.category))
        .order_by(SortedItem.timestamp.desc(), SortedItem.item_id)
        .offset(offset)
        .limit(limit)
    )
    return [_to_response(item) for item in db.scalars(statement).all()]
