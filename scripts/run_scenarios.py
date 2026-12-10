"""
scripts/run_scenarios.py — Test scenario execution
Task 5: Verbose scenario runner showing full conversation traces
Group 110 | Variant V03 | AIMLCZG521

Usage:
    python scripts/run_scenarios.py                 # run all scenarios
    python scripts/run_scenarios.py S-003 S-010     # run specific ones

Author: Member 4
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import Agent
from config import ACCOUNT_ID, MEMBER_ID, SCENARIOS_PATH, SESSION_DATE
from db.database import get_conn, reset_db, seed
from logging_util import get_logger

_logger = get_logger("run_scenarios")


def _pass(reply: str, keywords: list[str]) -> bool:
    low = reply.lower()
    return any(kw.lower() in low for kw in keywords)


def run_and_print(scenario: dict, conn) -> bool:
    """Run *scenario* verbosely; return True if passed."""
    reset_db(conn)
    seed(conn)
    agent = Agent(conn, account_id=ACCOUNT_ID, member_id=MEMBER_ID, session_date=SESSION_DATE)

    print(f"\n{'─'*70}")
    print(f"  {scenario['id']}  │  {scenario['category']}")
    print(f"  {scenario['description']}")
    print(f"{'─'*70}")

    final_reply = ""
    for i, turn in enumerate(scenario["turns"], 1):
        print(f"\n  [Turn {i}] User: {turn}")
        reply = agent.handle_turn(turn)
        final_reply = reply
        tokens = sum(c["prompt_tokens"] + c["completion_tokens"] for c in agent.call_log)
        print(f"           Agent: {reply[:120]}")
        print(f"           tokens-so-far: {tokens}")

    passed = _pass(final_reply, scenario["pass_keywords"])
    mark = "✓ PASS" if passed else "✗ FAIL"
    print(f"\n  Result: {mark}  (keywords checked: {scenario['pass_keywords'][:3]})")
    return passed


def main(filter_ids: list[str] | None = None) -> None:
    with open(SCENARIOS_PATH, encoding="utf-8") as f:
        scenarios = json.load(f)

    if filter_ids:
        scenarios = [s for s in scenarios if s["id"] in filter_ids]

    conn = get_conn(":memory:")
    passed_count = 0
    for s in scenarios:
        if run_and_print(s, conn):
            passed_count += 1

    print(f"\n{'='*70}")
    print(f"  Scenarios run: {len(scenarios)}   Passed: {passed_count}   Failed: {len(scenarios) - passed_count}")
    print(f"{'='*70}\n")
    _logger.info("run_scenarios finished: %d/%d passed", passed_count, len(scenarios))


if __name__ == "__main__":
    ids = sys.argv[1:] or None
    main(filter_ids=ids)
