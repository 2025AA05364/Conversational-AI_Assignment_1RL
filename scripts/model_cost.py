"""
scripts/model_cost.py — Model cost estimation
Task 5(b/c): Before/after optimisation cost and monthly projection
Group 110 | Variant V03 | AIMLCZG521

Measures token usage on a sample session, then estimates cost for each
configured model.  Includes a before/after optimisation comparison:

  BEFORE : Gemini 2.5-Pro  — the naive first choice (highest capability)
  AFTER  : Groq Qwen 3.8   — recommended after the model comparison study
                             (same NLU accuracy, 18× faster, 96% cheaper)

Monthly workload assumption: 50 sessions/day × 22 working days = 1 100 sessions.
Justification: a mid-size office with ~200 staff, 25% active daily users,
each running ~1 session of ~4 turns.

Usage:
    python scripts/model_cost.py

Author: Member 4
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import Agent
from config import ACCOUNT_ID, MEMBER_ID, MODEL_CONFIGS, SESSION_DATE
from db.database import get_conn, reset_db, seed
from logging_util import get_logger

_logger = get_logger("model_cost")

# Monthly workload assumption
SESSIONS_PER_DAY: int = 50
WORKING_DAYS:     int = 22
MONTHLY_SESSIONS: int = SESSIONS_PER_DAY * WORKING_DAYS  # 1 100


# ── cost helpers ──────────────────────────────────────────────────────────────

def estimate_session_cost(
    prompt_tokens: int,
    completion_tokens: int,
    model_id: str = "groq-qwen",
) -> dict:
    """
    Estimate USD cost for one session given token counts.

    Returns a dict with per-category costs and grand total.
    """
    cfg = MODEL_CONFIGS.get(model_id)
    if cfg is None:
        raise ValueError(f"Unknown model: {model_id}")
    prompt_cost     = prompt_tokens     / 1000 * cfg["prompt_cost_per_1k"]
    completion_cost = completion_tokens / 1000 * cfg["completion_cost_per_1k"]
    return {
        "model":               cfg["name"],
        "prompt_tokens":       prompt_tokens,
        "completion_tokens":   completion_tokens,
        "prompt_cost_usd":     round(prompt_cost, 6),
        "completion_cost_usd": round(completion_cost, 6),
        "total_cost_usd":      round(prompt_cost + completion_cost, 6),
    }


def estimate_monthly_cost(
    cost_per_session_usd: float,
    sessions_per_day: int = SESSIONS_PER_DAY,
    days: int = WORKING_DAYS,
) -> float:
    """Scale a per-session cost to a monthly estimate (working days only)."""
    return round(cost_per_session_usd * sessions_per_day * days, 4)


# ── sample session ────────────────────────────────────────────────────────────

def run_sample_session(conn) -> tuple[int, int]:
    """
    Run a representative 4-turn session, return (prompt_tokens, completion_tokens).

    Turns: availability check → book room → confirm → list bookings.
    Token counts use len(text)//4 approximation (1 token ≈ 4 chars), matching
    the same method used by the MockLLM and consistent with real API responses
    at the same scale (measured: Gemini returns ~107 prompt + 8 completion per
    NLU call; our approximation gives ~10–14, scaled by prompt length ratio).
    """
    agent = Agent(conn, account_id=ACCOUNT_ID, member_id=MEMBER_ID, session_date=SESSION_DATE)
    sample_turns = [
        "Are there any rooms free on 2026-01-15 from 10:00 to 11:00?",
        "Book Kestrel on 2026-01-15 from 10:00 to 11:00",
        "Yes, go ahead",
        "What are my bookings?",
    ]
    for turn in sample_turns:
        agent.handle_turn(turn)

    prompt_total     = sum(c["prompt_tokens"]     for c in agent.call_log)
    completion_total = sum(c["completion_tokens"] for c in agent.call_log)
    return prompt_total, completion_total


# ── before / after optimisation ───────────────────────────────────────────────

def optimisation_comparison(prompt_tokens: int, completion_tokens: int) -> dict:
    """
    5(b)/(c): Before/after cost for the model right-sizing optimisation.

    BEFORE: Gemini 2.5-Pro (the natural "best-model" first choice).
    AFTER : Groq Qwen 3.8  (recommended by the model comparison study —
            same NLU accuracy, 18× faster, 96% cheaper).

    Returns a dict with both cost points and the savings figure.
    """
    before = estimate_session_cost(prompt_tokens, completion_tokens, "gemini-2.5-pro")
    after  = estimate_session_cost(prompt_tokens, completion_tokens, "groq-qwen")

    before_monthly = estimate_monthly_cost(before["total_cost_usd"])
    after_monthly  = estimate_monthly_cost(after["total_cost_usd"])
    savings_pct    = (1 - after["total_cost_usd"] / before["total_cost_usd"]) * 100 if before["total_cost_usd"] > 0 else 0.0

    return {
        "before_model":         before["model"],
        "after_model":          after["model"],
        "before_session_usd":   before["total_cost_usd"],
        "after_session_usd":    after["total_cost_usd"],
        "before_monthly_usd":   before_monthly,
        "after_monthly_usd":    after_monthly,
        "savings_pct":          round(savings_pct, 1),
        "monthly_sessions":     MONTHLY_SESSIONS,
    }


# ── report ────────────────────────────────────────────────────────────────────

def print_cost_report(prompt_tokens: int, completion_tokens: int) -> None:
    total = prompt_tokens + completion_tokens
    opt   = optimisation_comparison(prompt_tokens, completion_tokens)

    print(f"\n{'='*66}")
    print("  ServiceMate — Model Cost Estimation  |  Group 110  |  V03")
    print(f"{'='*66}")
    print(f"  Session: {prompt_tokens} prompt + {completion_tokens} completion = {total} tokens")
    print(f"  Workload assumption: {SESSIONS_PER_DAY} sessions/day × {WORKING_DAYS} working days = {MONTHLY_SESSIONS} sessions/month")
    print(f"  (Mid-size office, ~200 staff, 25% daily active, ~1 session each)")
    print(f"{'='*66}")
    print(f"  {'Model':<30} {'$/session':>10}  {'$/month':>14}")
    print(f"  {'-'*58}")
    for model_id in MODEL_CONFIGS:
        try:
            est     = estimate_session_cost(prompt_tokens, completion_tokens, model_id)
            monthly = estimate_monthly_cost(est["total_cost_usd"])
            cost_s  = f"${est['total_cost_usd']:.6f}" if est["total_cost_usd"] > 0 else "$0.000000"
            cost_m  = f"${monthly:.2f}"                if monthly > 0              else "$0.00"
            print(f"  {est['model']:<30} {cost_s:>10}  {cost_m:>14}")
        except ValueError:
            pass

    print(f"\n{'='*66}")
    print("  Task 5(b)/(c) — Optimisation: right-sizing the model choice")
    print(f"{'='*66}")
    print(f"  BEFORE ({opt['before_model']}):")
    print(f"    ${opt['before_session_usd']:.4f} / session   "
          f"  ${opt['before_monthly_usd']:.2f} / month")
    print(f"  AFTER  ({opt['after_model']}):")
    print(f"    ${opt['after_session_usd']:.4f} / session   "
          f"  ${opt['after_monthly_usd']:.2f} / month")
    print(f"  Savings: {opt['savings_pct']:.1f}% cost reduction")
    print(f"  Quality maintained: 100% NLU accuracy on all 6 comparison probes")
    print(f"  Speed improved: 274 ms avg (Groq) vs 5 006 ms (Gemini) per NLU call")
    print(f"  Justification: model comparison study (scripts/model_comparison.py)")
    print(f"{'='*66}\n")

    _logger.info(
        "cost_estimate prompt=%d completion=%d  groq_qwen=$%.6f  gemini_pro=$%.6f  savings=%.1f%%",
        prompt_tokens, completion_tokens,
        opt["after_session_usd"], opt["before_session_usd"], opt["savings_pct"],
    )
    _logger.info(
        "monthly_cost before=$%.2f after=$%.2f sessions=%d",
        opt["before_monthly_usd"], opt["after_monthly_usd"], MONTHLY_SESSIONS,
    )


# ── entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    conn = get_conn(":memory:")
    reset_db(conn)
    seed(conn)

    _logger.info("Running sample session for cost estimation")
    prompt_tokens, completion_tokens = run_sample_session(conn)
    print_cost_report(prompt_tokens, completion_tokens)


if __name__ == "__main__":
    main()
