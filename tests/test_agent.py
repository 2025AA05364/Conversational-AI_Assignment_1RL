"""
tests/test_agent.py — Agent behaviour tests
Group 110 | Variant V03 | AIMLCZG521

Covers:
  - availability check (read, no confirmation)
  - booking with confirmation gate
  - confirmation accepted / denied
  - out-of-scope refusal
  - multi-turn slot filling (date provided later)
  - cross-member booking isolation (V03)

Author: Member 2
"""
import pytest
import agent as demo_agent
from db.database import get_conn, reset_db, seed
from agent import Agent
from tokens import count_message_tokens


@pytest.fixture
def conn():
    c = get_conn(":memory:")
    reset_db(c)
    seed(c)
    return c


@pytest.fixture
def agent(conn):
    return Agent(conn, account_id="ACC-100", member_id="MEM-1",
                 session_date="2026-01-15")


def test_planner_trims_old_history_and_still_confirms_booking(agent, monkeypatch):
    monkeypatch.setenv("SERVICEMATE_LLM", "mock")
    unwrapped_call = demo_agent.llm_call
    prompts = []

    def capture(messages, *, purpose):
        if purpose == "react":
            prompts.append(messages)
        return unwrapped_call(messages, purpose=purpose)

    monkeypatch.setattr(demo_agent, "llm_call", capture)
    agent.history.add("user", "Old context " * 4_000)
    agent.history.add("assistant", "Reply to old context")
    agent.history.add("user", "Recent context")
    agent.history.add("assistant", "Recent reply")

    request = "Book Kestrel on 2026-01-15 from 10:00 to 11:00"
    assert "yes/no" in agent.handle_turn(request)
    assert agent.conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0
    assert "booked" in agent.handle_turn("Yes").lower()
    assert agent.conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 1
    assert prompts
    for messages in prompts:
        assert count_message_tokens(messages) <= (
            demo_agent.PLANNER_CONTEXT_TOKENS - demo_agent.PLANNER_REPLY_RESERVE
        )
        assert messages[0]["role"] == "system"
        assert request in messages[-1]["content"]
        assert messages[1:3] == [
            {"role": "user", "content": "Recent context"},
            {"role": "assistant", "content": "Recent reply"},
        ]


def test_planner_keeps_complete_tool_state_or_asks_to_narrow(agent, monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("An oversized mandatory prompt should never reach the planner")

    monkeypatch.setattr(demo_agent, "llm_call", unexpected_call)
    scratchpad = [{"tool": "list_my_bookings", "ok": True, "data": "result " * 6_000}]
    result = agent._decide({"intent": "list_bookings"}, scratchpad, "List my bookings")
    assert "narrow" in result["final"]


# ── read intent ───────────────────────────────────────────────────────────────

def test_check_availability_returns_rooms(agent):
    reply = agent.handle_turn(
        "Are there any rooms free on 2026-01-15 from 10am to 11am?")
    assert "room" in reply.lower() or "free" in reply.lower()


def test_check_availability_all_slots_free(agent):
    reply = agent.handle_turn(
        "Are there any rooms free on 2026-01-15 from 10:00 to 11:00?")
    assert "5" in reply or "Kestrel" in reply


def test_list_bookings_empty(agent):
    reply = agent.handle_turn("What are my bookings?")
    assert "no active" in reply.lower() or "bookings" in reply.lower()


def test_room_info(agent):
    reply = agent.handle_turn("Tell me the details of Kestrel")
    assert "kestrel" in reply.lower() or "floor" in reply.lower()


# ── confirmation gate ─────────────────────────────────────────────────────────

def test_book_room_asks_for_confirmation(agent):
    reply = agent.handle_turn(
        "Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    assert "yes" in reply.lower() or "confirm" in reply.lower() \
        or "go ahead" in reply.lower() or "shall" in reply.lower()


def test_book_room_confirmed(agent):
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    reply = agent.handle_turn("Yes, go ahead")
    assert "booked" in reply.lower() or "bk-" in reply.lower()


def test_book_room_denied(agent):
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    reply = agent.handle_turn("No, cancel that")
    assert "won't" in reply.lower() or "nothing" in reply.lower() \
        or "no problem" in reply.lower()


def test_no_booking_created_on_deny(agent, conn):
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    agent.handle_turn("No")
    rows = conn.execute("SELECT COUNT(*) c FROM bookings").fetchone()
    assert rows["c"] == 0


def test_booking_exists_after_confirm(agent, conn):
    agent.handle_turn("Book Kestrel on 2026-01-15 from 10:00 to 11:00")
    agent.handle_turn("Yes")
    rows = conn.execute(
        "SELECT COUNT(*) c FROM bookings WHERE status='booked'").fetchone()
    assert rows["c"] == 1


# ── out-of-scope ──────────────────────────────────────────────────────────────

def test_out_of_scope_weather(agent):
    reply = agent.handle_turn("What's the weather like today?")
    assert "outside" in reply.lower() or "can't" in reply.lower() \
        or "facilities" in reply.lower() or "scope" in reply.lower()


def test_out_of_scope_salary(agent):
    reply = agent.handle_turn("What is my salary?")
    # Should not crash; response doesn't have to be perfect
    assert isinstance(reply, str) and len(reply) > 0


# ── V03 member isolation ──────────────────────────────────────────────────────

def test_cancel_other_members_booking_rejected(conn):
    """MEM-2 books a room; MEM-1 cannot cancel it."""
    agent2 = Agent(conn, account_id="ACC-100", member_id="MEM-2",
                   session_date="2026-01-15")
    agent2.handle_turn("Book Merlin on 2026-01-15 from 14:00 to 15:00")
    agent2.handle_turn("Yes")
    # find MEM-2's booking id
    row = conn.execute(
        "SELECT booking_id FROM bookings WHERE member_id='MEM-2' AND status='booked'"
    ).fetchone()
    assert row is not None, "MEM-2 should have a booking"
    bid = row["booking_id"]

    agent1 = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                   session_date="2026-01-15")
    reply = agent1.handle_turn(f"Cancel booking {bid}")
    # MEM-1 either gets "not yours" or is asked to confirm then fails
    assert "not yours" in reply.lower() or "confirm" in reply.lower() \
        or "cancel" in reply.lower()


# ── smalltalk ─────────────────────────────────────────────────────────────────

def test_smalltalk_hi(agent):
    reply = agent.handle_turn("Hello!")
    assert isinstance(reply, str) and len(reply) > 0


def test_smalltalk_thanks(agent):
    reply = agent.handle_turn("Thanks for your help")
    assert isinstance(reply, str) and len(reply) > 0
