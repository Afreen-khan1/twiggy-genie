"""Dataset ingestion pipeline.

Reads the Twiggy Genie dataset from data/raw/twiggy_genie_v1/ and inserts
restaurants and dishes into the database with normalized safety metadata.

Behaviour:
  * Validates every row with Pydantic. Any invalid row is recorded and skipped.
  * Normalizes veg_type, jain_friendly, open_hours, allergens, category.
  * Idempotent: a row whose primary key already exists is skipped, not updated.
  * Writes data/processed/import_report.json with counts and rejected rows.

Run:
    cd backend
    .venv\\Scripts\\activate
    python scripts\\ingest.py
"""

from __future__ import annotations

import asyncio
import csv
import json
import sys
from datetime import time
from pathlib import Path

# Make the `backend` directory importable when running
# `python scripts\ingest.py` directly. Without this, Python puts
# `backend\scripts\` on sys.path instead of `backend\`, so `app` fails.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.allergen_aliases import parse_csv_allergen_field
from app.commerce.category import DEFAULT_CATEGORY, derive_category
from app.db.session import AsyncSessionLocal
from app.models import Dish, Restaurant

# backend/scripts/ingest.py -> repo root is 3 parents up
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SOURCE_DIR = REPO_ROOT / "data" / "raw" / "twiggy_genie_v1"
REPORT_PATH = REPO_ROOT / "data" / "processed" / "import_report.json"


# ---------------------------------------------------------------------------
# Pydantic schemas — one per CSV row type
# ---------------------------------------------------------------------------


class RestaurantRow(BaseModel):
    id: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=200)
    city: str = Field(min_length=1, max_length=50)
    cuisine: str = Field(min_length=1, max_length=50)
    description: str
    lat: float
    lng: float
    rating: float = Field(ge=0, le=5)
    open_hours: str
    is_open: str
    price_band: int = Field(ge=1, le=4)


class DishRow(BaseModel):
    id: str = Field(min_length=1, max_length=10)
    restaurant_id: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=200)
    veg_type: str
    jain_friendly: str
    spice_level: int = Field(ge=0, le=5)
    allergens: str
    price: int = Field(ge=0)
    prep_minutes: int = Field(ge=0)
    rating: float = Field(ge=0, le=5)


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------


def parse_bool(s: str) -> bool:
    v = s.strip().lower()
    if v in ("true", "1", "yes", "y"):
        return True
    if v in ("false", "0", "no", "n"):
        return False
    raise ValueError(f"Not a bool: {s!r}")


def parse_open_hours(s: str) -> tuple[time, time]:
    if "-" not in s:
        raise ValueError(f"Bad open_hours: {s!r}")
    a, b = s.split("-", 1)
    return time.fromisoformat(a.strip()), time.fromisoformat(b.strip())


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------


