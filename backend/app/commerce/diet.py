"""The 4-user-diet x 3-veg_type x 2-jain_friendly compatibility matrix.

The competition contract fixes the user-facing diet enum to exactly four
lowercase values: `veg`, `jain`, `eggetarian`, `nonveg`. The dataset's
`dishes.veg_type` has exactly three values: `veg`, `egg`, `nonveg`.

This module is the ONLY place that decides whether a dish is compatible
with a user's diet. The agent, the LLM, the MCP tools and the HTTP API
all call `is_dish_allowed_for_diet`. There is no other code path.
"""

from __future__ import annotations

USER_DIETS: frozenset[str] = frozenset({"veg", "jain", "eggetarian", "nonveg"})
VEG_TYPES: frozenset[str] = frozenset({"veg", "egg", "nonveg"})


def is_dish_allowed_for_diet(
    diet: str,
    veg_type: str,
    jain_friendly: bool,
) -> bool:
    """Return True only if the dish is safe for the user's diet.

    Rules:
      veg        -> veg_type == "veg"       (jain_friendly ignored)
      jain       -> veg_type == "veg" AND jain_friendly
      eggetarian -> veg_type in ("veg", "egg")
      nonveg     -> any veg_type
    """
    if diet not in USER_DIETS:
        raise ValueError(f"Unknown user diet: {diet!r}")
    if veg_type not in VEG_TYPES:
        raise ValueError(f"Unknown dish veg_type: {veg_type!r}")

    if diet == "veg":
        return veg_type == "veg"
    if diet == "jain":
        return veg_type == "veg" and bool(jain_friendly)
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    # diet == "nonveg"
    return True