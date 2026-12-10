"""
db/database.py — SQLite Database
Task 1: Persistent storage for the office facilities desk
Group 110 | Variant V03 | AIMLCZG521

V03 shared account: memory_facts.scope controls visibility
  'shared'  → member_id NULL   → all members see it
  'private' → member_id set    → only that member sees it

Author: Member 2
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

# Persistent file used by the Streamlit UI (tests still use ":memory:").
_DB_FILE = str(Path(__file__).resolve().parent.parent / "servicemate.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY,
    label      TEXT NOT NULL,
    office     TEXT,
    floor      TEXT,
    plan       TEXT
);

CREATE TABLE IF NOT EXISTS members (
    member_id  TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    name       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rooms (
    room_id  TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    floor    TEXT NOT NULL,
    capacity INTEGER NOT NULL,
    has_vc   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    member_id  TEXT NOT NULL,
    room_id    TEXT NOT NULL,
    date       TEXT NOT NULL,
    start      TEXT NOT NULL,
    end        TEXT NOT NULL,
    status     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    idem_key   TEXT UNIQUE          -- idempotency: prevents duplicate writes
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id   TEXT PRIMARY KEY,
    account_id  TEXT NOT NULL,
    member_id   TEXT NOT NULL,
    location    TEXT NOT NULL,
    description TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    idem_key    TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS memory_facts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    member_id  TEXT,               -- NULL when scope='shared'
    scope      TEXT NOT NULL,      -- 'shared' | 'private'
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source     TEXT
);

CREATE TABLE IF NOT EXISTS memory_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    member_id  TEXT NOT NULL,
    date       TEXT NOT NULL,
    kind       TEXT NOT NULL,
    summary    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_actions (
    account_id   TEXT NOT NULL,
    member_id    TEXT NOT NULL,
    kind         TEXT NOT NULL,
    description  TEXT NOT NULL,
    tool         TEXT,
    args_json    TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (account_id, member_id)   -- one pending confirmation per member
);
"""

_SEED_ROOMS = [
    ("R-501", "Kestrel", "5", 4,  1),
    ("R-502", "Merlin",  "5", 8,  1),
    ("R-503", "Harrier", "5", 2,  0),
    ("R-601", "Osprey",  "6", 12, 1),
    ("R-602", "Kite",    "6", 6,  0),
]


def get_conn(path: str = ":memory:") -> sqlite3.Connection:
    """Open (or create) the SQLite database and apply the schema."""
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def reset_db(conn: sqlite3.Connection) -> None:
    """Drop and recreate all tables — used before each test run."""
    for table in (
        "pending_actions", "memory_events", "memory_facts",
        "tickets", "bookings", "rooms", "members", "accounts",
    ):
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()
    conn.executescript(SCHEMA)
    conn.commit()


def ensure_seeded(path: str | None = None) -> None:
    """Create and seed the persistent DB file if it has no members yet.

    Safe to call on every Streamlit startup — skips seeding if data exists.
    Tests are unaffected because they pass their own :memory: conn to seed().
    """
    conn = get_conn(path or _DB_FILE)
    count = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
    if count == 0:
        seed(conn)


def seed(conn: sqlite3.Connection) -> None:
    """Load synthetic data: one shared account, two members, five rooms."""
    conn.executemany(
        "INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?)",
        [("ACC-100", "Falcon Team", "Bengaluru - Prestige Tech Park", "5", "standard")],
    )
    conn.executemany(
        "INSERT OR REPLACE INTO members VALUES (?,?,?)",
        [("MEM-1", "ACC-100", "Aarav"), ("MEM-2", "ACC-100", "Diya")],
    )
    conn.executemany(
        "INSERT OR REPLACE INTO rooms VALUES (?,?,?,?,?)", _SEED_ROOMS
    )
    conn.commit()
