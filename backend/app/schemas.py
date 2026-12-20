"""Pydantic request and response schemas for the backend API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from .constants import (
    InventoryAvailability,
    OrderStatus,
    SortingStatus,
    WasteCategoryName,
)


def _utc_isoformat(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class StrictInputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HealthRead(BaseModel):
    status: str
    database: str


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    bin_index: int | None


class SortingEventCreate(StrictInputModel):
    item_id: Optional[UUID] = None
    category: WasteCategoryName
    ai_confidence: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    sorting_status: SortingStatus
    timestamp: Optional[datetime] = None

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def require_review_for_fallback(self) -> SortingEventCreate:
        if (
            self.category == WasteCategoryName.OTHERS
            and self.sorting_status == SortingStatus.SUCCESS
        ):
            raise ValueError("Others fallback events cannot be marked successful")
        return self


class SortingEventRead(BaseModel):
    item_id: str
    category: str
    ai_confidence: float
    sorting_status: SortingStatus
    timestamp: datetime

    @field_serializer("timestamp")
    def serialize_timestamp(self, value: datetime) -> str:
        return _utc_isoformat(value)


class InventoryPatch(StrictInputModel):
    availability: InventoryAvailability


class InventoryRead(BaseModel):
    item_id: str
    category: str
    ai_confidence: float
    sorting_status: SortingStatus
    item_timestamp: datetime
    availability: InventoryAvailability
    created_at: datetime
    updated_at: datetime

    @field_serializer("item_timestamp", "created_at", "updated_at")
    def serialize_timestamps(self, value: datetime) -> str:
        return _utc_isoformat(value)


class OrderCreate(StrictInputModel):
    item_id: UUID


class OrderRead(BaseModel):
    order_id: str
    item_id: str
    status: OrderStatus
    created_at: datetime

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        return _utc_isoformat(value)
