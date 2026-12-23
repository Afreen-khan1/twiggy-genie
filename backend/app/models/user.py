from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # True for users created via /api/eval/token. They cannot log in
    # because their password is random and unknown.
    is_eval: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'jain', 'eggetarian', 'nonveg')",
            name="ck_user_profile_diet",
        ),
        CheckConstraint(
            "spice_preference BETWEEN 0 AND 5",
            name="ck_user_profile_spice",
        ),
        CheckConstraint("budget >= 0", name="ck_user_profile_budget"),
    )

    # 1:1 with users — user_id is both PK and FK
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    diet: Mapped[str] = mapped_column(String(15), nullable=False, default="veg")
    allergens: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    city: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    budget: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    preferred_cuisines: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    spice_preference: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )