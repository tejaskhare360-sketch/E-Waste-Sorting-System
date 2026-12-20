from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import get_db
from ..constants import BIN_INDEX_BY_CATEGORY
from ..models import WasteCategory
from ..schemas import CategoryRead

router = APIRouter(tags=["categories"])


@router.get("/categories", response_model=list[CategoryRead])
def list_categories(db: Session = Depends(get_db)) -> list[CategoryRead]:
    categories = db.scalars(select(WasteCategory).order_by(WasteCategory.id)).all()
    return [
        CategoryRead(id=category.id, name=category.name,
                     bin_index=BIN_INDEX_BY_CATEGORY.get(category.name))
        for category in categories
    ]
