"""
extract_lifecycle.py — Agent Lifecycle Extraction
Task 1d: Token trace + Task 2b: NLU accuracy evaluation
Group 110 | Variant V03 | AIMLCZG521

Runs two demonstrations and prints structured evidence:

  PART 1 — LIFECYCLE  : multi-turn scenario showing each ReAct stage
            (Understand → Plan → Act → Observe → Respond) with a
            per-call token trace.

  PART 2 — NLU EVAL   : 24 utterances through detect_intent() and
            extract_entities(); reports accuracy and hard-case breakdown.

Run:
    cd ServiceMate
    python extract_lifecycle.py

Author: Dinesh B M (2025AA05364)
"""
from __future__ import annotations

import sys
import os
from datetime import date as _date, timedelta as _td
sys.path.insert(0, os.path.dirname(__file__))

from app import Agent, get_conn, reset_db, seed
from mock_brain import detect_intent, extract_entities, _resolve_date

SEP = "─" * 72
SESSION_DATE = _date.today().isoformat()
_base        = _date.today()


# ═══════════════════════════════════════════════════════════════════════════════
# PART 1 — AGENT LIFECYCLE DEMO
# ═══════════════════════════════════════════════════════════════════════════════

def _banner(title: str) -> None:
    print(f"\n{SEP}\n  {title}\n{SEP}")


def _print_turn(n: int, user: str, bot: str) -> None:
    print(f"\n[Turn {n}]")
    print(f"  User : {user}")
    print(f"  Agent: {bot}")


def _token_table(call_log: list[dict]) -> None:
    _banner("LIFECYCLE TOKEN TRACE")
    hdr = (f"{'Turn':>4}  {'Stage':<12}  {'Purpose':<8}  "
           f"{'Prompt':>7}  {'Compl':>7}  {'Total':>7}  {'ms':>6}")
    print(hdr)
    print("─" * len(hdr))
    cum_p = cum_c = 0
    for c in call_log:
        p, cc = c["prompt_tokens"], c["completion_tokens"]
        cum_p += p
        cum_c += cc
        print(f"{c['turn']:>4}  {c['stage']:<12}  {c['purpose']:<8}  "
              f"{p:>7}  {cc:>7}  {p+cc:>7}  {c['latency_ms']:>5.1f}")
    print("─" * len(hdr))
    print(f"{'':>4}  {'TOTAL':<12}  {'':>8}  "
          f"{cum_p:>7}  {cum_c:>7}  {cum_p+cum_c:>7}")
    print(f"\n  Token estimate: {cum_p} prompt + {cum_c} completion"
          f" = {cum_p+cum_c} total")
    print("  (len//4 approximation; zero cost on mock backend)")


def run_lifecycle_demo() -> list[dict]:
    conn = get_conn(":memory:")
    reset_db(conn)
    seed(conn)
    agent = Agent(conn, account_id="ACC-100", member_id="MEM-1",
                  session_date=SESSION_DATE, session_id="DEMO-1")

    _banner("PART 1 — AGENT LIFECYCLE DEMO  (ReAct, mock backend)")
    print("Scenario: check availability → book a room → list bookings → out-of-scope guard\n")

    turns = [
        f"Are there any rooms free on {SESSION_DATE} from 10am to 11am?",
        f"Book Kestrel on {SESSION_DATE} from 10:00 to 11:00",
        "Yes, go ahead",
        "Actually, please list my bookings first",
        "What's the weather like today?",
    ]

    for t, utt in enumerate(turns, start=1):
        _print_turn(t, utt, agent.handle_turn(utt))

    _banner("LIFECYCLE STAGE MAP")
    stages = [
        ("Understand", "NLU call → intent + entities → merge into session slots"),
        ("Plan/Think",  "ReAct call → decide: tool call | ask user | final answer"),
        ("Act",         "Execute chosen tool (read OR write)"),
        ("Observe",     "Record tool result in scratchpad"),
        ("Respond",     "Return natural-language answer; loop or surface to user"),
    ]
    for name, desc in stages:
        print(f"  {name:<14}  {desc}")

    print("\n  Confirmation gate (Task 3c):")
    print("  • Write tools return needs_confirmation=True on first call.")
    print("  • Agent asks user before committing to the database.")
    print("  • Pending state persisted to pending_actions table (Task 3d).")
    print("  • Failed tool calls are blocked from same-argument retry.")

    _token_table(agent.call_log)
    return agent.call_log


# ═══════════════════════════════════════════════════════════════════════════════
# PART 2 — NLU ACCURACY EVALUATION
# ═══════════════════════════════════════════════════════════════════════════════

# (utterance, expected_intent, expected_entity_keys_subset)
_fut5 = (_base + _td(days=5)).isoformat()   # a future date for explicit-date utterances
_fut9 = (_base + _td(days=9)).isoformat()

