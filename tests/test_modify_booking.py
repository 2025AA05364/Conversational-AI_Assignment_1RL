from tools.facilities import book_room, modify_booking
from tools.base import ToolCtx


def test_modify_booking_time(conn):

    ctx = ToolCtx(
        conn=conn,
        account_id="ACC-100",
        member_id="MEM-1",
        session_date="2026-01-15"
    )

    original = book_room(ctx, {
        "room": "Kite",
        "date": "2026-01-16",
        "start": "14:00",
        "end": "15:00",
        "confirm": True
    })

    assert original.ok

    bid = original.data["booking_id"]

    # Preview only.
    preview = modify_booking(ctx, {
        "booking_id": bid,
        "start": "10:00",
        "end": "10:30",
        "confirm": False
    })

    assert preview.ok
    assert preview.needs_confirmation

    row = conn.execute(
        "SELECT * FROM bookings WHERE booking_id = ?",
        (bid,)
    ).fetchone()

    assert row["start"] == "14:00"
    assert row["end"] == "15:00"

    # Confirm modification.
    result = modify_booking(ctx, {
        "booking_id": bid,
        "start": "10:00",
        "end": "10:30",
        "confirm": True
    })

    assert result.ok
    assert result.data["booking_id"] == bid

    row = conn.execute(
        "SELECT * FROM bookings WHERE booking_id = ?",
        (bid,)
    ).fetchone()

    assert row["start"] == "10:00"
    assert row["end"] == "10:30"

    # No duplicate booking.
    count = conn.execute(
        "SELECT COUNT(*) FROM bookings WHERE booking_id = ?",
        (bid,)
    ).fetchone()[0]

    assert count == 1
