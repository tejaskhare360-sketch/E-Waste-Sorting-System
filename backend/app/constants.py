"""Shared category and status values used by API and persistence layers."""

from enum import Enum

from .bin_layout import BIN_CATEGORIES, WasteCategory as WasteCategoryName


class SortingStatus(str, Enum):
    SUCCESS = "success"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class InventoryAvailability(str, Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    SOLD = "sold"


class OrderStatus(str, Enum):
    PLACED = "placed"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


WASTE_CATEGORIES = BIN_CATEGORIES
BIN_INDEX_BY_CATEGORY = {name: index for index, name in enumerate(WASTE_CATEGORIES)}
