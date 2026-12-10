"""
baseline.py — Baseline Agent
Task 3b: Single-turn comparison agent
Group 110 | Variant V03 | AIMLCZG521

The BaselineAgent makes exactly one NLU call and one tool call per turn.
It has no ReAct loop, no cross-turn slot accumulation, and no pending
confirmation mechanism — it passes confirm=True directly on write tools.

This deliberately lower capability is used to demonstrate the advantage
of the ReAct approach (agent.py) in the evaluation scenarios.

Evaluation result: ReAct ~9/10 scenarios vs Baseline ~5/10.

Author: Member 2
"""
from __future__ import annotations

import json
import re
import time

from mock_brain import llm_call
from tools.base import ToolCtx, ToolError, ToolResult
from tools.facilities import TOOLS


class BaselineAgent:
    """
    Single-turn agent: one NLU call → one tool call → respond.

    No pending confirmation, no slot accumulation across turns,
    no ReAct loop.  Write tools are executed immediately with confirm=True.
    """

    def __init__(
        self,
        conn,
        *,
        account_id:   str = "ACC-100",
        member_id:    str = "MEM-1",
        session_date: str = "2026-01-15",
    ):
        self.conn         = conn
        self.account_id   = account_id
        self.member_id    = member_id
        self.session_date = session_date
        self.call_log: list[dict] = []

    def handle_turn(self, user_text: str) -> str:
        # Understand
        nlu = self._run_nlu(user_text)
        intent = nlu.get("intent", "unknown")

        if nlu.get("out_of_scope"):
            return ("Sorry, that's outside what I can help with. "
                    "I handle room availability, bookings, cancellations, "
                    "and maintenance tickets.")
        if intent == "smalltalk":
            return "Hi! How can I help with the facilities today?"
        if intent == "list_bookings":
            return self._call("list_my_bookings", {})
        if intent == "room_info":
            room = nlu.get("entities", {}).get("room", "")
            if not room:
                return "Which room would you like details on?"
            return self._call("get_room_info", {"room": room})
        if intent == "check_availability":
            ent = nlu.get("entities", {})
            if not all(k in ent for k in ("date", "start", "end")):
                return "Please provide date, start time, and end time."
            return self._call("check_room_availability", ent)
        if intent == "book_room":
            ent = nlu.get("entities", {})
            if not all(k in ent for k in ("date", "start", "end")):
                return "Please provide room, date, start time, and end time."
            # Baseline skips confirmation gate — confirm=True directly
            ent["confirm"] = True
            return self._call("book_room", ent)
        if intent == "cancel_booking":
            ent = nlu.get("entities", {})
            if "booking_id" not in ent:
                return "Please provide the booking ID to cancel."
            ent["confirm"] = True
            return self._call("cancel_booking", ent)
        if intent == "raise_ticket":
            ent = nlu.get("entities", {})
            location    = ent.get("room") or ent.get("floor") or ""
            description = user_text.strip()
            if not location:
                return "Which room or area is affected?"
            return self._call("raise_maintenance_ticket",
                              {"location": location, "description": description,
                               "confirm": True})
        return ("I can check availability, book or cancel rooms, "
                "and raise maintenance tickets.")

    # ── helpers ───────────────────────────────────────────────────────────────

    def _run_nlu(self, user_text: str) -> dict:
        sys_msg = (
            f"Extract JSON: intent, entities, missing, out_of_scope, "
            f"requires_confirmation.\nSESSION_DATE: {self.session_date}"
        )
        messages = [{"role": "system", "content": sys_msg},
                    {"role": "user",   "content": user_text}]
        t0 = time.perf_counter()
        text, ptok, ctok = llm_call(messages, purpose="nlu")
        ms = (time.perf_counter() - t0) * 1000
        self.call_log.append({"stage": "Understand", "purpose": "nlu",
                               "prompt_tokens": ptok, "completion_tokens": ctok,
                               "latency_ms": ms})
        try:
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            return {"intent": "unknown", "entities": {}, "out_of_scope": False}

    def _call(self, name: str, args: dict) -> str:
        fn = TOOLS.get(name)
        if fn is None:
            return f"Tool {name!r} not found."
        ctx = ToolCtx(conn=self.conn, account_id=self.account_id,
                      member_id=self.member_id, session_date=self.session_date)
        try:
            result: ToolResult = fn(ctx, args)
            return result.message
        except ToolError as e:
            return f"Input problem: {e}"
        except Exception as e:
            return f"Error: {e}"
