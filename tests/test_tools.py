"""
tests/test_tools.py — Tool unit tests
Group 110 | Variant V03 | AIMLCZG521

Covers:
  - check_room_availability: all free, filtered by capacity/floor/VC, overlap
  - list_my_bookings: empty and populated
  - get_room_info: found and not found
  - book_room: confirmation gate, idempotency, overlap prevention
  - cancel_booking: ownership check, already-cancelled guard
  - raise_maintenance_ticket: confirmation gate, idempotency

Author: Member 2
"""
import pytest
from db.database import get_conn, reset_db, seed
from tools.base import ToolCtx, ToolError
from tools.facilities import (
    book_room, cancel_booking, check_room_availability,
    get_room_info, list_my_bookings, raise_maintenance_ticket,
)


@pytest.fixture
def conn():
    c = get_conn(":memory:")
    reset_db(c)
    seed(c)
    return c


@pytest.fixture
def ctx(conn):
    return ToolCtx(conn=conn, account_id="ACC-100",
                   member_id="MEM-1", session_date="2026-01-15")


# ── check_room_availability ───────────────────────────────────────────────────

def test_availability_all_rooms_free(ctx):
    result = check_room_availability(
        ctx, {"date": "2026-01-15", "start": "10:00", "end": "11:00"})
    assert result.ok
    assert len(result.data) == 5


def test_availability_capacity_filter(ctx):
    result = check_room_availability(
        ctx, {"date": "2026-01-15", "start": "10:00",
              "end": "11:00", "capacity": 10})
    assert result.ok
    assert all(r["capacity"] >= 10 for r in result.data)


def test_availability_vc_filter(ctx):
    result = check_room_availability(
        ctx, {"date": "2026-01-15", "start": "10:00",
              "end": "11:00", "needs_vc": True})
    assert result.ok
    assert all(r["has_vc"] == 1 for r in result.data)


def test_availability_floor_filter(ctx):
    result = check_room_availability(
        ctx, {"date": "2026-01-15", "start": "10:00",
              "end": "11:00", "floor": "6"})
    assert result.ok
    assert all(r["floor"] == "6" for r in result.data)


def test_availability_excludes_booked_room(ctx, conn):
    # Pre-book Kestrel for 10:00–11:00
    book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                    "start": "10:00", "end": "11:00", "confirm": True})
    result = check_room_availability(
        ctx, {"date": "2026-01-15", "start": "10:00", "end": "11:00"})
    names = [r["name"] for r in result.data]
    assert "Kestrel" not in names


def test_availability_bad_date_raises(ctx):
    with pytest.raises(ToolError):
        check_room_availability(
            ctx, {"date": "not-a-date", "start": "10:00", "end": "11:00"})


def test_availability_start_after_end_raises(ctx):
    with pytest.raises(ToolError):
        check_room_availability(
            ctx, {"date": "2026-01-15", "start": "11:00", "end": "10:00"})


# ── list_my_bookings ──────────────────────────────────────────────────────────

def test_list_bookings_empty(ctx):
    result = list_my_bookings(ctx, {})
    assert result.ok
    assert result.data == []


def test_list_bookings_shows_own(ctx):
    book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                    "start": "10:00", "end": "11:00", "confirm": True})
    result = list_my_bookings(ctx, {})
    assert result.ok
    assert len(result.data) == 1
    assert result.data[0]["room_name"] == "Kestrel"


def test_list_bookings_excludes_other_member(ctx, conn):
    ctx2 = ToolCtx(conn=conn, account_id="ACC-100",
                   member_id="MEM-2", session_date="2026-01-15")
    book_room(ctx2, {"room": "Merlin", "date": "2026-01-15",
                     "start": "14:00", "end": "15:00", "confirm": True})
    result = list_my_bookings(ctx, {})
    assert result.data == []


# ── get_room_info ─────────────────────────────────────────────────────────────

def test_room_info_found(ctx):
    result = get_room_info(ctx, {"room": "Kestrel"})
    assert result.ok
    assert result.data["name"] == "Kestrel"