INTENT_CASES: list[tuple[str, str, list[str]]] = [
    (f"Are there any rooms free on {_fut5} from 10am to 11am?",
     "check_availability", ["date", "start", "end"]),
    ("Is Kestrel available tomorrow from 2pm to 3pm?",
     "check_availability", ["date", "start", "end", "room"]),
    ("Any free rooms today at 09:00?",
     "check_availability", ["date", "start"]),
    ("Is there a free room?",
     "check_availability", []),
    (f"Book Merlin on {_fut9} from 14:00 to 16:00",
     "book_room", ["room", "date", "start", "end"]),
    ("Reserve Osprey for 8 people on Wednesday 10am to 12pm",
     "book_room", ["room", "date", "start", "end", "capacity"]),
    ("I'd like to book a room for 15 people with video conferencing on Friday",
     "book_room", ["capacity", "needs_vc", "date"]),
    ("Cancel booking BK-a1b2c3d4",
     "cancel_booking", ["booking_id"]),
    ("Please cancel my reservation",
     "cancel_booking", []),
    ("I want to cancel BK-deadbeef",
     "cancel_booking", ["booking_id"]),
    ("The AC is not working in Kestrel",
     "raise_ticket", []),
    ("There's a water leak on floor 5",
     "raise_ticket", ["floor"]),
    ("Raise a maintenance ticket for the broken projector in Merlin",
     "raise_ticket", ["room"]),
    ("What are my bookings?",
     "list_bookings", []),
    ("List all my bookings",
     "list_bookings", []),
    ("What is the capacity of Osprey?",
     "room_info", []),
    ("Tell me the details of Kite",
     "room_info", []),
    ("What do you remember about me?",
     "recall_memory", []),
    ("What do you know about me?",
     "recall_memory", []),
    ("I prefer ground-floor rooms",
     "save_preference", []),
    ("Please remember that I always need a projector",
     "save_preference", []),
    ("Hello!",
     "smalltalk", []),
    ("Thanks for your help",
     "smalltalk", []),
    ("What's the weather like today?",
     "out_of_scope", []),
]

ENTITY_CASES: list[tuple[str, dict]] = [
    ("Book a room for tomorrow",                    {"date": (_base + _td(1)).isoformat()}),
    ("Is anything free the day after tomorrow?",    {"date": (_base + _td(2)).isoformat()}),
    ("Check availability on Wednesday",             {"date": _resolve_date("Wednesday", SESSION_DATE)}),
    ("Available at 2pm?",                           {"start": "14:00"}),
    ("From 09:00 to 11:30",                         {"start": "09:00", "end": "11:30"}),
    ("For 20 people with video conferencing",       {"capacity": 20, "needs_vc": True}),
    ("Book Harrier please",                         {"room": "Harrier"}),
    ("Any room on floor 6?",                        {"floor": "6"}),
]


def run_nlu_eval() -> None:
    _banner("PART 2 — NLU ACCURACY EVALUATION  (mock backend)")
    print(f"Test cases: {len(INTENT_CASES)} intent  |  {sum(len(e) for _,e in ENTITY_CASES)} entity fields\n")

    # -- Intent classification
    print("=== Intent Classification ===")
    hdr = f"{'#':>3}  {'Expected':<20}  {'Got':<20}  {'Ent':>5}  Utterance"
    print(hdr)
    print("─" * 80)
    ci = ei_found = ei_total = 0
    for i, (utt, exp_int, exp_ent_keys) in enumerate(INTENT_CASES, 1):
        got_int = detect_intent(utt)
        got_ent = extract_entities(utt, SESSION_DATE)
        ok = got_int == exp_int
        f = sum(1 for k in exp_ent_keys if k in got_ent)
        t = len(exp_ent_keys)
        ei_found += f; ei_total += t
        ent_str = f"{f}/{t}" if t else "—"
        print(f"{i:>3}  {exp_int:<20}  {got_int:<20}  {ent_str:>5}  {utt[:44]}")
        if ok:
            ci += 1

    # -- Entity extraction
    print("\n=== Entity Extraction ===")
    hdr2 = f"{'#':>3}  {'Key':<14}  {'Expected':<20}  {'Got':<20}  Utterance"
    print(hdr2)
    print("─" * 80)
    ce = ce_total = 0
    idx = 0
    for utt, exp_ent in ENTITY_CASES:
        got_ent = extract_entities(utt, SESSION_DATE)
        for key, exp_val in exp_ent.items():
            idx += 1
            got_val = got_ent.get(key)
            ok = str(got_val) == str(exp_val)
            print(f"{idx:>3}  {key:<14}  {str(exp_val):<20}  {str(got_val):<20}  {utt[:30]}")
            if ok:
                ce += 1
            ce_total += 1

    # -- Hard-case breakdown
    _banner("Hard-Case Categories")
    hard = [
        ("Relative dates",        "tomorrow / Wednesday / day after tomorrow → YYYY-MM-DD"),
        ("Implicit end time",     "single time mention → start + 60 min end"),
        ("Multi-slot utterance",  "capacity + VC + date in one sentence"),
        ("Priority ordering",     "cancel > book > available prevents mis-classification"),
        ("Out-of-scope guard",    "weather/jokes/HR → out_of_scope, polite refusal"),
    ]
    for name, evidence in hard:
        print(f"  {name:<24}  {evidence}")

    # -- Summary
    int_pct = 100 * ci / len(INTENT_CASES)
    ent_pct = 100 * ce / ce_total if ce_total else 0
    _banner("NLU SUMMARY")
    print(f"  Intent accuracy : {ci}/{len(INTENT_CASES)} = {int_pct:.1f}%")
    print(f"  Entity coverage : {ce}/{ce_total} = {ent_pct:.1f}%")
    print(f"\n  Intent accuracy: {int_pct:.1f}%  |  Entity coverage: {ent_pct:.1f}%")


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    run_lifecycle_demo()
    run_nlu_eval()
    _banner("END OF LIFECYCLE + NLU DEMO")