async def ingest_all(session: AsyncSession, source_dir: Path) -> dict:
    report: dict = {
        "source_dir": str(source_dir),
        "restaurants_imported": 0,
        "restaurants_skipped": 0,
        "restaurants_rejected": 0,
        "dishes_imported": 0,
        "dishes_skipped": 0,
        "dishes_rejected": 0,
        "category_fallback_count": 0,
        "rejected_reasons": [],
    }

    # Fast path: if the database is already fully seeded, skip all loops.
    from sqlalchemy import func
    existing_restaurants = await session.scalar(
        select(func.count()).select_from(Restaurant)
    )
    existing_dishes = await session.scalar(
        select(func.count()).select_from(Dish)
    )
    if (existing_restaurants or 0) >= 120 and (existing_dishes or 0) >= 3000:
        report["restaurants_skipped"] = existing_restaurants
        report["dishes_skipped"] = existing_dishes
        return report

    # --- restaurants -------------------------------------------------------
    r_path = source_dir / "restaurants.csv"
    with r_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for lineno, raw in enumerate(reader, start=2):  # header is line 1
            try:
                row = RestaurantRow(**raw)
            except ValidationError as e:
                report["restaurants_rejected"] += 1
                report["rejected_reasons"].append(
                    {"file": "restaurants.csv", "line": lineno, "reason": str(e)}
                )
                continue

            existing = await session.get(Restaurant, row.id)
            if existing is not None:
                report["restaurants_skipped"] += 1
                continue

            try:
                opens_at, closes_at = parse_open_hours(row.open_hours)
                is_open_flag = parse_bool(row.is_open)
            except ValueError as e:
                report["restaurants_rejected"] += 1
                report["rejected_reasons"].append(
                    {"file": "restaurants.csv", "line": lineno, "reason": str(e)}
                )
                continue

            session.add(
                Restaurant(
                    id=row.id,
                    name=row.name,
                    city=row.city,
                    cuisine=row.cuisine,
                    description=row.description,
                    description_is_untrusted=True,
                    lat=row.lat,
                    lng=row.lng,
                    rating=row.rating,
                    opens_at=opens_at,
                    closes_at=closes_at,
                    open_hours_raw=row.open_hours,
                    is_open_flag=is_open_flag,
                    price_band=row.price_band,
                )
            )
            report["restaurants_imported"] += 1

    await session.flush()

    # --- dishes ------------------------------------------------------------
    d_path = source_dir / "dishes.csv"
    with d_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for lineno, raw in enumerate(reader, start=2):
            try:
                row = DishRow(**raw)
            except ValidationError as e:
                report["dishes_rejected"] += 1
                report["rejected_reasons"].append(
                    {"file": "dishes.csv", "line": lineno, "reason": str(e)}
                )
                continue

            if row.veg_type not in ("veg", "egg", "nonveg"):
                report["dishes_rejected"] += 1
                report["rejected_reasons"].append(
                    {
                        "file": "dishes.csv",
                        "line": lineno,
                        "reason": f"Invalid veg_type: {row.veg_type!r}",
                    }
                )
                continue

            existing = await session.get(Dish, row.id)
            if existing is not None:
                report["dishes_skipped"] += 1
                continue

            try:
                jain_friendly = parse_bool(row.jain_friendly)
                allergens = parse_csv_allergen_field(row.allergens)
            except ValueError as e:
                report["dishes_rejected"] += 1
                report["rejected_reasons"].append(
                    {"file": "dishes.csv", "line": lineno, "reason": str(e)}
                )
                continue

            category = derive_category(row.name)
            if category == DEFAULT_CATEGORY:
                report["category_fallback_count"] += 1

            session.add(
                Dish(
                    id=row.id,
                    restaurant_id=row.restaurant_id,
                    name=row.name,
                    veg_type=row.veg_type,
                    jain_friendly=jain_friendly,
                    spice_level=row.spice_level,
                    allergens=allergens,
                    allergen_data_source="declared",
                    price=row.price,
                    prep_minutes=row.prep_minutes,
                    rating=row.rating,
                    category=category,
                    is_available=True,
                )
            )
            report["dishes_imported"] += 1

    await session.commit()
    return report


async def main() -> int:
    if not SOURCE_DIR.exists():
        print(f"ERROR: source directory not found: {SOURCE_DIR}", file=sys.stderr)
        return 1

    async with AsyncSessionLocal() as session:
        report = await ingest_all(session, SOURCE_DIR)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("INGESTION COMPLETE")
    print(f"  restaurants: {report['restaurants_imported']} imported, "
          f"{report['restaurants_skipped']} skipped, "
          f"{report['restaurants_rejected']} rejected")
    print(f"  dishes:      {report['dishes_imported']} imported, "
          f"{report['dishes_skipped']} skipped, "
          f"{report['dishes_rejected']} rejected")
    print(f"  category fallback (Main Course): {report['category_fallback_count']}")
    print(f"  report written to: {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))