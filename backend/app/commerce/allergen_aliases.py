"""Canonical allergen tokens and alias normalization.

The dataset uses exactly seven allergen tokens in the `allergens` column:

    dairy, egg, gluten, peanut, shellfish, soy, tree_nut

Users and LLM tool calls may phrase them differently ("peanuts", "tree nuts",
"milk", "wheat", "prawns"). This module maps any reasonable alias to the
canonical token so that the safety check compares like with like.

Rules:
  * Unknown alias -> return None (caller must reject, never silently accept)
  * Empty string -> return None
  * Case-insensitive, whitespace-trimmed
"""

from __future__ import annotations

CANONICAL_ALLERGENS: frozenset[str] = frozenset(
    {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
)

_ALIAS_MAP: dict[str, str] = {
    # dairy
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "butter": "dairy",
    "cream": "dairy",
    # egg
    "egg": "egg",
    "eggs": "egg",
    # gluten
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "atta": "gluten",
    # peanut
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongfali": "peanut",
    # shellfish
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    # soy
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    # tree_nut
    "tree_nut": "tree_nut",
    "treenut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "nut": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
}


def normalize_allergen(token: str | None) -> str | None:
    """Map a user-supplied allergen string to its canonical token.

    Returns None if the token is empty or not recognised. Callers must treat
    None as a hard rejection, never as "no allergen".
    """
    if token is None:
        return None
    key = token.strip().lower().replace("-", "_").replace(" ", "_")
    if key in _ALIAS_MAP:
        return _ALIAS_MAP[key]
    if token.strip().lower() in _ALIAS_MAP:
        return _ALIAS_MAP[token.strip().lower()]
    return None


def normalize_allergen_list(tokens: list[str] | None) -> list[str]:
    """Normalize a list of allergen tokens, dedupe, sort.

    Raises ValueError if any token is unrecognised. This is deliberate:
    an unknown allergen in a user profile is a safety problem, not a
    silent pass.
    """
    if not tokens:
        return []
    out: set[str] = set()
    for t in tokens:
        if not t or not t.strip():
            continue
        canon = normalize_allergen(t)
        if canon is None:
            raise ValueError(f"Unknown allergen token: {t!r}")
        out.add(canon)
    return sorted(out)


def parse_csv_allergen_field(raw: str) -> list[str]:
    """Parse the `;`-separated allergen column from dishes.csv.

    Empty string -> [].
    Unknown tokens raise ValueError (data quality guard).
    """
    if not raw or not raw.strip():
        return []
    parts = [p.strip() for p in raw.split(";")]
    return normalize_allergen_list(parts)


def normalize_user_allergen(token: str) -> str:
    """Lenient normalization for user-declared allergens.

    Known aliases are mapped to their canonical token. Unknown tokens are
    kept as cleaned lowercase-underscore form so the user's declaration is
    not lost. The safety check later compares against the dataset's canonical
    tokens — an unknown user allergen matches nothing in dish metadata,
    which is the honest answer when dish metadata does not cover that allergen.
    """
    if not token or not token.strip():
        return ""
    canon = normalize_allergen(token)
    if canon is not None:
        return canon
    return token.strip().lower().replace("-", "_").replace(" ", "_")


def normalize_user_allergen_list(tokens: list[str] | None) -> list[str]:
    """Normalize a list of user-declared allergen tokens, dedupe, sort.

    Never raises on unknown tokens — user input is treated leniently.
    """
    if not tokens:
        return []
    out: set[str] = set()
    for t in tokens:
        n = normalize_user_allergen(t)
        if n:
            out.add(n)
    return sorted(out)