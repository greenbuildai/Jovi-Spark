"""SQLite connection management + schema bootstrap.

No ORM on purpose: the prototype values transparency and zero heavy deps over
abstraction. Rows come back as plain dicts.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from spark.config import settings

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- A single local user for the prototype, but the schema is multi-user ready.
CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL DEFAULT 'You',
    email        TEXT,
    currency     TEXT NOT NULL DEFAULT 'INR',
    timezone     TEXT NOT NULL DEFAULT 'Asia/Kolkata',
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Consent ledger: one row per data category the user has (or hasn't) allowed.
CREATE TABLE IF NOT EXISTS consents (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category     TEXT NOT NULL,           -- mail, calendar, health, finance, psychometrics, location
    granted      INTEGER NOT NULL DEFAULT 0,
    purpose      TEXT,
    updated_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, category)
);

-- Psychographic / preference traits from opt-in questionnaires (TIPI/WHO-5/MEQ/risk).
CREATE TABLE IF NOT EXISTS profile_traits (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    instrument   TEXT NOT NULL,           -- tipi, who5, meq, risk
    trait        TEXT NOT NULL,           -- e.g. openness, wellbeing, chronotype, risk_tolerance
    value        REAL NOT NULL,
    band         TEXT,                    -- human label, e.g. "morning type"
    updated_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, instrument, trait)
);

-- User-enabled concepts / watchlist items (topics, competitors, employers, holdings, launches).
CREATE TABLE IF NOT EXISTS watchlist_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,           -- topic | competitor | employer | holding | launch_category | role
    label        TEXT NOT NULL,
    config       TEXT,                    -- JSON: tickers, board tokens, query terms, weight
    weight       REAL NOT NULL DEFAULT 1.0,
    active       INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tasks / deadlines (the sovereign replacement for "Notion tasks").
CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    notes        TEXT,
    status       TEXT NOT NULL DEFAULT 'open',  -- open | doing | done
    priority     INTEGER NOT NULL DEFAULT 3,    -- 1 (highest) .. 5
    due_date     TEXT,
    effort_min   INTEGER,                       -- estimated minutes
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);

-- Spending ledger (kept local for the data-localisation posture).
CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    occurred_on  TEXT NOT NULL,
    merchant     TEXT,
    category     TEXT,
    amount       REAL NOT NULL,
    currency     TEXT NOT NULL DEFAULT 'INR',
    source       TEXT,                    -- manual | receipt_ocr
    image_ref    TEXT,
    confidence   REAL,
    raw          TEXT,                    -- JSON of extracted fields
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Portfolio holdings for the watchlist + finance planner.
CREATE TABLE IF NOT EXISTS holdings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    asset_type   TEXT NOT NULL,           -- equity | etf | mutual_fund | gold | bond | cash
    ticker       TEXT,
    label        TEXT NOT NULL,
    units        REAL NOT NULL DEFAULT 0,
    avg_price    REAL NOT NULL DEFAULT 0,
    currency     TEXT NOT NULL DEFAULT 'INR',
    updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Health / nutrition logs (image-native, editable, confidence-bearing).
CREATE TABLE IF NOT EXISTS health_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    logged_at    TEXT NOT NULL DEFAULT (datetime('now')),
    food_item    TEXT,
    calories     REAL,
    protein_g    REAL,
    carbs_g      REAL,
    fat_g        REAL,
    portion      TEXT,
    confidence   REAL,
    source       TEXT,                    -- manual | photo
    image_ref    TEXT,
    editable     INTEGER NOT NULL DEFAULT 1,
    raw          TEXT
);

-- Generated daily briefing artifacts (the "one daily object").
CREATE TABLE IF NOT EXISTS briefings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    for_date     TEXT NOT NULL,
    payload      TEXT NOT NULL,           -- full JSON daily object
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Approval queue: outward-facing actions wait here for human go/no-go.
CREATE TABLE IF NOT EXISTS approvals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action_type  TEXT NOT NULL,           -- send_email | calendar_block | finance_action | health_advice
    summary      TEXT NOT NULL,
    payload      TEXT,                    -- JSON of the proposed action
    status       TEXT NOT NULL DEFAULT 'pending',  -- pending | approved | rejected | executed
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    resolved_at  TEXT
);

-- Tamper-evident-ish audit log for every sensitive read/write/purge.
CREATE TABLE IF NOT EXISTS audit_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER,
    event_type   TEXT NOT NULL,
    category     TEXT,
    detail       TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id, status);
CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id, occurred_on);
CREATE INDEX IF NOT EXISTS idx_health_user ON health_logs(user_id, logged_at);
CREATE INDEX IF NOT EXISTS idx_watch_user ON watchlist_items(user_id, active);
"""


def _dict_factory(cursor: sqlite3.Cursor, row: tuple) -> dict:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = _dict_factory
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables (idempotent) and ensure a default user + consent rows exist."""
    with transaction() as conn:
        conn.executescript(SCHEMA)
        row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        if row["n"] == 0:
            conn.execute(
                "INSERT INTO users (name, currency, timezone) VALUES (?, ?, ?)",
                ("You", settings.currency, settings.timezone),
            )
        user = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
        uid = user["id"]
        for category in (
            "mail",
            "calendar",
            "health",
            "finance",
            "psychometrics",
            "location",
        ):
            conn.execute(
                "INSERT OR IGNORE INTO consents (user_id, category, granted, purpose) "
                "VALUES (?, ?, 0, ?)",
                (uid, category, f"Personalised {category} briefing & logging"),
            )
