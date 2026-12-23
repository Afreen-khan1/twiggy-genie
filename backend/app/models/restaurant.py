from datetime import datetime, time

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String, Text, Time, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 4", name="ck_restaurant_price_band"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_restaurant_rating"),
    )

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)

    city: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    # Stored verbatim from the dataset. NEVER injected into any prompt.
    description: Mapped[str] = mapped_column(Text, nullable=False)
    description_is_untrusted: Mapped[bool] = mapped_column(nullable=False, default=True)

    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)

    rating: Mapped[float] = mapped_column(Float, nullable=False)

    opens_at: Mapped[time] = mapped_column(Time, nullable=False)
    closes_at: Mapped[time] = mapped_column(Time, nullable=False)
    open_hours_raw: Mapped[str] = mapped_column(String(20), nullable=False)

    # Static flag from the dataset. The *real* "open right now" check is
    # is_open_flag AND opens_at <= current_time <= closes_at, done in code.
    is_open_flag: Mapped[bool] = mapped_column(nullable=False, default=True)

    price_band: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )