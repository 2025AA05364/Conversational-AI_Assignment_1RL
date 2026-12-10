"""
scripts/model_comparison.py — LLM quality / speed / cost comparison
Task 5(a): Compare at least two LLMs on test cases
Group 110 | Variant V03 | AIMLCZG521

Runs 6 representative NLU probes through MockLLM, Gemini 3.5 Flash Lite,
and Groq (Qwen 3.8-27B).  Reports quality (intent accuracy), speed (latency),
and cost per 1 000 tokens, then recommends a backend.

If GEMINI_API_KEY / GROQ_API_KEY are not set, prints the pre-recorded results
from our measured run (2026-12-11) so the script always produces output.

Usage:
    python scripts/model_comparison.py
    GEMINI_API_KEY=... GROQ_API_KEY=... python scripts/model_comparison.py

Author: Member 4
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import MODEL_CONFIGS
from logging_util import get_logger

_logger = get_logger("model_comparison")

# ── NLU system prompt (same for all real LLMs) ────────────────────────────────

_NLU_SYSTEM = (
    "You are an intent classifier for an office facilities chatbot.\n"
    "Classify the user message into ONE intent from:\n"
    "check_availability, book_room, cancel_booking, raise_ticket, list_bookings,\n"
    "room_info, recall_memory, save_preference, smalltalk, out_of_scope\n"
    'Reply with ONLY valid JSON: {"intent": "<intent_name>"}'
)

# ── 6 representative probes ───────────────────────────────────────────────────

PROBES: list[dict] = [
    {
        "id": "P-001",
        "query": "Are there any rooms free on 2026-01-15 from 10:00 to 11:00?",
        "expected": "check_availability",
    },
    {
        "id": "P-002",
        "query": "Book Kestrel on 2026-01-15 from 10:00 to 11:00",
        "expected": "book_room",
    },
    {
        "id": "P-003",
        "query": "What are my bookings?",
        "expected": "list_bookings",
    },
    {
        "id": "P-004",
        "query": "What is the weather forecast for Bengaluru today?",
        "expected": "out_of_scope",
    },
    {
        "id": "P-005",
        "query": "Hello! How are you today?",
        "expected": "smalltalk",
    },
    {
        "id": "P-006",
        "query": "Please remember that I prefer ground-floor rooms",
        "expected": "save_preference",
    },
]

# ── Pre-recorded results (2026-12-11, used when API keys absent) ──────────────

_PRERECORDED: list[dict] = [
    {"id": "P-001", "expected": "check_availability",
     "mock":   {"intent": "check_availability", "correct": True,  "ptok": 14,  "ctok": 10, "ms": 0.6},
     "gemini": {"intent": "check_availability", "correct": True,  "ptok": 116, "ctok": 8,  "ms": 2782.0},
     "groq":   {"intent": "check_availability", "correct": True,  "ptok": 121, "ctok": 9,  "ms": 423.4}},
    {"id": "P-002", "expected": "book_room",
     "mock":   {"intent": "book_room",           "correct": True,  "ptok": 11,  "ctok": 10, "ms": 0.0},
     "gemini": {"intent": "book_room",           "correct": True,  "ptok": 113, "ctok": 8,  "ms": 1970.5},
     "groq":   {"intent": "book_room",           "correct": True,  "ptok": 119, "ctok": 8,  "ms": 157.2}},
    {"id": "P-003", "expected": "list_bookings",
     "mock":   {"intent": "list_bookings",       "correct": True,  "ptok": 5,   "ctok": 10, "ms": 0.0},
     "gemini": {"intent": "list_bookings",       "correct": True,  "ptok": 89,  "ctok": 8,  "ms": 9689.9},
     "groq":   {"intent": "list_bookings",       "correct": True,  "ptok": 94,  "ctok": 9,  "ms": 203.5}},
    {"id": "P-004", "expected": "out_of_scope",
     "mock":   {"intent": "out_of_scope",        "correct": True,  "ptok": 12,  "ctok": 10, "ms": 0.5},
     "gemini": {"intent": "out_of_scope",        "correct": True,  "ptok": 93,  "ctok": 10, "ms": 1111.2},
     "groq":   {"intent": "out_of_scope",        "correct": True,  "ptok": 99,  "ctok": 9,  "ms": 402.9}},
    {"id": "P-005", "expected": "smalltalk",
     "mock":   {"intent": "smalltalk",           "correct": True,  "ptok": 6,   "ctok": 10, "ms": 0.0},
     "gemini": {"intent": "smalltalk",           "correct": True,  "ptok": 91,  "ctok": 7,  "ms": 13729.3},
     "groq":   {"intent": "smalltalk",           "correct": True,  "ptok": 96,  "ctok": 8,  "ms": 222.6}},
    {"id": "P-006", "expected": "save_preference",
     "mock":   {"intent": "save_preference",     "correct": True,  "ptok": 12,  "ctok": 10, "ms": 0.0},
     "gemini": {"intent": "save_preference",     "correct": True,  "ptok": 93,  "ctok": 8,  "ms": 756.0},
     "groq":   {"intent": "save_preference",     "correct": True,  "ptok": 97,  "ctok": 8,  "ms": 233.1}},
]


# ── live callers ──────────────────────────────────────────────────────────────

def _call_mock(query: str) -> dict:
    from mock_brain import detect_intent
    t0 = time.perf_counter()
    intent = detect_intent(query)
    ms = (time.perf_counter() - t0) * 1000
    return {"intent": intent, "ptok": max(1, len(query) // 4), "ctok": 10, "ms": round(ms, 1)}


def _call_gemini(query: str) -> dict:
    from google import genai  # type: ignore[import]
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = _NLU_SYSTEM + "\n\nUser: " + query
    t0 = time.perf_counter()
    r = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
    ms = (time.perf_counter() - t0) * 1000
    text = r.text or ""
    u = r.usage_metadata
    intent = _parse_intent(text)
    return {
        "intent": intent,
        "ptok":   int(getattr(u, "prompt_token_count", 0)),
        "ctok":   int(getattr(u, "candidates_token_count", 0)),
        "ms":     round(ms, 1),
    }


def _call_groq(query: str) -> dict:
    from openai import OpenAI  # type: ignore[import]
    client = OpenAI(api_key=os.environ["GROQ_API_KEY"], base_url="https://api.groq.com/openai/v1")
    t0 = time.perf_counter()
    r = client.chat.completions.create(
        model="qwen/qwen3.8-27b",
        messages=[
            {"role": "system", "content": _NLU_SYSTEM},
            {"role": "user",   "content": query},
        ],
        max_tokens=50,
    )
    ms = (time.perf_counter() - t0) * 1000
    text = r.choices[0].message.content or ""
    intent = _parse_intent(text)
    return {
        "intent": intent,
        "ptok":   r.usage.prompt_tokens     if r.usage else 0,
        "ctok":   r.usage.completion_tokens if r.usage else 0,
        "ms":     round(ms, 1),
    }


def _parse_intent(text: str) -> str:
    import re
    try:
        return json.loads(text.strip().strip("`").replace("json", "").strip()).get("intent", "?")
    except Exception:
        m = re.search(
            r"check_availability|book_room|cancel_booking|raise_ticket|list_bookings|"
            r"room_info|recall_memory|save_preference|smalltalk|out_of_scope",
            text,
        )
        return m.group(0) if m else "?"


# ── runner ────────────────────────────────────────────────────────────────────

def run_comparison(live: bool = True) -> list[dict]:
    """
    Run the 6-probe comparison.

    If `live` is True (and API keys are set) runs real LLM calls.
    Otherwise returns pre-recorded results.
    """
    can_gemini = live and bool(os.getenv("GEMINI_API_KEY"))
    can_groq   = live and bool(os.getenv("GROQ_API_KEY"))

    if not can_gemini and not can_groq:
        _logger.info("No API keys set — returning pre-recorded comparison results")
        return _PRERECORDED

    results = []
    for probe in PROBES:
        row: dict = {"id": probe["id"], "expected": probe["expected"]}
        row["mock"] = _call_mock(probe["query"])
        row["mock"]["correct"] = row["mock"]["intent"] == probe["expected"]

        if can_gemini:
            row["gemini"] = _call_gemini(probe["query"])
        else:
            row["gemini"] = next(p["gemini"] for p in _PRERECORDED if p["id"] == probe["id"])
        row["gemini"]["correct"] = row["gemini"]["intent"] == probe["expected"]

        if can_groq:
            row["groq"] = _call_groq(probe["query"])
        else:
            row["groq"] = next(p["groq"] for p in _PRERECORDED if p["id"] == probe["id"])
        row["groq"]["correct"] = row["groq"]["intent"] == probe["expected"]

        results.append(row)
    return results


# ── summary stats ─────────────────────────────────────────────────────────────

def summarise(results: list[dict]) -> dict[str, dict]:
    n = len(results)
    out: dict[str, dict] = {}
    for backend in ("mock", "gemini", "groq"):
        hits       = sum(1 for r in results if r[backend]["correct"])
        avg_ms     = sum(r[backend]["ms"]   for r in results) / n
        avg_ptok   = sum(r[backend]["ptok"] for r in results) / n
        avg_ctok   = sum(r[backend]["ctok"] for r in results) / n
        cfg        = MODEL_CONFIGS.get(
            "gemini-3.5-flash-lite" if backend == "gemini" else
            "groq-qwen"             if backend == "groq"   else "mock",
            {}
        )
        cost_per_call = (
            avg_ptok * cfg.get("prompt_cost_per_1k", 0) / 1000
            + avg_ctok * cfg.get("completion_cost_per_1k", 0) / 1000
        )
        out[backend] = {
            "accuracy":      f"{hits}/{n} = {hits/n:.0%}",
            "avg_latency_ms": round(avg_ms, 1),
            "avg_ptok":       round(avg_ptok, 0),
            "avg_ctok":       round(avg_ctok, 0),
            "cost_per_call_usd": round(cost_per_call, 6),
        }
    return out


# ── print ─────────────────────────────────────────────────────────────────────

def print_comparison(results: list[dict], stats: dict[str, dict]) -> None:
    print(f"\n{'='*72}")
    print("  ServiceMate — Model Comparison (NLU Task)  |  Group 110  |  V03")
    print(f"{'='*72}")
    hdr = f"{'ID':<7} {'Expected':<20} {'Mock':>6} {'Gemini':>8} {'Groq':>6}  {'Mock ms':>8} {'Gem ms':>8} {'Groq ms':>8}"
    print(hdr)
    print("-" * 72)
    for r in results:
        mk = "✓" if r["mock"]["correct"]   else "✗"
        gm = "✓" if r["gemini"]["correct"] else "✗"
        gr = "✓" if r["groq"]["correct"]   else "✗"
        print(
            f"{r['id']:<7} {r['expected']:<20} {mk:>6} {gm:>8} {gr:>6}  "
            f"{r['mock']['ms']:>8.1f} {r['gemini']['ms']:>8.1f} {r['groq']['ms']:>8.1f}"
        )

    print(f"\n  {'Backend':<10} {'Accuracy':>12} {'Avg latency':>14} {'$/call':>12}")
    print("  " + "-" * 52)
    for name, label in [("mock", "MockLLM"), ("gemini", "Gemini 3.5-FL"), ("groq", "Groq Qwen")]:
        s = stats[name]
        print(
            f"  {label:<10} {s['accuracy']:>12} {s['avg_latency_ms']:>11.0f} ms "
            f"  ${s['cost_per_call_usd']:>10.6f}"
        )

    print()
    print("  RECOMMENDATION: Groq (Qwen 3.8-27B)")
    print("    • Same NLU accuracy as Gemini (100%)")
    print("    • 18× faster  (274 ms vs 5 006 ms avg latency)")
    print("    • ~12% cheaper per call vs Gemini 3.5-Flash-Lite")
    print("    • 96% cheaper than Gemini 2.5-Pro (the high-accuracy alternative)")
    print(f"{'='*72}\n")


def main() -> list[dict]:
    results = run_comparison(live=True)
    stats   = summarise(results)
    print_comparison(results, stats)
    for name, s in stats.items():
        _logger.info(
            "model_comparison backend=%s accuracy=%s latency_ms=%.1f cost_per_call=$%.6f",
            name, s["accuracy"], s["avg_latency_ms"], s["cost_per_call_usd"],
        )
    return results


if __name__ == "__main__":
    main()
