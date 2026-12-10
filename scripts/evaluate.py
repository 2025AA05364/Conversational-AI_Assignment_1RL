"""
scripts/evaluate.py — Evaluation framework
Task 5: ReAct vs Baseline agent comparison
Group 110 | Variant V03 | AIMLCZG521

Loads the scenario set from tests/test_data/scenarios.json, runs each
scenario through both the ReAct agent and the Baseline agent, and prints
a scored comparison table.

Run from the servicemate directory:
    python scripts/evaluate.py

Author: Member 4
"""
from __future__ import annotations

import json
import os
import sys

# Allow imports from the parent (servicemate) directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import Agent
from baseline import BaselineAgent
from config import ACCOUNT_ID, MEMBER_ID, SCENARIOS_PATH, SESSION_DATE
from db.database import get_conn, reset_db, seed
from logging_util import get_logger, log_scenario, setup_file_logger

_logger = get_logger("evaluate")


# ── helpers ───────────────────────────────────────────────────────────────────

def load_scenarios(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _pass(reply: str, keywords: list[str]) -> bool:
    """Return True if any keyword appears in *reply* (case-insensitive)."""
    low = reply.lower()
    return any(kw.lower() in low for kw in keywords)


def run_scenario(
    agent_class,
    conn,
    scenario: dict,
) -> dict:
    """
    Execute all turns of *scenario* through *agent_class*.
    Returns a result dict: {passed, final_reply, tokens}.
    """
    reset_db(conn)
    seed(conn)
    for sql in scenario.get("seed_sql", []):
        conn.execute(sql)
    conn.commit()
    agent = agent_class(
        conn,
        account_id=ACCOUNT_ID,
        member_id=MEMBER_ID,
        session_date=SESSION_DATE,
    )
    reply = ""
    for turn in scenario["turns"]:
        reply = agent.handle_turn(turn)

    total_tokens = sum(
        c["prompt_tokens"] + c["completion_tokens"]
        for c in agent.call_log
    )
    return {
        "passed":      _pass(reply, scenario["pass_keywords"]),
        "final_reply": reply,
        "tokens":      total_tokens,
    }


# ── evaluation ────────────────────────────────────────────────────────────────

def evaluate_all(scenarios: list[dict], conn) -> list[dict]:
    results = []
    for s in scenarios:
        react_r    = run_scenario(Agent,        conn, s)
        baseline_r = run_scenario(BaselineAgent, conn, s)

        log_scenario(
            _logger,
            scenario_id=s["id"],
            category=s["category"],
            react_pass=react_r["passed"],
            baseline_pass=baseline_r["passed"],
            react_tokens=react_r["tokens"],
            baseline_tokens=baseline_r["tokens"],
        )
        results.append({
            "id":              s["id"],
            "category":        s["category"],
            "description":     s["description"],
            "score_weight":    s.get("score_weight", 1),
            "react_pass":      react_r["passed"],
            "baseline_pass":   baseline_r["passed"],
            "react_tokens":    react_r["tokens"],
            "baseline_tokens": baseline_r["tokens"],
            "react_reply":     react_r["final_reply"],
            "baseline_reply":  baseline_r["final_reply"],
        })
    return results


# ── reporting ─────────────────────────────────────────────────────────────────

def print_report(results: list[dict]) -> None:
    n = len(results)
    total_weight = sum(r["score_weight"] for r in results)
    react_weighted    = sum(r["score_weight"] for r in results if r["react_pass"])
    baseline_weighted = sum(r["score_weight"] for r in results if r["baseline_pass"])
    react_count    = sum(1 for r in results if r["react_pass"])
    baseline_count = sum(1 for r in results if r["baseline_pass"])

    sep = "-" * 76
    print(f"\n{'='*76}")
    print("  ServiceMate — Evaluation Report  |  Group 110  |  Variant V03")
    print(f"{'='*76}")
    print(f"  {'ID':<8} {'Category':<26} {'ReAct':^8} {'Baseline':^10} {'Weight':^6}")
    print(sep)
    for r in results:
        rm = "✓ PASS" if r["react_pass"]    else "✗ FAIL"
        bm = "✓ PASS" if r["baseline_pass"] else "✗ FAIL"
        print(f"  {r['id']:<8} {r['category']:<26} {rm:^8} {bm:^10} {r['score_weight']:^6}")
    print(sep)
    print(f"  Pass count   : ReAct {react_count}/{n}   Baseline {baseline_count}/{n}")
    print(f"  Weighted acc : ReAct {react_weighted/total_weight:.0%}  Baseline {baseline_weighted/total_weight:.0%}")
    avg_react_tok    = sum(r["react_tokens"]    for r in results) // n
    avg_baseline_tok = sum(r["baseline_tokens"] for r in results) // n
    print(f"  Avg tokens   : ReAct {avg_react_tok}   Baseline {avg_baseline_tok}")
    print(f"{'='*76}\n")


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    scenarios = load_scenarios(SCENARIOS_PATH)
    _logger.info("Loaded %d scenarios from %s", len(scenarios), SCENARIOS_PATH)

    conn = get_conn(":memory:")
    reset_db(conn)
    seed(conn)

    _logger.info("Starting evaluation: ReAct vs Baseline on %d scenarios", len(scenarios))
    results = evaluate_all(scenarios, conn)
    print_report(results)
    return results


if __name__ == "__main__":
    main()
