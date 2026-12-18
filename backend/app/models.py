"""SQLAlchemy models for categories, sorting events, stock, and orders."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WasteCategory(Base):
    __tablename__ = "waste_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)

    sorted_items: Mapped[list[SortedItem]] = relationship(
        back_populates="category"
    )


class SortedItem(Base):
    __tablename__ = "sorted_items"
    __table_args__ = (
        CheckConstraint(
            "ai_confidence >= 0.0 AND ai_confidence <= 1.0",
            name="ck_sorted_items_confidence_range",
        ),
        CheckConstraint(
            "sorting_status IN ('success', 'needs_review', 'failed')",
            name="ck_sorted_items_status",
        ),
    )

    item_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("waste_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    ai_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    sorting_status: Mapped[str] = mapped_column(String(20), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    category: Mapped[WasteCategory] = relationship(back_populates="sorted_items")
    inventory: Mapped[Inventory | None] = relationship(
        back_populates="item", uselist=False, cascade="all, delete-orphan"
    )


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint(
            "availability IN ('available', 'reserved', 'sold')",
            name="ck_inventory_availability",
        ),
    )

    item_id: Mapped[str] = mapped_column(
        ForeignKey("sorted_items.item_id", ondelete="CASCADE"), primary_key=True
    )
    availability: Mapped[str] = mapped_column(
        String(16), nullable=False, default="available"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    item: Mapped[SortedItem] = relationship(back_populates="inventory")
    orders: Mapped[list[Order]] = relationship(back_populates="inventory")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("item_id", name="uq_orders_item_id"),
        CheckConstraint(
            "status IN ('placed', 'fulfilled', 'cancelled')",
            name="ck_orders_status",
        ),
    )

    order_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    item_id: Mapped[str] = mapped_column(
        ForeignKey("inventory.item_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="placed")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    inventory: Mapped[Inventory] = relationship(back_populates="orders")
