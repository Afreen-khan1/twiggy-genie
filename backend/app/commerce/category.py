"""Deterministic dish category derivation from the dish name.

The dataset has no `category` column. We derive one from the dish name so the
menu API can group dishes into sections. The rules are ordered — the first
matching rule wins. This ordering is deliberate and tested.
"""

from __future__ import annotations

# Ordered: specific categories first, broad categories last.
# Each entry is (category_name, tuple_of_substrings_to_match_in_name).
# Matching is case-insensitive on the dish name.
CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Biryani", ("biryani",)),
    (
        "Street Food",
        ("kathi roll", "vada pav", "pav bhaji", "pani puri", "bhel puri", "dabeli"),
    ),
    (
        "Indo-Chinese",
        ("manchurian", "noodles", "fried rice", "kung pao", "chilli paneer", "hakka"),
    ),
    ("Desserts", ("rasmalai", "jamun", "custard", "brownie", "chikki")),
    ("Seafood", ("fish", "prawn", "crab")),
    ("Thali", ("thali",)),
    ("Healthy Bowls", ("salad", "bowl", "khichdi", "chaat")),
    (
        "South Indian",
        ("dosa", "idli", "vada", "upma", "sambar", "chettinad", "lemon rice", "medu"),
    ),
    (
        "North Indian",
        (
            "paneer",
            "chicken",
            "rogan",
            "dal",
            "paratha",
            "jeera",
            "butter",
            "chole",
            "bhature",
            "kadai",
        ),
    ),
)

DEFAULT_CATEGORY = "Main Course"


def derive_category(dish_name: str) -> str:
    """Return the derived category for a dish name."""
    if not dish_name:
        return DEFAULT_CATEGORY
    low = dish_name.lower()
    for category, patterns in CATEGORY_RULES:
        for pattern in patterns:
            if pattern in low:
                return category
    return DEFAULT_CATEGORY