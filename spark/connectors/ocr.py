"""Image-native extraction: receipts → structured expense, meal photos → food guess.

Per the brief: *specialised extractors first, LLM reasoning second.* We expose a
provider-abstracted surface (OpenAI vision, Azure Invoice model) and always fall
back to a transparent heuristic so a photo never produces a hard error — only a
lower-confidence, fully-editable result.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

import httpx

from spark.config import settings
from spark.core.llm import get_llm

_RECEIPT_PROMPT = (
    "You are an expense receipt parser. Extract the merchant, the transaction date "
    "(YYYY-MM-DD), the grand total as a number, the 3-letter currency code, and a "
    "spending category (food, groceries, travel, fuel, utilities, shopping, health, "
    "other). If a field is unreadable, use null."
)
_RECEIPT_SCHEMA = (
    'JSON shape: {"merchant": str|null, "occurred_on": "YYYY-MM-DD"|null, '
    '"amount": number|null, "currency": str|null, "category": str|null, '
    '"confidence": 0..1}'
)

_FOOD_PROMPT = (
    "You are a dietary photo assistant. Identify the most likely single food/dish "
    "in the image and estimate the portion. Be explicit that this is an estimate. "
    "Do NOT diagnose anything."
)
_FOOD_SCHEMA = (
    'JSON shape: {"food_item": str, "portion": str, '
    '"calories": number|null, "protein_g": number|null, '
    '"carbs_g": number|null, "fat_g": number|null, "confidence": 0..1}'
)


def _azure_receipt(image_bytes: bytes) -> Optional[dict]:
    endpoint = settings.azure_docintel_endpoint.rstrip("/")
    key = settings.azure_docintel_key
    if not endpoint or not key:
        return None
    try:
        url = f"{endpoint}/documentintelligence/documentModels/prebuilt-invoice:analyze"
        with httpx.Client(timeout=30) as client:
            submit = client.post(
                url,
                params={"api-version": "2024-02-29-preview"},
                headers={
                    "Ocp-Apim-Subscription-Key": key,
                    "Content-Type": "application/octet-stream",
                },
                content=image_bytes,
            )
            submit.raise_for_status()
            op = submit.headers.get("operation-location")
            if not op:
                return None
            # poll once or twice
            for _ in range(6):
                res = client.get(op, headers={"Ocp-Apim-Subscription-Key": key})
                body = res.json()
                if body.get("status") == "succeeded":
                    docs = body["analyzeResult"]["documents"][0]["fields"]
                    return {
                        "merchant": (docs.get("VendorName") or {}).get("content"),
                        "amount": (docs.get("InvoiceTotal") or {}).get("valueCurrency", {}).get("amount"),
                        "currency": (docs.get("InvoiceTotal") or {}).get("valueCurrency", {}).get("currencyCode"),
                        "occurred_on": (docs.get("InvoiceDate") or {}).get("valueDate"),
                        "category": "other",
                        "confidence": docs.get("InvoiceTotal", {}).get("confidence", 0.7),
                    }
                if body.get("status") == "failed":
                    return None
        return None
    except Exception:
        return None


def parse_receipt(image_bytes: bytes) -> dict:
    """Return a structured, editable expense dict with a confidence score."""
    provider = settings.ocr_provider.lower()

    if provider in {"auto", "azure"}:
        az = _azure_receipt(image_bytes)
        if az and az.get("amount"):
            az.setdefault("category", "other")
            az["source"] = "azure-docintel"
            az["live"] = True
            return _normalise_receipt(az)

    if provider in {"auto", "openai"}:
        data = get_llm().vision_json(_RECEIPT_PROMPT, image_bytes, schema_hint=_RECEIPT_SCHEMA)
        if data:
            data["source"] = "openai-vision"
            data["live"] = True
            return _normalise_receipt(data)

    # transparent fallback — nothing extracted, user fills it in
    return _normalise_receipt(
        {
            "merchant": None,
            "amount": None,
            "currency": settings.currency,
            "occurred_on": date.today().isoformat(),
            "category": "uncategorised",
            "confidence": 0.0,
            "source": "manual-fallback",
            "live": False,
            "note": "Couldn't auto-read this receipt (no vision provider). Please enter the amount.",
        }
    )


def parse_meal(image_bytes: bytes) -> dict:
    """Return an editable food guess (grounded later against USDA)."""
    if settings.ocr_provider.lower() in {"auto", "openai"}:
        data = get_llm().vision_json(_FOOD_PROMPT, image_bytes, schema_hint=_FOOD_SCHEMA)
        if data and data.get("food_item"):
            data["source"] = "openai-vision"
            data["live"] = True
            data.setdefault("confidence", 0.5)
            return data
    return {
        "food_item": "",
        "portion": "1 serving",
        "calories": None,
        "confidence": 0.0,
        "source": "manual-fallback",
        "live": False,
        "note": "Couldn't auto-identify the dish (no vision provider). Type the food name to ground it against USDA data.",
    }


def _normalise_receipt(d: dict) -> dict:
    cur = (d.get("currency") or settings.currency or "INR").upper()
    try:
        amount = float(d.get("amount")) if d.get("amount") is not None else None
    except (TypeError, ValueError):
        amount = None
    return {
        "merchant": d.get("merchant"),
        "amount": amount,
        "currency": cur,
        "occurred_on": d.get("occurred_on") or date.today().isoformat(),
        "category": (d.get("category") or "uncategorised").lower(),
        "confidence": float(d.get("confidence") or 0.0),
        "source": d.get("source", "unknown"),
        "live": bool(d.get("live")),
        "note": d.get("note", ""),
    }
