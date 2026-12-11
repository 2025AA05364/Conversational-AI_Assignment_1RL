"""Regression coverage for the Task 5 cost publication gate."""
import json

import pytest

from scripts.assignment_report import build_report


@pytest.mark.parametrize("compact_status, publish", [("live", True), ("failed", False), (None, False)])
def test_monthly_cost_requires_two_complete_live_variants(compact_status, publish):
    manifest = {
        "event": "manifest", "entry_point": "agent.start_session",
        "cases": 30, "repeats": 1, "turns_per_variant": 60, "plan_sha256": "example",
        "pricing": {"gemini": {"model": "example-model"}}, "sessions_per_month": 1100,
    }
    original = {
        "event": "summary", "agent": "react", "model": "example-model", "provider": "gemini",
        "compact": False, "measurement_status": "live", "execution_errors": 0,
        "turns_completed": 60, "passed": 29, "total": 30, "median_turn_ms": 10,
        "prompt_tokens": 200, "completion_tokens": 20, "monthly_usd": 1.25,
    }
    events = [manifest, original]
    if compact_status is not None:
        events.append({
            **original, "compact": True, "measurement_status": compact_status,
            "monthly_usd": 0.75,
        })
    report = build_report("\n".join(map(json.dumps, events)).encode())
    assert "agent.start_session" in report
    assert ("$1.2500 original, $0.7500 shorter" in report) is publish
    assert ("cost unavailable" in report) is not publish
