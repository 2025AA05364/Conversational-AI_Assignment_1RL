"""
tools/facilities.py — Office Facilities Tools
Task 1: Six domain tools for the facilities desk
Group 110 | Variant V03 | AIMLCZG521

READ tools  (no confirmation required):
  check_room_availability  — find free rooms in a time window
  list_my_bookings         — show the caller's active bookings
  get_room_info            — floor, capacity, VC details for a room

WRITE tools (confirmation gate — returns needs_confirmation=True first):
  book_room                — reserve a named room
  cancel_booking           — cancel a booking (member-scoped)
  raise_maintenance_ticket — log a facilities issue

Write tools use idem_key to prevent duplicate database writes if the
user confirms the same action twice.

Author: Member 2
"""
from __future__ import annotations

import uuid
from typing import Any

from .base import ToolCtx, ToolError, ToolResult, _fmt_time, _idem, _now, _overlaps, _vdate, _vtime


# ── read tools ────────────────────────────────────────────────────────────────

def check_room_availability(ctx: ToolCtx, args: dict) -> ToolResult:
    """Return rooms free in the requested window, filtered by capacity/floor/VC."""
    date  = _vdate(args.get("date", ""))
    start = _vtime(args.get("start", ""), "start")
    end   = _vtime(args.get("end",   ""), "end")
    if start >= end:
        raise ToolError("start must be before end")
    cap   = int(args.get("capacity") or 1)
    floor = args.get("floor")
    vc    = bool(args.get("needs_vc", False))

    q, p = "SELECT * FROM rooms WHERE capacity >= ?", [cap]
    if floor:
        q += " AND floor = ?";   p.append(str(floor))
    if vc:
        q += " AND has_vc = 1"
    rooms = ctx.conn.execute(q, p).fetchall()
    free  = [dict(r) for r in rooms
             if not _overlaps(ctx.conn, r["room_id"], date, start, end)]
    if not free:
        return ToolResult(
            ok=True,
            message=f"No rooms free on {date} {_fmt_time(start)}–{_fmt_time(end)} for your criteria.",
            data=[],
        )
    names = ", ".join(
        f"{r['name']} (capacity {r['capacity']}, fl {r['floor']})" for r in free
    )
    return ToolResult(ok=True, message=f"{len(free)} room(s) free: {names}", data=free)


def list_my_bookings(ctx: ToolCtx, _args: dict) -> ToolResult:
    """List the caller's active (non-cancelled) bookings."""
    rows = ctx.conn.execute(
        "SELECT b.*, r.name AS room_name "
        "FROM bookings b JOIN rooms r ON r.room_id = b.room_id "
        "WHERE b.member_id = ? AND b.status = 'booked' "
        "ORDER BY b.date, b.start",
        (ctx.member_id,),
    ).fetchall()
    data = [dict(r) for r in rows]
    if not data:
        return ToolResult(ok=True, message="You have no active bookings.", data=[])
    desc = "\n".join(
        f"- {r['booking_id']}: {r['room_name']} {r['date']} {_fmt_time(r['start'])}–{_fmt_time(r['end'])}"
        for r in data
    )
    return ToolResult(ok=True, message=f"Your bookings:\n{desc}", data=data)


def get_room_info(ctx: ToolCtx, args: dict) -> ToolResult:
    """Return floor, capacity, and VC details for a named room."""
    name = (args.get("room") or "").strip()
    if not name:
        raise ToolError("room name required")
    row = ctx.conn.execute(
        "SELECT * FROM rooms WHERE lower(name) = lower(?)", (name,)
    ).fetchone()
    if not row:
        return ToolResult(ok=False, message=f"No room named {name!r}.")
    r = dict(row)
    return ToolResult(
        ok=True,
        message=(
            f"{r['name']}: floor {r['floor']}, cap {r['capacity']}, "
            f"VC={'yes' if r['has_vc'] else 'no'}"
        ),
        data=r,
    )


# ── write tools ───────────────────────────────────────────────────────────────

