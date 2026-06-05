"""LLM abstraction.

Primary path: OpenAI **Responses API** (the brief's recommended runtime for new
agents, since Assistants sunsets 2026-08-26). Supports text, JSON-mode, and
image input (for the food-photo / receipt agents).

Fallback path: a deterministic, template-based synthesiser so briefings, OCR
summaries and nudges still produce coherent output with no key and no network.
The rest of the app calls ``get_llm()`` and never branches on availability.
"""
from __future__ import annotations

import base64
import json
from typing import Any, Optional

from spark.config import settings


class LLM:
    def __init__(self) -> None:
        self._client = None
        self._enabled = settings.llm_enabled
        if self._enabled:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=settings.openai_api_key)
            except Exception:
                self._enabled = False

    @property
    def enabled(self) -> bool:
        return self._enabled and self._client is not None

    # ------------------------------------------------------------------ #
    # text
    # ------------------------------------------------------------------ #
    def complete(
        self,
        system: str,
        user: str,
        *,
        model: Optional[str] = None,
        max_tokens: int = 700,
        temperature: float = 0.4,
    ) -> str:
        if not self.enabled:
            return self._fallback_text(system, user)
        try:
            resp = self._client.responses.create(
                model=model or settings.openai_model,
                input=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_output_tokens=max_tokens,
                temperature=temperature,
            )
            return _extract_text(resp)
        except Exception as exc:
            return self._fallback_text(system, user, error=str(exc))

    def complete_json(
        self,
        system: str,
        user: str,
        *,
        schema_hint: str = "",
        model: Optional[str] = None,
    ) -> dict:
        if not self.enabled:
            return {}
        try:
            resp = self._client.responses.create(
                model=model or settings.openai_mini_model,
                input=[
                    {
                        "role": "system",
                        "content": system + "\nReturn ONLY valid JSON. " + schema_hint,
                    },
                    {"role": "user", "content": user},
                ],
                temperature=0.1,
            )
            return _safe_json(_extract_text(resp))
        except Exception:
            return {}

    # ------------------------------------------------------------------ #
    # vision (food photos / receipts)
    # ------------------------------------------------------------------ #
    def vision_json(self, prompt: str, image_bytes: bytes, *, schema_hint: str = "") -> dict:
        """Return structured JSON extracted from an image. Empty dict if unavailable."""
        if not self.enabled:
            return {}
        try:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            resp = self._client.responses.create(
                model=settings.openai_model,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_text", "text": prompt + "\n" + schema_hint},
                            {
                                "type": "input_image",
                                "image_url": f"data:image/jpeg;base64,{b64}",
                            },
                        ],
                    }
                ],
                temperature=0.1,
            )
            return _safe_json(_extract_text(resp))
        except Exception:
            return {}

    # ------------------------------------------------------------------ #
    # deterministic fallback
    # ------------------------------------------------------------------ #
    @staticmethod
    def _fallback_text(system: str, user: str, error: str = "") -> str:
        # We don't hallucinate facts offline; we structure what we were given.
        note = " (offline synthesiser)" if not error else f" (LLM error, using fallback: {error})"
        # Pull any bullet-like lines straight through so briefings remain useful.
        lines = [ln.strip() for ln in user.splitlines() if ln.strip()]
        body = "\n".join(f"• {ln}" for ln in lines[:12]) if lines else "No source items."
        return f"[Summary{note}]\n{body}"


def _extract_text(resp: Any) -> str:
    # Responses API convenience accessor, with a manual fallback.
    text = getattr(resp, "output_text", None)
    if text:
        return text.strip()
    try:
        chunks: list[str] = []
        for item in resp.output:  # type: ignore[attr-defined]
            for content in getattr(item, "content", []) or []:
                if getattr(content, "type", "") in {"output_text", "text"}:
                    chunks.append(getattr(content, "text", ""))
        return "".join(chunks).strip()
    except Exception:
        return ""


def _safe_json(text: str) -> dict:
    if not text:
        return {}
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        # try to locate the first {...} block
        start, end = text.find("{"), text.rfind("}")
        if 0 <= start < end:
            try:
                return json.loads(text[start : end + 1])
            except Exception:
                return {}
    return {}


_singleton: Optional[LLM] = None


def get_llm() -> LLM:
    global _singleton
    if _singleton is None:
        _singleton = LLM()
    return _singleton
