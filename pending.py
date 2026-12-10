"""
pending.py — Pending Action Management
Task 3c/3d: Confirmation gate + restart recovery
Group 110 | Variant V03 | AIMLCZG521

Write tools (book_room, cancel_booking, raise_maintenance_ticket) must not
execute until the user explicitly confirms.  The pending action is persisted
to the pending_actions table so it survives a program restart.

One pending action per (account_id, member_id) pair at any time.

Author: Member 2
"""
from __future__ import annotations

import json
from datetime import UTC, datetime


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def pending_save(conn, account_id: str, member_id: str, p: dict) -> None:
    """Persist a pending action to the database."""
    conn.execute(
        "INSERT OR REPLACE INTO pending_actions VALUES (?,?,?,?,?,?,?,?)",
        (
            account_id,
            member_id,
            p["kind"],
            p["description"],
            p.get("tool"),
            json.dumps(p.get("args", {})),
            json.dumps(p.get("payload", {})),
            _now(),
        ),
    )
    conn.commit()


def pending_load(conn, account_id: str, member_id: str) -> dict | None:
    """Load a pending action from the database; None if none exists or is stale (>24 h)."""
    row = conn.execute(
        "SELECT * FROM pending_actions WHERE account_id=? AND member_id=?",
        (account_id, member_id),
    ).fetchone()
    if row is None:
        return None
    # Discard pendings older than 24 hours — stale confirmations confuse fresh sessions.
    try:
        age_hours = (datetime.now(UTC) - datetime.fromisoformat(row["created_at"])).total_seconds() / 3600
        if age_hours > 24:
            conn.execute(
                "DELETE FROM pending_actions WHERE account_id=? AND member_id=?",
                (account_id, member_id),
            )
            conn.commit()
            return None
    except Exception:
        pass
    return {
        "kind":        row["kind"],
        "description": row["description"],
        "tool":        row["tool"],
        "args":        json.loads(row["args_json"]),
        "payload":     json.loads(row["payload_json"]),
    }


def pending_clear(conn, account_id: str, member_id: str) -> None:
    """Remove any pending action for this member."""
    conn.execute(
        "DELETE FROM pending_actions WHERE account_id=? AND member_id=?",
        (account_id, member_id),
    )
    conn.commit()
