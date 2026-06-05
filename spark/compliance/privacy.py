"""Privacy primitives: consent gating, audited reads, right-to-erasure.

Privacy is treated as product architecture, not a legal afterthought (GDPR Art.5
purpose-limitation / minimisation; India DPDP 2023 + 2025 rules). Sensitive data
categories can only be read when consent is granted, every such read is audited,
and a real erasure path purges a category and logs it.
"""
from __future__ import annotations

from typing import Any, Callable

from spark.database import repository as repo

# Categories that gate reads. 'tasks'/'briefings' are first-party and not gated.
SENSITIVE_CATEGORIES = {"mail", "calendar", "health", "finance", "psychometrics", "location"}


class ConsentError(PermissionError):
    """Raised when code tries to read a sensitive category without consent."""


def consent_state(user_id: int) -> list[dict]:
    return repo.list_consents(user_id)


def record_consent(user_id: int, category: str, granted: bool, purpose: str = "") -> dict:
    row = repo.set_consent(user_id, category, granted, purpose)
    repo.audit(
        user_id,
        "consent_granted" if granted else "consent_revoked",
        category,
        purpose or "",
    )
    return row


def guarded_read(user_id: int, category: str, reader: Callable[[], Any]) -> Any:
    """Run ``reader`` only if consent exists for ``category``; audit the access.

    For non-sensitive categories, runs without a consent check but still audits.
    """
    if category in SENSITIVE_CATEGORIES and not repo.has_consent(user_id, category):
        repo.audit(user_id, "read_blocked", category, "consent not granted")
        raise ConsentError(f"No consent for '{category}'")
    repo.audit(user_id, "read", category, "guarded access")
    return reader()


def erase_category(user_id: int, category: str) -> dict:
    deleted = repo.purge_category(user_id, category)
    # also revoke consent on erasure for sensitive categories
    if category in SENSITIVE_CATEGORIES:
        repo.set_consent(user_id, category, False, "erased by user")
    return {"category": category, "deleted_rows": deleted, "status": "erased"}


def privacy_notice() -> dict:
    return {
        "principles": [
            "Local-first storage (your data stays in a local SQLite file).",
            "Purpose limitation: each category is used only for the briefing/logging you enabled.",
            "Consent-gated reads for mail, calendar, health, finance, psychometrics, location.",
            "Full audit log of sensitive access.",
            "Right to erasure: purge any category on demand.",
            "Outward actions (email/calendar/finance) require explicit approval.",
        ],
        "frameworks_considered": ["GDPR Art.5", "India DPDP Act 2023 + 2025 rules",
                                  "Google Workspace Limited Use", "Health Connect sensitivity"],
        "erasable_categories": ["health", "finance", "psychometrics", "watchlist", "tasks", "briefings"],
    }
