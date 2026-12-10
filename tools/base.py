"""
tools/base.py — Tool Definitions and Execution Infrastructure
Task 1: Shared types and validators for all domain tools
Group 110 | Variant V03 | AIMLCZG521

Provides:
  ToolError   — raised for bad user input; agent surfaces the message
  ToolCtx     — execution context injected into every tool call
  ToolResult  — structured return value; needs_confirmation gate for writes
  Validators  — _vdate, _vtime, _overlaps, _idem, _now

Author: Member 2
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


# ── types ─────────────────────────────────────────────────────────────────────

class ToolError(Exception):
    """Bad input the agent should report to the user (not a system error)."""


@dataclass
class ToolCtx:
    """Execution context passed to every tool call."""
    conn:         Any
    account_id:   str
    member_id:    str
    session_date: str


@dataclass
class ToolResult:
    """Structured return value from a tool call."""
    ok:                   bool
    message:              str
    data:                 Any  = None
    needs_confirmation:   bool = False
    confirmation_preview: str  = ""


# ── validators ────────────────────────────────────────────────────────────────

def _vdate(d: str) -> str:
    if not d or not _DATE_RE.match(d):
        raise ToolError(f"date must be YYYY-MM-DD, got {d!r}")
    try:
        datetime.strptime(d, "%Y-%m-%d")
    except ValueError:
        raise ToolError(f"{d!r} is not a real date")
    return d


def _vtime(t: str, label: str) -> str:
    if not t or not _TIME_RE.match(t):
        raise ToolError(f"{label} must be HH:MM 24h, got {t!r}")
    hh, mm = int(t[:2]), int(t[3:])
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ToolError(f"{label} is not a valid time: {t!r}")
    return t


def _overlaps(conn, room_id: str, date: str, start: str, end: str) -> bool:
    """Return True if any active booking overlaps the given window."""
    row = conn.execute(
        "SELECT COUNT(*) c FROM bookings "
        "WHERE room_id=? AND date=? AND status='booked' "
        "AND NOT (end <= ? OR start >= ?)",
        (room_id, date, start, end),
    ).fetchone()
    return row["c"] > 0


def _idem(*parts) -> str:
    """Build an idempotency key from arbitrary parts."""
    return ":".join(str(p) for p in parts)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _fmt_time(t: str) -> str:
    """Convert HH:MM (24h) to 12h AM/PM for display, e.g. '14:00' → '2:00 PM'."""
    try:
        h, m = int(t[:2]), int(t[3:])
        suffix = "AM" if h < 12 else "PM"
        return f"{h % 12 or 12}:{m:02d} {suffix}"
    except Exception:
        return t
