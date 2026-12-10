"""
tests/test_restart.py — Pending action persistence tests
Task 3d: Restart recovery
Group 110 | Variant V03 | AIMLCZG521

Verifies that:
  1. A pending confirmation is written to the database when a write
     tool is first called.
  2. A new Agent instance (simulating restart) loads the pending action
     from the database and can continue the confirmation flow.
  3. Confirming after restart executes the write exactly once.
  4. Denying after restart clears the pending action and writes nothing.

Author: Member 2
"""
import pytest
from db.database import get_conn, reset_db, seed
from pending import pending_load, pending_clear
from agent import Agent


@pytest.fixture
def conn():
    c = get_conn(":memory:")
    reset_db(c)
    seed(c)
    return c


# ── pending saved on write request ───────────────────────────────────────────

def test_pending_saved_after_book_request(conn):
    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    p = pending_load(conn, "ACC-100", "MEM-1")
    assert p is not None
    assert p["tool"] == "book_room"


def test_pending_saved_after_cancel_request(conn):
    # First book a room directly so we have something to cancel
    from tools.base import ToolCtx
    from tools.facilities import book_room
    ctx = ToolCtx(conn=conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    r = book_room(ctx, {"room": "Kestrel", "date": "2026-01-15",
                         "start": "10:00", "end": "11:00", "confirm": True})
    bid = r.data["booking_id"]

    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    agent.handle_turn(f"Cancel booking {bid}")
    p = pending_load(conn, "ACC-100", "MEM-1")
    assert p is not None
    assert p["tool"] == "cancel_booking"


def test_pending_saved_after_ticket_request(conn):
    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    agent.handle_turn("Raise a ticket for Kestrel — AC not working")
    p = pending_load(conn, "ACC-100", "MEM-1")
    assert p is not None


# ── restart recovery ──────────────────────────────────────────────────────────

def test_pending_survives_restart_confirm(conn):
    """Agent1 starts a booking; Agent2 (restart) finishes it."""
    agent1 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                   session_date="2026-01-15")
    agent1.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")

    # Simulate restart: new Agent instance on the same DB
    agent2 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                   session_date="2026-01-15")
    assert agent2.pending is not None, "Restarted agent should load pending"

    reply = agent2.handle_turn("Yes, go ahead")
    assert "booked" in reply.lower() or "bk-" in reply.lower()
    # Booking should now be in the database
    row = conn.execute(
        "SELECT COUNT(*) c FROM bookings WHERE status='booked'").fetchone()
    assert row["c"] == 1


def test_pending_survives_restart_deny(conn):
    """Agent1 starts a booking; Agent2 (restart) cancels it."""
    agent1 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                   session_date="2026-01-15")
    agent1.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")

    agent2 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                   session_date="2026-01-15")
    reply = agent2.handle_turn("No, cancel that")
    assert "won't" in reply.lower() or "nothing" in reply.lower() \
        or "no problem" in reply.lower()
    # Nothing should be booked
    row = conn.execute("SELECT COUNT(*) c FROM bookings").fetchone()
    assert row["c"] == 0


# ── cleared after resolution ──────────────────────────────────────────────────

def test_pending_cleared_after_confirm(conn):
    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    agent.handle_turn("Yes")
    p = pending_load(conn, "ACC-100", "MEM-1")
    assert p is None


def test_pending_cleared_after_deny(conn):
    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date="2026-01-15")
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    agent.handle_turn("No")
    p = pending_load(conn, "ACC-100", "MEM-1")
    assert p is None


# ── member isolation ──────────────────────────────────────────────────────────

def test_pending_is_per_member(conn):
    """MEM-1 pending should not affect MEM-2."""
    a1 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
               session_date="2026-01-15")
    a1.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")

    p2 = pending_load(conn, "ACC-100", "MEM-2")
    assert p2 is None
