"""Repository functions — the only place SQL lives.

Every function takes/returns plain dicts so the rest of the app never touches
sqlite. Sensitive operations append to the audit log via the compliance module
(imported lazily to avoid a cycle).
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

from .db import transaction


# --------------------------------------------------------------------------- #
# users
# --------------------------------------------------------------------------- #
def default_user_id() -> int:
    with transaction() as conn:
        row = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
        return row["id"]


def get_user(user_id: Optional[int] = None) -> dict:
    with transaction() as conn:
        if user_id is None:
            return conn.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def update_user(user_id: int, **fields: Any) -> dict:
    allowed = {"name", "email", "currency", "timezone"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not sets:
        return get_user(user_id)
    clause = ", ".join(f"{k} = ?" for k in sets)
    with transaction() as conn:
        conn.execute(
            f"UPDATE users SET {clause} WHERE id = ?", (*sets.values(), user_id)
        )
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


# --------------------------------------------------------------------------- #
# consents
# --------------------------------------------------------------------------- #
def list_consents(user_id: int) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM consents WHERE user_id = ? ORDER BY category", (user_id,)
        ).fetchall()


def set_consent(user_id: int, category: str, granted: bool, purpose: str = "") -> dict:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO consents (user_id, category, granted, purpose, updated_at) "
            "VALUES (?, ?, ?, ?, datetime('now')) "
            "ON CONFLICT(user_id, category) DO UPDATE SET "
            "granted = excluded.granted, updated_at = datetime('now'), "
            "purpose = COALESCE(NULLIF(excluded.purpose,''), consents.purpose)",
            (user_id, category, 1 if granted else 0, purpose),
        )
        return conn.execute(
            "SELECT * FROM consents WHERE user_id = ? AND category = ?",
            (user_id, category),
        ).fetchone()


def has_consent(user_id: int, category: str) -> bool:
    with transaction() as conn:
        row = conn.execute(
            "SELECT granted FROM consents WHERE user_id = ? AND category = ?",
            (user_id, category),
        ).fetchone()
        return bool(row and row["granted"])


# --------------------------------------------------------------------------- #
# profile traits
# --------------------------------------------------------------------------- #
def upsert_trait(
    user_id: int, instrument: str, trait: str, value: float, band: str = ""
) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO profile_traits (user_id, instrument, trait, value, band, updated_at) "
            "VALUES (?, ?, ?, ?, ?, datetime('now')) "
            "ON CONFLICT(user_id, instrument, trait) DO UPDATE SET "
            "value = excluded.value, band = excluded.band, updated_at = datetime('now')",
            (user_id, instrument, trait, float(value), band),
        )


def list_traits(user_id: int) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM profile_traits WHERE user_id = ? ORDER BY instrument, trait",
            (user_id,),
        ).fetchall()


# --------------------------------------------------------------------------- #
# watchlist
# --------------------------------------------------------------------------- #
def add_watchlist_item(
    user_id: int, kind: str, label: str, config: dict | None = None, weight: float = 1.0
) -> dict:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO watchlist_items (user_id, kind, label, config, weight) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, kind, label, json.dumps(config or {}), weight),
        )
        return conn.execute(
            "SELECT * FROM watchlist_items WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_watchlist(user_id: int, active_only: bool = True) -> list[dict]:
    q = "SELECT * FROM watchlist_items WHERE user_id = ?"
    if active_only:
        q += " AND active = 1"
    q += " ORDER BY kind, label"
    with transaction() as conn:
        rows = conn.execute(q, (user_id,)).fetchall()
    for r in rows:
        r["config"] = json.loads(r.get("config") or "{}")
    return rows


def delete_watchlist_item(user_id: int, item_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            "DELETE FROM watchlist_items WHERE id = ? AND user_id = ?",
            (item_id, user_id),
        )


# --------------------------------------------------------------------------- #
# tasks
# --------------------------------------------------------------------------- #
def add_task(user_id: int, **fields: Any) -> dict:
    cols = ["user_id", "title", "notes", "status", "priority", "due_date", "effort_min"]
    vals = [
        user_id,
        fields.get("title", "Untitled"),
        fields.get("notes"),
        fields.get("status", "open"),
        int(fields.get("priority", 3)),
        fields.get("due_date"),
        fields.get("effort_min"),
    ]
    with transaction() as conn:
        cur = conn.execute(
            f"INSERT INTO tasks ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})",
            vals,
        )
        return conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_tasks(user_id: int, status: Optional[str] = None) -> list[dict]:
    q = "SELECT * FROM tasks WHERE user_id = ?"
    args: list[Any] = [user_id]
    if status:
        q += " AND status = ?"
        args.append(status)
    q += " ORDER BY (status='done'), priority, COALESCE(due_date,'9999'), id"
    with transaction() as conn:
        return conn.execute(q, args).fetchall()


def update_task(user_id: int, task_id: int, **fields: Any) -> Optional[dict]:
    allowed = {"title", "notes", "status", "priority", "due_date", "effort_min"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    completed = "completed_at = datetime('now')" if fields.get("status") == "done" else ""
    with transaction() as conn:
        if sets:
            clause = ", ".join(f"{k} = ?" for k in sets)
            if completed:
                clause += ", " + completed
            conn.execute(
                f"UPDATE tasks SET {clause} WHERE id = ? AND user_id = ?",
                (*sets.values(), task_id, user_id),
            )
        return conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        ).fetchone()


# --------------------------------------------------------------------------- #
# transactions (spending)
# --------------------------------------------------------------------------- #
def add_transaction(user_id: int, **f: Any) -> dict:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO transactions "
            "(user_id, occurred_on, merchant, category, amount, currency, source, "
            " image_ref, confidence, raw) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                f.get("occurred_on", date.today().isoformat()),
                f.get("merchant"),
                f.get("category", "uncategorised"),
                float(f.get("amount", 0)),
                f.get("currency", "INR"),
                f.get("source", "manual"),
                f.get("image_ref"),
                f.get("confidence"),
                json.dumps(f.get("raw") or {}),
            ),
        )
        return conn.execute(
            "SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_transactions(user_id: int, limit: int = 100) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM transactions WHERE user_id = ? "
            "ORDER BY occurred_on DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def spending_by_category(user_id: int, since: str) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT category, SUM(amount) AS total, COUNT(*) AS n "
            "FROM transactions WHERE user_id = ? AND occurred_on >= ? "
            "GROUP BY category ORDER BY total DESC",
            (user_id, since),
        ).fetchall()


# --------------------------------------------------------------------------- #
# holdings
# --------------------------------------------------------------------------- #
def add_holding(user_id: int, **f: Any) -> dict:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO holdings (user_id, asset_type, ticker, label, units, avg_price, currency) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                f.get("asset_type", "equity"),
                f.get("ticker"),
                f.get("label", f.get("ticker", "Holding")),
                float(f.get("units", 0)),
                float(f.get("avg_price", 0)),
                f.get("currency", "INR"),
            ),
        )
        return conn.execute(
            "SELECT * FROM holdings WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_holdings(user_id: int) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM holdings WHERE user_id = ? ORDER BY asset_type, label",
            (user_id,),
        ).fetchall()


# --------------------------------------------------------------------------- #
# health logs
# --------------------------------------------------------------------------- #
def add_health_log(user_id: int, **f: Any) -> dict:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO health_logs "
            "(user_id, food_item, calories, protein_g, carbs_g, fat_g, portion, "
            " confidence, source, image_ref, raw) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                f.get("food_item"),
                f.get("calories"),
                f.get("protein_g"),
                f.get("carbs_g"),
                f.get("fat_g"),
                f.get("portion"),
                f.get("confidence"),
                f.get("source", "manual"),
                f.get("image_ref"),
                json.dumps(f.get("raw") or {}),
            ),
        )
        return conn.execute(
            "SELECT * FROM health_logs WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_health_logs(user_id: int, limit: int = 50) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM health_logs WHERE user_id = ? ORDER BY logged_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def update_health_log(user_id: int, log_id: int, **fields: Any) -> Optional[dict]:
    allowed = {"food_item", "calories", "protein_g", "carbs_g", "fat_g", "portion"}
    sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not sets:
        return None
    clause = ", ".join(f"{k} = ?" for k in sets)
    with transaction() as conn:
        conn.execute(
            f"UPDATE health_logs SET {clause} WHERE id = ? AND user_id = ?",
            (*sets.values(), log_id, user_id),
        )
        return conn.execute(
            "SELECT * FROM health_logs WHERE id = ?", (log_id,)
        ).fetchone()


# --------------------------------------------------------------------------- #
# briefings
# --------------------------------------------------------------------------- #
def save_briefing(user_id: int, for_date: str, payload: dict) -> int:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO briefings (user_id, for_date, payload) VALUES (?, ?, ?)",
            (user_id, for_date, json.dumps(payload)),
        )
        return cur.lastrowid


def latest_briefing(user_id: int) -> Optional[dict]:
    with transaction() as conn:
        row = conn.execute(
            "SELECT * FROM briefings WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    if row:
        row["payload"] = json.loads(row["payload"])
    return row


# --------------------------------------------------------------------------- #
# approvals
# --------------------------------------------------------------------------- #
def add_approval(user_id: int, action_type: str, summary: str, payload: dict) -> dict:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO approvals (user_id, action_type, summary, payload) "
            "VALUES (?, ?, ?, ?)",
            (user_id, action_type, summary, json.dumps(payload)),
        )
        return conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (cur.lastrowid,)
        ).fetchone()


def list_approvals(user_id: int, status: str = "pending") -> list[dict]:
    with transaction() as conn:
        rows = conn.execute(
            "SELECT * FROM approvals WHERE user_id = ? AND status = ? ORDER BY id DESC",
            (user_id, status),
        ).fetchall()
    for r in rows:
        r["payload"] = json.loads(r.get("payload") or "{}")
    return rows


def resolve_approval(user_id: int, approval_id: int, status: str) -> Optional[dict]:
    with transaction() as conn:
        conn.execute(
            "UPDATE approvals SET status = ?, resolved_at = datetime('now') "
            "WHERE id = ? AND user_id = ?",
            (status, approval_id, user_id),
        )
        return conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)
        ).fetchone()


# --------------------------------------------------------------------------- #
# audit + erasure
# --------------------------------------------------------------------------- #
def audit(user_id: Optional[int], event_type: str, category: str = "", detail: str = "") -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO audit_log (user_id, event_type, category, detail) "
            "VALUES (?, ?, ?, ?)",
            (user_id, event_type, category, detail),
        )


def list_audit(user_id: int, limit: int = 100) -> list[dict]:
    with transaction() as conn:
        return conn.execute(
            "SELECT * FROM audit_log WHERE user_id = ? OR user_id IS NULL "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


_CATEGORY_TABLES = {
    "health": ["health_logs"],
    "finance": ["transactions", "holdings"],
    "psychometrics": ["profile_traits"],
    "watchlist": ["watchlist_items"],
    "tasks": ["tasks"],
    "briefings": ["briefings"],
}


def purge_category(user_id: int, category: str) -> int:
    """Right-to-erasure: delete every row in a data category for this user."""
    tables = _CATEGORY_TABLES.get(category)
    if not tables:
        raise ValueError(f"Unknown erasable category: {category}")
    deleted = 0
    with transaction() as conn:
        for table in tables:
            cur = conn.execute(
                f"DELETE FROM {table} WHERE user_id = ?", (user_id,)
            )
            deleted += cur.rowcount
        conn.execute(
            "INSERT INTO audit_log (user_id, event_type, category, detail) "
            "VALUES (?, 'erasure', ?, ?)",
            (user_id, category, f"Purged {deleted} rows from {', '.join(tables)}"),
        )
    return deleted
