"""Shared connector helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import httpx


@dataclass
class Feed:
    source: str
    items: list[dict] = field(default_factory=list)
    live: bool = False          # True if data came from a real provider
    note: str = ""              # human-readable status (e.g. "sample data — add NEWSAPI_KEY")

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "items": self.items,
            "live": self.live,
            "note": self.note,
        }


def http_get_json(
    url: str,
    *,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 12.0,
) -> Optional[Any]:
    """GET JSON, returning None on any failure (caller falls back to sample)."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url, params=params, headers=headers)
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None


def http_post_json(
    url: str,
    *,
    json_body: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: float = 15.0,
) -> Optional[Any]:
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.post(url, json=json_body, headers=headers)
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None
