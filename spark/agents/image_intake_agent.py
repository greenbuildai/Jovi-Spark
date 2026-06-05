"""Image-intake agent — turns receipt/meal photos into structured, editable logs.

Receipts → expense rows (consent: finance). Meals → nutrition rows grounded
against USDA (consent: health). Both paths persist the image locally, attach a
confidence score, and leave every field editable. Low-confidence extractions are
flagged so the user can correct rather than silently trusting a guess.
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from spark.config import UPLOAD_DIR, settings
from spark.connectors import nutrition as nutrition_conn
from spark.connectors import ocr
from spark.compliance import privacy
from spark.database import repository as repo


def _save_image(image_bytes: bytes, suffix: str) -> str:
    name = f"{uuid.uuid4().hex}.{suffix}"
    path = UPLOAD_DIR / name
    path.write_bytes(image_bytes)
    return f"uploads/{name}"


def ingest_receipt(user_id: int, image_bytes: bytes, suffix: str = "jpg") -> dict[str, Any]:
    if not repo.has_consent(user_id, "finance"):
        repo.audit(user_id, "read_blocked", "finance", "receipt upload without consent")
        return {"error": "consent_required", "category": "finance",
                "message": "Enable the 'finance' data category to log receipts."}

    image_ref = _save_image(image_bytes, suffix)
    parsed = ocr.parse_receipt(image_bytes)
    parsed["image_ref"] = image_ref

    row = repo.add_transaction(
        user_id,
        occurred_on=parsed.get("occurred_on"),
        merchant=parsed.get("merchant"),
        category=parsed.get("category", "uncategorised"),
        amount=parsed.get("amount") or 0,
        currency=parsed.get("currency", settings.currency),
        source="receipt_ocr",
        image_ref=image_ref,
        confidence=parsed.get("confidence"),
        raw=parsed,
    )
    repo.audit(user_id, "write", "finance", f"receipt → tx#{row['id']} ({parsed.get('source')})")
    return {
        "transaction": row,
        "extracted": parsed,
        "needs_review": (parsed.get("confidence") or 0) < 0.6 or not parsed.get("amount"),
        "live_ocr": parsed.get("live", False),
    }


def ingest_meal(
    user_id: int, image_bytes: bytes, suffix: str = "jpg", name_hint: Optional[str] = None
) -> dict[str, Any]:
    if not repo.has_consent(user_id, "health"):
        repo.audit(user_id, "read_blocked", "health", "meal upload without consent")
        return {"error": "consent_required", "category": "health",
                "message": "Enable the 'health' data category to log meals."}

    image_ref = _save_image(image_bytes, suffix)
    guess = ocr.parse_meal(image_bytes)
    food_name = name_hint or guess.get("food_item") or ""

    # Ground macros against USDA (or offline table) when the vision guess is thin.
    grounding = nutrition_conn.lookup_food(food_name)
    grounded = grounding.items[0] if grounding.items else {}

    # prefer USDA-grounded macros; keep vision's portion + name.
    merged = {
        "food_item": food_name or grounded.get("food_item", "meal"),
        "portion": guess.get("portion", "1 serving"),
        "calories": grounded.get("calories") if grounded.get("calories") is not None else guess.get("calories"),
        "protein_g": grounded.get("protein_g") if grounded.get("protein_g") is not None else guess.get("protein_g"),
        "carbs_g": grounded.get("carbs_g"),
        "fat_g": grounded.get("fat_g"),
        "confidence": min(guess.get("confidence", 0.4), 0.9 if grounding.live else 0.5),
        "grounded_by": grounding.source,
        "grounding_live": grounding.live,
    }

    row = repo.add_health_log(
        user_id,
        food_item=merged["food_item"],
        calories=merged["calories"],
        protein_g=merged["protein_g"],
        carbs_g=merged["carbs_g"],
        fat_g=merged["fat_g"],
        portion=merged["portion"],
        confidence=merged["confidence"],
        source="photo",
        image_ref=image_ref,
        raw={"vision": guess, "grounding": grounded},
    )
    repo.audit(user_id, "write", "health", f"meal → log#{row['id']} ({grounding.source})")
    return {
        "health_log": row,
        "extracted": merged,
        "needs_review": (merged.get("confidence") or 0) < 0.6 or not merged.get("calories"),
        "note": grounding.note,
        "live_ocr": guess.get("live", False),
    }
