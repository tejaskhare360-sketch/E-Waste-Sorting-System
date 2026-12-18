"""Shared category and status values used by API and persistence layers."""

from enum import Enum


class WasteCategoryName(str, Enum):
    PCBS = "PCBs"
    WIRES = "Wires"
    CELLS_AND_BATTERIES = "Cells and Batteries"
    PLASTIC_SCRAP = "Plastic Scrap"
    SCRAP_METALS = "Scrap Metals"
    OTHERS = "Others"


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


WASTE_CATEGORIES = tuple(category.value for category in WasteCategoryName)
