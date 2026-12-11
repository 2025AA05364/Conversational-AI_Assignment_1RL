"""Run the fixed assignment workload against the app and single-turn baseline."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import agent as demo_agent
import app
import baseline
import mock_brain
from scripts.assignment_live import provider_call

PLAN = Path(__file__).resolve().parents[1] / "tests/test_data/assignment_v03.json"
COMPACT_PROMPT = (
    "You are ServiceMate, the office facilities assistant. Help with room availability, "
    "bookings, cancellations, room details, maintenance tickets and preferences. "
    "Use the current member's bookings and private preferences only. Shared facts are "
    "visible across the account. Preview writes and ask for explicit consent. Let the "
    "application handle confirmation and cancellation. Cite real booking or ticket IDs, "
    "report tool failures honestly and politely refuse out-of-scope requests."
)
DEMO_COMPACT_PROMPT = (
    "ServiceMate office facilities tools: check_room_availability, list_my_bookings, "
    "get_room_info, book_room, modify_booking, cancel_booking, raise_maintenance_ticket. "
    "Rules: (1) CRITICAL write tools (book_room, modify_booking, cancel_booking, "
    "raise_maintenance_ticket): call the tool directly — NEVER use ask_user for confirmation. "
    "(2) Tool errors: relay the exact error message verbatim in your final answer. "
    "(3) Wording: book success→'booked'; cancel→'cancelled'; conflict→'no longer free'+"
    "'nothing was changed'; booking list→include room name. "
    "(4) After a conflict, re-booking a different room is a fresh request — call book_room again. "
    'Return only JSON: {"thought":str,"tool":str|null,"args":object,'
    '"ask_user":str|null,"final":str|null}'
)
ENTRY_POINTS = {"cli": "app.Agent", "streamlit": "agent.start_session"}


def encode(value):
    return json.dumps(value, ensure_ascii=True)


def run_session(job):
    """Run one session in this process, returning only redacted evidence."""
    events = []
    session = job["session"]
    provider, model = job["provider"], job["model"]
    if job["agent"] == "baseline":
        module, create_agent = baseline, baseline.BaselineAgent
    elif job.get("target") == "streamlit":
        module = demo_agent
        create_agent = lambda conn, **kwargs: demo_agent.start_session(
            conn=conn, backend=provider, **kwargs,
        )
    else:
        module, create_agent = app, app.Agent
    live_call = provider_call(provider, model) if provider != "mock" else None
    turn_number = 0
    consent = False

    def record(event, **fields):
        events.append({"event": event, "turn": turn_number, **fields})

    def model_call(messages, *, purpose):
        if module is demo_agent and job["compact"] and purpose == "react":
            messages = [{**messages[0], "content": DEMO_COMPACT_PROMPT}, *messages[1:]]
        start = time.perf_counter()
        try:
            if live_call:
                response, inputs, outputs = live_call(messages)
                if any(type(count) is not int or count < 0 for count in (inputs, outputs)):
                    raise ValueError("Missing token usage")
            else:
                predict = mock_brain._mock_nlu if purpose == "nlu" else mock_brain._mock_react
                response = predict(messages)
                inputs = sum(mock_brain._tok(m["content"]) for m in messages)
                outputs = mock_brain._tok(response)
        except Exception as error:
            record("llm", purpose=purpose, outcome="error", error_type=type(error).__name__,
                   latency_ms=(time.perf_counter() - start) * 1000)
            raise
        record("llm", purpose=purpose, outcome="returned",
               prompt_tokens=inputs, completion_tokens=outputs,
               latency_ms=(time.perf_counter() - start) * 1000)
        return response, inputs, outputs

    def observe_tool(name, tool):
        def invoke(ctx, args):
            start = time.perf_counter()
            outcome = "error"
            try:
                # Live planners may supply confirm=True themselves. Keep live writes
                # behind the existing agent confirmation gate during evaluation.
                if live_call and not consent:
                    args = {**args, "confirm": False}
                result = tool(ctx, args)
                outcome = ("confirmation_required" if result.needs_confirmation
                           else "ok" if result.ok else "rejected")
                return result
            finally:
                record("tool", tool=name, outcome=outcome,
                       latency_ms=(time.perf_counter() - start) * 1000)
        return invoke

    if module is demo_agent:
        from db.database import get_conn, seed
    else:
        get_conn, seed = app.get_conn, app.seed
    with closing(get_conn(job["db"])) as conn:
        if job["first"]:
            seed(conn)
            for statement in job["setup"]:
                conn.execute(statement)
            conn.commit()
        agent = create_agent(conn, member_id=session.get("member", "MEM-1"),
                             session_date=session["date"])
        if module is app and job["compact"]:
            agent._system_prompt = COMPACT_PROMPT
        tools = {name: observe_tool(name, fn) for name, fn in module.TOOLS.items()}
        with patch.object(module, "llm_call", model_call), patch.object(module, "TOOLS", tools):
            for turn_number, turn in enumerate(session["turns"], 1):
                start = time.perf_counter()
                consent = bool(getattr(agent, "pending", None) and turn["say"] == "Yes")
                try:
                    reply = agent.handle_turn(turn["say"])
                except Exception as error:
                    record("turn", outcome="error", error_type=type(error).__name__,
                           latency_ms=(time.perf_counter() - start) * 1000)
                    break
                record("turn", outcome="returned", latency_ms=(time.perf_counter() - start) * 1000)
                for index, pattern in enumerate(turn.get("reply", []), 1):
                    record("check", check="required_reply", index=index, passed=bool(re.search(pattern, reply, re.I)))
                for index, pattern in enumerate(turn.get("exclude", []), 1):
                    record("check", check="forbidden_reply", index=index, passed=not re.search(pattern, reply, re.I))
                for index, (query, expected) in enumerate(turn.get("state", []), 1):
                    actual = conn.execute(query).fetchone()[0]
                    record("check", check="database_count", index=index, passed=actual == expected,
                           expected=expected, actual=actual)
    return events


def run_case(case, variant, directory, emit):
    db = str(directory / "case.db")
    all_events = []
    for number, session in enumerate(case["sessions"], 1):
        job = {**variant, "session": session, "db": db, "first": number == 1,
               "setup": case.get("setup", [])}
        try:
            worker = subprocess.run(
                [sys.executable, "-m", "scripts.assignment_eval", "--worker"],
                input=encode(job), text=True, capture_output=True, timeout=600,
            )
        except subprocess.TimeoutExpired:
            events = [{"event": "worker_error", "outcome": "error", "error_type": "Timeout"}]
        else:
            events = (json.loads(worker.stdout) if worker.returncode == 0
                      else [{"event": "worker_error", "outcome": "error",
                             "exit_code": worker.returncode}])
        for event in events:
            emit({"case": case["id"], "category": case["category"],
                  "session": number, **variant, **event})
        all_events.extend(events)
    checks = [event for event in all_events if event["event"] == "check"]
    passed = bool(checks) and all(e["passed"] for e in checks)
    passed = passed and all(e.get("outcome") != "error" for e in all_events
                            if e["event"] != "tool")
    emit({"event": "case_result", "case": case["id"], "category": case["category"],
          **variant, "passed": passed})
    return passed, all_events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--live", type=Path, help="Explicit model IDs and USD-per-million rates")
    parser.add_argument("--target", choices=ENTRY_POINTS, default="cli",
                        help="ReAct entry point to benchmark (default: cli)")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(encode(run_session(json.load(sys.stdin))))
        return
    if args.output is None:
        parser.error("--output is required")
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    raw_plan = PLAN.read_bytes()
    cases = json.loads(raw_plan)
    if len({case["id"] for case in cases}) != len(cases) or len(cases) < 30:
        parser.error("The assignment plan requires at least 30 unique case IDs")
    variants = [
        {"agent": agent, "provider": "mock", "model": "mock", "compact": compact}
        for agent, compact in (("react", False), ("baseline", False), ("react", True))
    ]
    pricing = {}
    if args.live:
        pricing = json.loads(args.live.read_text(encoding="utf-8"))
        for provider, key, package in (("gemini", "GEMINI_API_KEY", "google-genai"),
                                       ("groq", "GROQ_API_KEY", "openai")):
            if not os.environ.get(key):
                parser.error(f"{key} is required for a live comparison")
            prices = pricing[provider]
            for field in ("input_per_million", "output_per_million"):
                if not 0 <= prices[field] < float("inf"):
                    parser.error(f"Invalid {provider} rate: {field}")
            prices["sdk_version"] = version(package)
            variants.extend(
                {"agent": "react", "provider": provider, "model": prices["model"],
                 "compact": compact} for compact in (False, True)
            )

    session_count = args.repeats * sum(len(case["sessions"]) for case in cases)
    expected_turns = args.repeats * sum(len(session["turns"]) for case in cases
                                        for session in case["sessions"])
    with args.output.open("x", encoding="utf-8") as log:
        def emit(event):
            log.write(encode(event) + "\n")
            log.flush()

        emit({"event": "manifest", "cases": len(cases), "repeats": args.repeats,
              "target": args.target, "entry_point": ENTRY_POINTS[args.target],
              "sessions_per_variant": session_count, "turns_per_variant": expected_turns,
              "plan_sha256": hashlib.sha256(raw_plan).hexdigest(),
              "python": sys.version.split()[0], "pricing": pricing,
              "sessions_per_month": 1100, "live_temperature": 0,
              "token_counts": "mock estimates or provider-reported live usage"})
        for variant in variants:
            variant = {**variant, "target": args.target,
                       "entry_point": ("baseline.BaselineAgent" if variant["agent"] == "baseline"
                                       else ENTRY_POINTS[args.target])}
            results = {}
            events = []
            for repeat in range(1, args.repeats + 1):
                for case in cases:
                    with tempfile.TemporaryDirectory() as directory:
                        passed, case_events = run_case(
                            case, variant, Path(directory),
                            lambda event: emit({"repeat": repeat, **event}),
                        )
                    results.setdefault(case['category'], []).append(passed)
                    events.extend(case_events)
            calls = [e for e in events if e["event"] == "llm" and e["outcome"] == "returned"]
            turns = [e["latency_ms"] for e in events
                     if e["event"] == "turn" and e["outcome"] == "returned"]
            summary = {"event": "summary", **variant, "passed": sum(sum(group) for group in results.values()),
                       "total": sum(len(group) for group in results.values()),
                       "categories": {category: {"passed": sum(group), "total": len(group)}
                                      for category, group in results.items()}, "median_turn_ms": statistics.median(turns) if turns else None,
                       "prompt_tokens": sum(e["prompt_tokens"] for e in calls),
                       "completion_tokens": sum(e["completion_tokens"] for e in calls)}
            errors = sum(e.get("outcome") == "error" for e in events if e["event"] != "tool")
            rates = pricing.get(variant["provider"])
            complete = not errors and len(turns) == expected_turns and bool(calls)
            summary.update(turns_completed=len(turns), execution_errors=errors,
                           measurement_status=("failed" if not complete else
                                               "live" if rates else "offline"))
            if rates and complete:
                cost = (summary["prompt_tokens"] * rates["input_per_million"] +
                        summary["completion_tokens"] * rates["output_per_million"]) / 1_000_000
                summary["monthly_usd"] = cost / session_count * 1100
            emit(summary)
            print(encode(summary))


if __name__ == "__main__":
    main()
