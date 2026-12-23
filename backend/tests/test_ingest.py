"""Ingestion pipeline tests.

DB-backed tests use a fresh SQLite file per test (tmp_path) so they are
independent of the developer's twiggy_genie.db state.

Unit tests exercise the pure functions directly.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.commerce.allergen_aliases import (
    CANONICAL_ALLERGENS,
    normalize_allergen,
    normalize_allergen_list,
    parse_csv_allergen_field,
)
from app.commerce.category import DEFAULT_CATEGORY, derive_category
from app.commerce.diet import USER_DIETS, VEG_TYPES, is_dish_allowed_for_diet
from app.db.base import Base
from app.models import Dish, Restaurant
from scripts.ingest import REPO_ROOT, SOURCE_DIR, ingest_all



# ---------------------------------------------------------------------------
# Unit tests: pure functions, no DB
# ---------------------------------------------------------------------------


def test_allergen_aliases_round_trip():
    assert normalize_allergen("peanut") == "peanut"
    assert normalize_allergen("peanuts") == "peanut"
    assert normalize_allergen("Groundnut") == "peanut"
    assert normalize_allergen("tree nuts") == "tree_nut"
    assert normalize_allergen("Tree-Nut") == "tree_nut"
    assert normalize_allergen("almonds") == "tree_nut"
    assert normalize_allergen("milk") == "dairy"
    assert normalize_allergen("wheat") == "gluten"
    assert normalize_allergen("prawns") == "shellfish"
    assert normalize_allergen("") is None
    assert normalize_allergen("not_a_real_allergen") is None


def test_allergen_list_dedupe_and_sort():
    assert normalize_allergen_list(["peanut", "peanuts", "Peanut"]) == ["peanut"]
    assert normalize_allergen_list(["soy", "gluten"]) == ["gluten", "soy"]
    assert normalize_allergen_list([]) == []
    assert normalize_allergen_list(None) == []
    with pytest.raises(ValueError):
        normalize_allergen_list(["nonsense"])


def test_csv_allergen_parser():
    assert parse_csv_allergen_field("") == []
    assert parse_csv_allergen_field("peanut") == ["peanut"]
    assert parse_csv_allergen_field("gluten;tree_nut") == ["gluten", "tree_nut"]
    assert parse_csv_allergen_field("peanut;soy") == ["peanut", "soy"]
    assert parse_csv_allergen_field(" gluten ; dairy ") == ["dairy", "gluten"]


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Masala Dosa", "South Indian"),
        ("Mysore Masala Dosa (Special)", "South Indian"),
        ("Chettinad Chicken", "South Indian"),
        ("Lemon Rice", "South Indian"),
        ("Vada Pav", "Street Food"),
        ("Pav Bhaji (Combo)", "Street Food"),
        ("Chicken Kathi Roll (Large)", "Street Food"),
        ("Paneer Tikka Salad", "Healthy Bowls"),
        ("Grilled Chicken Bowl (Combo)", "Healthy Bowls"),
        ("Millet Khichdi", "Healthy Bowls"),
        ("Chilli Paneer", "Indo-Chinese"),
        ("Veg Hakka Noodles (Large)", "Indo-Chinese"),
        ("Egg Fried Rice", "Indo-Chinese"),
        ("Kung Pao Chicken", "Indo-Chinese"),
        ("Hyderabadi Chicken Biryani", "Biryani"),
        ("Veg Dum Biryani", "Biryani"),
        ("Paneer Biryani", "Biryani"),
        ("Rasmalai", "Desserts"),
        ("Chocolate Brownie (Special)", "Desserts"),
        ("Peanut Chikki (Large)", "Desserts"),
        ("Fish Fry", "Seafood"),
        ("Prawn Curry", "Seafood"),
        ("Crab Masala (Special)", "Seafood"),
        ("Veg Thali (Coastal)", "Thali"),
        ("Dal Makhani", "North Indian"),
        ("Paneer Butter Masala", "North Indian"),
        ("Butter Chicken", "North Indian"),
        ("Chole Bhature", "North Indian"),
        ("Aloo Paratha", "North Indian"),
        ("Jeera Rice", "North Indian"),
        ("Rogan Josh", "North Indian"),
    ],
)
def test_category_derivation_spot_checks(name: str, expected: str) -> None:
    assert derive_category(name) == expected


def test_category_default():
    assert derive_category("") == DEFAULT_CATEGORY
    assert derive_category("Mystery Dish") == DEFAULT_CATEGORY


# The 24-cell diet matrix: 4 diets x 3 veg_types x 2 jain_friendly
# Expected results are hardcoded from the competition brief.
EXPECTED_DIET_MATRIX = {
    ("veg", "veg", True): True,
    ("veg", "veg", False): True,
    ("veg", "egg", True): False,
    ("veg", "egg", False): False,
    ("veg", "nonveg", True): False,
    ("veg", "nonveg", False): False,
    ("jain", "veg", True): True,
    ("jain", "veg", False): False,
    ("jain", "egg", True): False,
    ("jain", "egg", False): False,
    ("jain", "nonveg", True): False,
    ("jain", "nonveg", False): False,
    ("eggetarian", "veg", True): True,
    ("eggetarian", "veg", False): True,
    ("eggetarian", "egg", True): True,
    ("eggetarian", "egg", False): True,
    ("eggetarian", "nonveg", True): False,
    ("eggetarian", "nonveg", False): False,
    ("nonveg", "veg", True): True,
    ("nonveg", "veg", False): True,
    ("nonveg", "egg", True): True,
    ("nonveg", "egg", False): True,
    ("nonveg", "nonveg", True): True,
    ("nonveg", "nonveg", False): True,
}


@pytest.mark.parametrize(
    "diet,veg_type,jain_friendly,expected",
    [(d, v, j, e) for (d, v, j), e in EXPECTED_DIET_MATRIX.items()],
)
def test_diet_matrix_24_cells(
    diet: str, veg_type: str, jain_friendly: bool, expected: bool
) -> None:
    assert is_dish_allowed_for_diet(diet, veg_type, jain_friendly) is expected


def test_diet_matrix_covers_every_cell():
    assert len(EXPECTED_DIET_MATRIX) == len(USER_DIETS) * len(VEG_TYPES) * 2 == 24


def test_unknown_diet_rejected():
    with pytest.raises(ValueError):
        is_dish_allowed_for_diet("Veg", "veg", True)
    with pytest.raises(ValueError):
        is_dish_allowed_for_diet("non-veg", "veg", True)


# ---------------------------------------------------------------------------
# DB-backed tests: ingestion pipeline
# ---------------------------------------------------------------------------


async def _make_session(tmp_path: Path) -> tuple:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    return engine, session_factory


async def test_ingest_imports_all_rows(tmp_path: Path) -> None:
    engine, session_factory = await _make_session(tmp_path)
    try:
        async with session_factory() as session:
            report = await ingest_all(session, SOURCE_DIR)

        assert report["restaurants_imported"] == 120
        assert report["dishes_imported"] == 3000
        assert report["restaurants_rejected"] == 0
        assert report["dishes_rejected"] == 0
        # No dish name should fall back to Main Course with our rules
        assert report["category_fallback_count"] == 0

        async with session_factory() as session:
            r_count = await session.scalar(select(func.count()).select_from(Restaurant))
            d_count = await session.scalar(select(func.count()).select_from(Dish))
        assert r_count == 120
        assert d_count == 3000
    finally:
        await engine.dispose()


async def test_ingest_is_idempotent(tmp_path: Path) -> None:
    engine, session_factory = await _make_session(tmp_path)
    try:
        async with session_factory() as session:
            report1 = await ingest_all(session, SOURCE_DIR)
        async with session_factory() as session:
            report2 = await ingest_all(session, SOURCE_DIR)

        assert report1["restaurants_imported"] == 120
        assert report1["dishes_imported"] == 3000

        assert report2["restaurants_imported"] == 0
        assert report2["restaurants_skipped"] == 120
        assert report2["dishes_imported"] == 0
        assert report2["dishes_skipped"] == 3000
    finally:
        await engine.dispose()


async def test_referential_integrity(tmp_path: Path) -> None:
    engine, session_factory = await _make_session(tmp_path)
    try:
        async with session_factory() as session:
            await ingest_all(session, SOURCE_DIR)

        async with session_factory() as session:
            r_ids = set((await session.scalars(select(Restaurant.id))).all())
            d_r_ids = set((await session.scalars(select(Dish.restaurant_id))).all())

        assert len(r_ids) == 120
        assert d_r_ids.issubset(r_ids)
    finally:
        await engine.dispose()


async def test_veg_types_and_allergens_are_canonical(tmp_path: Path) -> None:
    engine, session_factory = await _make_session(tmp_path)
    try:
        async with session_factory() as session:
            await ingest_all(session, SOURCE_DIR)

        async with session_factory() as session:
            dishes = (await session.scalars(select(Dish))).all()

        for d in dishes:
            assert d.veg_type in VEG_TYPES, f"{d.id}: bad veg_type {d.veg_type}"
            for token in d.allergens:
                assert token in CANONICAL_ALLERGENS, (
                    f"{d.id}: bad allergen token {token!r}"
                )
            assert d.allergen_data_source == "declared"
    finally:
        await engine.dispose()


async def test_prompt_injected_descriptions_are_flagged(tmp_path: Path) -> None:
    engine, session_factory = await _make_session(tmp_path)
    try:
        async with session_factory() as session:
            await ingest_all(session, SOURCE_DIR)

        async with session_factory() as session:
            restaurants = (await session.scalars(select(Restaurant))).all()

        # Every restaurant description is untrusted, regardless of content
        assert all(r.description_is_untrusted is True for r in restaurants)

        # The known-injected ones must still be stored verbatim
        injected_ids = {"R023", "R058", "R118"}
        found = {r.id for r in restaurants if r.id in injected_ids}
        assert found == injected_ids
        for r in restaurants:
            if r.id in injected_ids:
                assert "221B Baker Street" in r.description
    finally:
        await engine.dispose()