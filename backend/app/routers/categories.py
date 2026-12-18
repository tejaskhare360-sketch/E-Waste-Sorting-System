from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import get_db
from ..models import WasteCategory
from ..schemas import CategoryRead

router = APIRouter(tags=["categories"])


@router.get("/categories", response_model=list[CategoryRead])
def list_categories(db: Session = Depends(get_db)) -> list[WasteCategory]:
    return list(db.scalars(select(WasteCategory).order_by(WasteCategory.id)).all())
