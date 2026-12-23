from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="ck_dish_veg_type"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="ck_dish_spice_level"),
        CheckConstraint("price >= 0", name="ck_dish_price_nonneg"),
        CheckConstraint("prep_minutes >= 0", name="ck_dish_prep_minutes_nonneg"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_dish_rating"),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    veg_type: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    jain_friendly: Mapped[bool] = mapped_column(nullable=False, default=False)

    spice_level: Mapped[int] = mapped_column(Integer, nullable=False)

    # List of normalized allergen tokens, e.g. ["peanut", "soy"].
    # Empty list = "restaurant declared no allergens". Source is tracked
    # separately so the UI can be honest about provenance.
    allergens: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    allergen_data_source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="declared"
    )

    price: Mapped[int] = mapped_column(Integer, nullable=False)  # rupees, integer
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    # Derived at ingest time from the dish name (rules in scripts/ingest.py).
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    # Not in dataset. Used by Smart Meal Swap and hidden-test scenarios.
    is_available: Mapped[bool] = mapped_column(nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )