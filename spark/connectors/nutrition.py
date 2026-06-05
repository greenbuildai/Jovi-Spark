"""Nutrition grounding via USDA FoodData Central (public-domain, free key).

The health agent uses this to *ground* a food-photo guess in real nutrient data
rather than trusting the model's number. If no key, returns a small built-in
table so calorie estimates remain plausible and clearly flagged.
"""
from __future__ import annotations

from spark.config import settings
from .base import Feed, http_get_json

# Tiny offline table (per typical serving) so the health card works with no key.
_OFFLINE_TABLE = {
    "paneer tikka": {"calories": 320, "protein_g": 18, "carbs_g": 9, "fat_g": 23},
    "idli": {"calories": 58, "protein_g": 2, "carbs_g": 12, "fat_g": 0.4},
    "dosa": {"calories": 168, "protein_g": 3.9, "carbs_g": 29, "fat_g": 3.7},
    "chicken biryani": {"calories": 290, "protein_g": 14, "carbs_g": 26, "fat_g": 14},
    "dal": {"calories": 180, "protein_g": 9, "carbs_g": 27, "fat_g": 4},
    "roti": {"calories": 120, "protein_g": 3, "carbs_g": 18, "fat_g": 3.7},
    "salad": {"calories": 90, "protein_g": 3, "carbs_g": 12, "fat_g": 3},
    "coffee": {"calories": 30, "protein_g": 1, "carbs_g": 3, "fat_g": 1.5},
}


def _round_macros(d: dict) -> dict:
    return {k: round(v, 1) if isinstance(v, (int, float)) else v for k, v in d.items()}


def lookup_food(name: str) -> Feed:
    name_l = (name or "").strip().lower()
    if settings.usda_fdc_key:
        data = http_get_json(
            "https://api.nal.usda.gov/fdc/v1/foods/search",
            params={
                "query": name_l or "food",
                "pageSize": 1,
                "api_key": settings.usda_fdc_key,
            },
        )
        foods = (data or {}).get("foods") or []
        if foods:
            nutrients = {n.get("nutrientName", ""): n.get("value") for n in foods[0].get("foodNutrients", [])}
            item = {
                "food_item": foods[0].get("description", name),
                "calories": nutrients.get("Energy"),
                "protein_g": nutrients.get("Protein"),
                "carbs_g": nutrients.get("Carbohydrate, by difference"),
                "fat_g": nutrients.get("Total lipid (fat)"),
                "source": "usda",
            }
            return Feed("usda", [_round_macros(item)], live=True)

    # offline fallback: best substring match
    for key, macros in _OFFLINE_TABLE.items():
        if key in name_l or name_l in key:
            return Feed(
                "offline-table",
                [{"food_item": name or key, "source": "offline-table", **macros}],
                live=False,
                note="Estimated from a small built-in table — add USDA_FDC_KEY for grounded values.",
            )
    return Feed(
        "estimate",
        [{"food_item": name or "meal", "calories": 250, "protein_g": 10,
          "carbs_g": 30, "fat_g": 9, "source": "rough-estimate"}],
        live=False,
        note="Rough generic estimate — please correct the portion/ingredients.",
    )