def book_room(ctx: ToolCtx, args: dict) -> ToolResult:
    """Book a named room; first call returns a confirmation request."""
    room_name = (args.get("room") or "").strip()
    date  = _vdate(args.get("date", ""))
    start = _vtime(args.get("start", ""), "start")
    end   = _vtime(args.get("end",   ""), "end")
    if start >= end:
        raise ToolError("start must be before end")
    if date < ctx.session_date:
        raise ToolError(f"Cannot book a past date. Today is {ctx.session_date}.")
    if not room_name:
        raise ToolError("room name required")
    room = ctx.conn.execute(
        "SELECT * FROM rooms WHERE lower(name) = lower(?)", (room_name,)
    ).fetchone()
    if room is None:
        raise ToolError(f"no room named {room_name!r}")

    preview = f"Book {room['name']} on {date} {_fmt_time(start)}–{_fmt_time(end)} for you."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)

    key = _idem(ctx.member_id, "book", room["room_id"], date, start, end)
    ex  = ctx.conn.execute(
        "SELECT booking_id, status FROM bookings WHERE idem_key = ?", (key,)
    ).fetchone()
    if ex and ex["status"] == "booked":
        return ToolResult(
            ok=True,
            message=f"Already booked ({ex['booking_id']}).",
            data={"booking_id": ex["booking_id"], "duplicate": True},
        )
    if _overlaps(ctx.conn, room["room_id"], date, start, end):
        return ToolResult(
            ok=False,
            message=f"{room['name']} is no longer free for {date} {_fmt_time(start)}–{_fmt_time(end)}.",
        )
    bid = "BK-" + uuid.uuid4().hex[:8]
    ctx.conn.execute(
        "INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?)",
        (bid, ctx.account_id, ctx.member_id, room["room_id"],
         date, start, end, "booked", _now(), key),
    )
    ctx.conn.execute(
        "INSERT INTO memory_events VALUES (NULL,?,?,?,?,?)",
        (ctx.account_id, ctx.member_id, date, "booking",
         f"Booked {room['name']} {start}–{end}"),
    )
    ctx.conn.commit()
    return ToolResult(
        ok=True,
        message=f"Booked {room['name']} on {date} {_fmt_time(start)}–{_fmt_time(end)}. Ref {bid}.",
        data={"booking_id": bid},
    )


def cancel_booking(ctx: ToolCtx, args: dict) -> ToolResult:
    """Cancel a booking; enforces member ownership."""
    bid = (args.get("booking_id") or "").strip()
    if not bid:
        raise ToolError("booking_id required")
    row = ctx.conn.execute(
        "SELECT * FROM bookings WHERE booking_id = ? COLLATE NOCASE", (bid,)
    ).fetchone()
    if row is None:
        raise ToolError(f"no booking {bid!r}")
    if row["member_id"] != ctx.member_id:
        return ToolResult(ok=False, message=f"Booking {bid} is not yours.")
    if row["status"] != "booked":
        return ToolResult(ok=True, message=f"Booking {bid} is already {row['status']}.")

    preview = f"Cancel booking {bid}."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)
    ctx.conn.execute(
        "UPDATE bookings SET status = 'cancelled' WHERE booking_id = ?",
        (row["booking_id"],),
    )
    ctx.conn.commit()
    return ToolResult(ok=True, message=f"Cancelled booking {bid}.",
                      data={"booking_id": bid})


def raise_maintenance_ticket(ctx: ToolCtx, args: dict) -> ToolResult:
    """Log a facilities issue; idempotent per (member, location, description, day)."""
    location    = (args.get("location") or "").strip()
    description = (args.get("description") or "").strip()
    if not location:
        raise ToolError("location required")
    if len(description) < 3:
        raise ToolError("please describe the issue (at least 3 chars)")

    preview = f"Raise ticket for {location}: {description!r}."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)

    key = _idem(ctx.member_id, "ticket", location, description, ctx.session_date)
    ex  = ctx.conn.execute(
        "SELECT ticket_id FROM tickets WHERE idem_key = ?", (key,)
    ).fetchone()
    if ex:
        return ToolResult(
            ok=True,
            message=f"Ticket already open ({ex['ticket_id']}).",
            data={"ticket_id": ex["ticket_id"], "duplicate": True},
        )
    tid = "TK-" + uuid.uuid4().hex[:8]
    ctx.conn.execute(
        "INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)",
        (tid, ctx.account_id, ctx.member_id, location,
         description, "open", _now(), key),
    )
    ctx.conn.execute(
        "INSERT INTO memory_events VALUES (NULL,?,?,?,?,?)",
        (ctx.account_id, ctx.member_id, ctx.session_date, "ticket",
         f"Raised ticket for {location}"),
    )
    ctx.conn.commit()
    return ToolResult(
        ok=True,
        message=f"Raised ticket {tid} for {location}.",
        data={"ticket_id": tid},
    )


# ── registry ──────────────────────────────────────────────────────────────────

TOOLS: dict[str, Any] = {
    "check_room_availability":  check_room_availability,
    "list_my_bookings":         list_my_bookings,
    "get_room_info":            get_room_info,
    "book_room":                book_room,
    "cancel_booking":           cancel_booking,
    "raise_maintenance_ticket": raise_maintenance_ticket,
}