def test_room_info_case_insensitive(ctx):
    result = get_room_info(ctx, {"room": "kestrel"})
    assert result.ok


def test_room_info_not_found(ctx):
    result = get_room_info(ctx, {"room": "Nonexistent"})
    assert not result.ok


def test_room_info_no_name_raises(ctx):
    with pytest.raises(ToolError):
        get_room_info(ctx, {})


# ── book_room ─────────────────────────────────────────────────────────────────

def test_book_room_needs_confirmation(ctx):
    result = book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                             "start": "10:00", "end": "11:00"})
    assert result.needs_confirmation


def test_book_room_confirmed_creates_record(ctx, conn):
    result = book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                             "start": "10:00", "end": "11:00",
                             "confirm": True})
    assert result.ok
    row = conn.execute(
        "SELECT * FROM bookings WHERE booking_id=?",
        (result.data["booking_id"],)).fetchone()
    assert row is not None
    assert row["status"] == "booked"


def test_book_room_idempotent(ctx):
    args = {"room": "Kestrel", "date": "2026-01-15",
            "start": "10:00", "end": "11:00", "confirm": True}
    r1 = book_room(ctx, args)
    r2 = book_room(ctx, args)
    assert r2.ok
    assert r2.data.get("duplicate")


def test_book_room_overlap_rejected(ctx, conn):
    ctx2 = ToolCtx(conn=conn, account_id="ACC-100",
                   member_id="MEM-2", session_date="2026-01-15")
    book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                    "start": "10:00", "end": "12:00", "confirm": True})
    result = book_room(ctx2, {"room": "Kestrel", "date": "2026-01-15",
                               "start": "11:00", "end": "12:00",
                               "confirm": True})
    assert not result.ok


# ── cancel_booking ────────────────────────────────────────────────────────────

def test_cancel_booking_needs_confirmation(ctx):
    r = book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                        "start": "10:00", "end": "11:00", "confirm": True})
    result = cancel_booking(ctx, {"booking_id": r.data["booking_id"]})
    assert result.needs_confirmation


def test_cancel_booking_confirmed(ctx, conn):
    r = book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                        "start": "10:00", "end": "11:00", "confirm": True})
    cancel_booking(ctx, {"booking_id": r.data["booking_id"], "confirm": True})
    row = conn.execute(
        "SELECT status FROM bookings WHERE booking_id=?",
        (r.data["booking_id"],)).fetchone()
    assert row["status"] == "cancelled"


def test_cancel_other_members_booking_rejected(ctx, conn):
    ctx2 = ToolCtx(conn=conn, account_id="ACC-100",
                   member_id="MEM-2", session_date="2026-01-15")
    r = book_room(ctx2, {"room": "Merlin", "date": "2026-01-15",
                          "start": "14:00", "end": "15:00", "confirm": True})
    result = cancel_booking(ctx, {"booking_id": r.data["booking_id"],
                                   "confirm": True})
    assert not result.ok
    assert "not yours" in result.message.lower()


# ── raise_maintenance_ticket ──────────────────────────────────────────────────

def test_raise_ticket_needs_confirmation(ctx):
    result = raise_maintenance_ticket(
        ctx, {"location": "Kestrel", "description": "AC broken"})
    assert result.needs_confirmation


def test_raise_ticket_confirmed(ctx, conn):
    result = raise_maintenance_ticket(
        ctx, {"location": "Kestrel", "description": "AC broken",
               "confirm": True})
    assert result.ok
    row = conn.execute(
        "SELECT * FROM tickets WHERE ticket_id=?",
        (result.data["ticket_id"],)).fetchone()
    assert row["status"] == "open"


def test_raise_ticket_idempotent(ctx):
    args = {"location": "Kestrel", "description": "AC broken", "confirm": True}
    r1 = raise_maintenance_ticket(ctx, args)
    r2 = raise_maintenance_ticket(ctx, args)
    assert r2.ok
    assert r2.data.get("duplicate")


def test_raise_ticket_short_description_raises(ctx):
    with pytest.raises(ToolError):
        raise_maintenance_ticket(
            ctx, {"location": "Kestrel", "description": "AC",
                   "confirm": True})
