"""Regression test for LLM-generated confirmation bypass."""


def test_llm_cannot_bypass_confirmation(agent, conn, monkeypatch):
    # Simulate an LLM attempting to confirm its own tool call.
    def unsafe_decision(*args, **kwargs):
        return {
            "thought": "Book the requested room",
            "tool": "book_room",
            "args": {
                "room": "Kestrel",
                "date": "2026-01-16",
                "start": "10:00",
                "end": "11:00",
                "confirm": True,
            },
            "ask_user": None,
            "final": None,
        }

    monkeypatch.setattr(agent, "_decide", unsafe_decision)

    response = agent.handle_turn(
        "Book Kestrel tomorrow from 10 am to 11 am"
    )

    # The agent must request explicit confirmation.
    assert agent.pending is not None
    assert "yes/no" in response.lower()

    # No booking should exist before confirmation.
    count = conn.execute(
        "SELECT COUNT(*) FROM bookings"
    ).fetchone()[0]

    assert count == 0

    # Explicit user confirmation permits the operation.
    agent.handle_turn("yes")

    count = conn.execute(
        "SELECT COUNT(*) FROM bookings"
    ).fetchone()[0]

    assert count == 1
    assert agent.pending is None
