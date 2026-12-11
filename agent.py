"""
agent.py — Core ReAct Agent
Task 1: Multi-step reasoning loop
Group 110 | Variant V03 | AIMLCZG521

Each turn follows five stages:
  Understand  — NLU call; merge entities into session slots
  Plan/Think  — ReAct call; decide next action
  Act         — execute the chosen tool
  Observe     — record tool result in scratchpad
  Respond     — surface the final answer (or loop up to MAX_STEPS)

Write tools require explicit confirmation before execution (Task 3c).
Pending state survives restart via pending_actions table (Task 3d).

Author: Member 2
"""
from __future__ import annotations

import json
import re
import time
from datetime import date
from typing import Any

from db.database import get_conn
from llm import call as llm_call
from memory.store import MemoryStore
from mock_brain import _resolve_date, _parse_times
from pending import pending_clear, pending_load, pending_save
from tools.base import ToolCtx, ToolError, ToolResult, _fmt_time
from tools.facilities import TOOLS
from tokens import fit_prompt

_AFFIRM = re.compile(
    r"^\s*(?:yes|yep|yup|yeah|sure|sure thing|"
    r"ok|okay|k|confirm|confirmed|go ahead|"
    r"do it|do that|please do|correct|that'?s right|"
    r"absolutely|definitely|of course|affirmative|"
    r"proceed|sounds good|great|perfect|fine|"
    r"alright|all right|why not|"
    r"yes,?\s+please|yes,?\s+go ahead)"
    r"[.!]?\s*$",
    re.I
)
_DENY = re.compile(
    r"\b(no|nope|nah|don'?t|dont|cancel that|stop|never mind|nevermind|"
    r"not now|actually no|hold on|skip it|abort|negative|no thanks|"
    r"wait|on second thought|forget it|leave it)\b", re.I
)

MAX_STEPS = 5
# Per-call planning budget, separate from session-level usage accounting.
PLANNER_CONTEXT_TOKENS = 8_192
PLANNER_REPLY_RESERVE = 512


# ── in-session history ────────────────────────────────────────────────────────

class _History:
    def __init__(self, maxlen: int = 20):
        self._turns: list[dict] = []
        self._max = maxlen

    def add(self, role: str, content: str) -> None:
        self._turns.append({"role": role, "content": content})
        if len(self._turns) > self._max:
            self._turns.pop(0)

    def messages(self) -> list[dict]:
        return list(self._turns)


# ── agent ─────────────────────────────────────────────────────────────────────

class Agent:
    """
    ReAct agent for the office facilities desk.

    Parameters
    ----------
    conn         : SQLite connection (use db.database.get_conn)
    account_id   : shared account for the team (default ACC-100)
    member_id    : caller's member id  (default MEM-1)
    session_date : YYYY-MM-DD used for relative date resolution
    session_id   : optional session label for logging
    """

    def __init__(
        self,
        conn,
        *,
        account_id:   str = "ACC-100",
        member_id:    str = "MEM-1",
        session_date: str = "",
        session_id:   str = "S-1",
    ):
        self.conn         = conn
        self.account_id   = account_id
        self.member_id    = member_id
        self.session_date = session_date or date.today().isoformat()
        self.session_id   = session_id
        self.turn         = 0
        self.slots:  dict = {}
        self.mem          = MemoryStore(conn, account_id, member_id)
        self.history      = _History()
        self.call_log: list[dict] = []
        self.pending: dict | None = pending_load(conn, account_id, member_id)

    # ── public ────────────────────────────────────────────────────────────────

    def handle_turn(self, user_text: str) -> str:
        self.turn += 1
        self.history.add("user", user_text)

        # Pending confirmation always takes priority over new intent.
        if self.pending:
            reply = self._resolve_pending(user_text)
            if reply is not None:
                self.history.add("assistant", reply)
                return reply

        # Resolve AM/PM clarification from a previous bare-number turn.
        if "_time_ambiguous" in self.slots:
            return self._finish(self._resolve_time_ambiguity(user_text))

        # Understand
        nlu = self._run_nlu(user_text)
        new_entities = nlu.get("entities", {})

        previous_intent = self.slots.get("_pending_intent")
        current_intent = nlu.get("intent", "unknown")

        # Start a clean modification workflow.
        if (
            current_intent == "modify_booking"
            and previous_intent != "modify_booking"
        ):
            self.slots.clear()

        # Clear stale modification details when switching
        # to another recognised intent.
        elif (
            previous_intent == "modify_booking"
            and current_intent not in (
                "modify_booking", "unknown"
            )
        ):
            self.slots.clear()

        self.slots.update(new_entities)
        # Normalise entity key variants that live LLMs (Qwen, Gemini) return
        for alias, canon in (("start_time", "start"), ("end_time", "end"),
                             ("room_name", "room"), ("issue", "description")):
            if alias in self.slots and canon not in self.slots:
                self.slots[canon] = self.slots.pop(alias)
        self._normalize_slots()  # Fix B: coerce natural-language dates/times to ISO

        # Fallback: bare-number replies like "10 11" after being asked for times.
        # _parse_times requires context words (at/from/am/pm) so it misses these.
        _bare_time_parsed = False
        if "start" not in self.slots or "end" not in self.slots:
            _needs_time = (
                self.slots.get("_pending_intent") in ("check_availability", "book_room")
                or ("date" in self.slots and nlu.get("intent") == "unknown")
            )
            if _needs_time:
                _s, _e = _parse_times(user_text)
                if not _s:
                    _nums = re.findall(r"\b(\d{1,2})\b", user_text)
                    if len(_nums) >= 2:
                        _h1, _h2 = int(_nums[0]), int(_nums[1])
                        if 0 <= _h1 < 24 and 0 <= _h2 < 24 and _h1 < _h2:
                            _s, _e = f"{_h1:02d}:00", f"{_h2:02d}:00"
                            _bare_time_parsed = _h1 < 12  # ambiguous only when could be AM or PM
                if _s and "start" not in self.slots:
                    self.slots["start"] = _s
                if _e and "end" not in self.slots:
                    self.slots["end"] = _e

        # Ticket: carry room as location if location is missing
        if nlu.get("intent") == "raise_ticket":
            if "room" in self.slots and "location" not in self.slots:
                self.slots["location"] = self.slots["room"]
            if "description" not in self.slots and len(user_text) >= 8:
                self.slots["description"] = user_text.strip()

        # Slot-fill continuation: if intent is unknown, try to resume a remembered
        # pending intent — but only when the user's reply looks like the missing slot,
        # not when they switched to a different topic.
        intent = nlu.get("intent", "unknown")
        if intent == "unknown":
            pending = self.slots.get("_pending_intent")
            if pending == "book_room":
                # Continue booking slot-fill unconditionally (bare dates/times look
                # like "unknown" intent to the NLU).
                intent = "book_room"
                nlu["intent"] = intent
            elif pending == "cancel_booking":
                # Continue cancel flow only when a booking ID
                # is explicitly supplied.
                if re.search(
                    r"\bBK-[0-9a-fA-F]{8}\b",
                    user_text,
                    re.I
                ):
                    intent = "cancel_booking"
                    nlu["intent"] = intent
                else:
                    self.slots.pop("_pending_intent", None)

            elif pending == "modify_booking":
                # Continue the existing modification workflow.
                intent = "modify_booking"
                nlu["intent"] = intent
                nlu["requires_confirmation"] = True

            elif pending == "raise_ticket":
                # Continue ticket slot-fill when reply looks like a location or
                # problem description (short phrase, no question mark, no verb "show/list/what").
                looks_like_slot = (
                    len(user_text.split()) <= 10
                    and not re.search(r"\b(show|list|what|do i|my|have|check)\b", user_text, re.I)
                )
                if looks_like_slot:
                    intent = "raise_ticket"
                    nlu["intent"] = intent
                else:
                    self.slots.pop("_pending_intent", None)
            elif pending == "check_availability":
                # Bare times ("10 11") look like unknown intent — continue anyway.
                intent = "check_availability"
                nlu["intent"] = intent
            elif all(k in self.slots for k in ("date", "start", "end")):
                intent = "check_availability"
                nlu["intent"] = intent
            elif "booking_id" in new_entities:
                return self._finish(
                    "Would you like to modify or cancel "
                    "this booking? Please specify."
                )
        # Remember actionable intents so follow-up slot fills stay on track
        if intent in ("book_room", "cancel_booking", "modify_booking", "raise_ticket", "check_availability"):
            self.slots["_pending_intent"] = intent
        # Clear remembered intent once all required slots are present
        if (self.slots.get("_pending_intent") in ("book_room", "check_availability")
                and all(k in self.slots for k in ("date", "start", "end"))):
            self.slots.pop("_pending_intent", None)
        if intent == "recall_memory":
            return self._finish(self.mem.recall_text())
        if intent == "save_preference":
            return self._finish(self._propose_save(user_text))
        if intent == "forget_memory":
            return self._finish(self._do_forget(user_text))

        # Plan → Act → Observe → Respond
        reply = self._react_loop(nlu, user_text)
        if _bare_time_parsed and self.slots.get("start") and self.slots.get("end"):
            return self._finish(self._ask_ampm_clarification())
        return self._finish(reply)

    # ── Understand ────────────────────────────────────────────────────────────

    def _run_nlu(self, user_text: str) -> dict:
        sys_msg = (
            f"Extract intent and entities from the user message. "
            f"Return ONLY valid JSON with keys: intent, entities, missing, out_of_scope, requires_confirmation.\n"
            f"Valid intents: check_availability, book_room, "
            f"cancel_booking, modify_booking, raise_ticket, "
            f"list_bookings, room_info, recall_memory, forget_memory, save_preference, smalltalk, out_of_scope.\n"
            f"Dates must be YYYY-MM-DD (resolve 'tomorrow', 'next Monday' etc. relative to SESSION_DATE).\n"
            f"Times must be HH:MM 24h format.\n"
            f"SESSION_DATE: {self.session_date}"
        )
        messages = [{"role": "system", "content": sys_msg},
                    {"role": "user",   "content": user_text}]
        t0 = time.perf_counter()
        text, ptok, ctok = llm_call(messages, purpose="nlu")
        ms = (time.perf_counter() - t0) * 1000
        self._log("Understand", "nlu", ptok, ctok, ms)
        return self._parse_json(text, fallback={
            "intent": "unknown", "entities": {}, "missing": [], "out_of_scope": False
        })

    # ── Plan ──────────────────────────────────────────────────────────────────

    # Aliases for tool names a real LLM might hallucinate
    _TOOL_ALIASES: dict[str, str] = {
        "search_rooms":           "check_room_availability",
        "find_rooms":             "check_room_availability",
        "room_availability":      "check_room_availability",
        "get_room_availability":  "check_room_availability",
        "check_availability":     "check_room_availability",
        "list_bookings":          "list_my_bookings",
        "get_bookings":           "list_my_bookings",
        "my_bookings":            "list_my_bookings",
        "room_info":              "get_room_info",
        "get_room_details":       "get_room_info",
        "room_details":           "get_room_info",
        "make_booking":           "book_room",
        "create_booking":         "book_room",
        "reserve_room":           "book_room",
        "delete_booking":         "cancel_booking",
        "remove_booking":         "cancel_booking",
        "submit_ticket":          "raise_maintenance_ticket",
        "create_ticket":          "raise_maintenance_ticket",
        "raise_ticket":           "raise_maintenance_ticket",
        "log_ticket":             "raise_maintenance_ticket",
        "maintenance_ticket":     "raise_maintenance_ticket",
        "update_booking":         "modify_booking",
        "reschedule_booking":     "modify_booking",
        "change_booking":         "modify_booking",
    }

    def _decide(self, nlu: dict, scratchpad: list, user_text: str) -> dict:
        state = json.dumps({
            "nlu": nlu,
            # Exclude internal housekeeping keys so LLM doesn't see _pending_intent
            "slots": {k: v for k, v in self.slots.items() if not k.startswith("_")},
            "scratchpad": scratchpad,
            "raw_user": user_text,
            "session_date": self.session_date,
        })
        tool_desc = (
            "check_room_availability (find free rooms), "
            "list_my_bookings (show my reservations), "
            "get_room_info (room details), "
            "book_room (reserve a room), "
            "modify_booking (change an existing booking's "
            "room, date or time; requires booking_id), "
            "cancel_booking (cancel a booking), "
            "raise_maintenance_ticket (report a facility issue)"
        )
        sys_p = (
            "You are ServiceMate, an office facilities assistant.\n"
            f"Available tools: {tool_desc}\n"
            "Rules:\n"
            "1. CRITICAL — write tools (book_room, modify_booking, cancel_booking,"
            " raise_maintenance_ticket): call the tool directly."
            " NEVER use ask_user for confirmation. The system handles yes/no automatically."
            " Your only job is to call the tool; it will return a confirmation prompt.\n"
            "2. Tool errors: when a tool call fails (ok=false), relay the exact error"
            " message verbatim in your final answer (e.g. 'not yours', 'no booking found').\n"
            "3. Reply wording: availability→'free'; book success→'booked';"
            " cancel success→'cancelled'; ticket success→'ticket';"
            " conflict at confirmation→say 'no longer free' and 'nothing was changed';"
            " out-of-scope→include 'facilities'; memory saved→'remember';"
            " booking list→always include the room name.\n"
            "4. After a conflict or failed booking, re-booking a different room is a fresh"
            " request — call book_room again with the new room details.\n"
            'Reply ONLY with JSON: {"thought":"...","tool":"name or null",'
            '"args":{},"ask_user":"question or null","final":"answer or null"}'
        )
        messages = ([{"role": "system", "content": sys_p}]
                    + self.history.messages()[:-1]
                    + [{"role": "user", "content": state}])
        messages = fit_prompt(messages, PLANNER_CONTEXT_TOKENS, PLANNER_REPLY_RESERVE)
        if messages is None:
            return {"final": "This request has too much detail to process at once. "
                             "Could you narrow it to one booking, ticket, or date range?"}
        t0 = time.perf_counter()
        text, ptok, ctok = llm_call(messages, purpose="react")
        ms = (time.perf_counter() - t0) * 1000
        self._log("Plan", "react", ptok, ctok, ms)
        return self._parse_json(text, fallback={
            "final": "Sorry, I had trouble there. Could you rephrase?"
        })

    # ── ReAct loop ────────────────────────────────────────────────────────────

    _SLOT_LABELS = {
        "date": "which date",
        "start": "what start time",
        "end": "what end time",
    }

    def _react_loop(self, nlu: dict, user_text: str) -> str:
        # Guard: enforce required slots before hitting the LLM so real LLMs
        # (Groq, Gemini) cannot hallucinate default values for missing fields.
        intent = nlu.get("intent", "unknown")
        if intent in ("book_room", "check_availability"):
            missing = [f for f in ("date", "start", "end") if not self.slots.get(f)]
            if missing:
                return "Could you tell me " + ", ".join(
                    self._SLOT_LABELS.get(f, f) for f in missing
                ) + "?"
        elif intent == "cancel_booking":
            if not self.slots.get("booking_id"):
                return "Which booking ID should I cancel?"

        elif intent == "modify_booking":
            if not self.slots.get("booking_id"):
                return "Which booking ID would you like to modify?"
        elif intent == "raise_ticket" and not self.slots.get("location"):
            return "Which room or area is affected?"

        scratchpad: list[dict] = []
        failed: set[str]       = set()
        for _ in range(MAX_STEPS):
            step = self._decide(nlu, scratchpad, user_text)
            if step.get("ask_user"):
                return step["ask_user"]
            if step.get("final") is not None:
                return step["final"]
            tool_name = step.get("tool")
            if not tool_name:
                return "Could you give me a bit more detail?"

            # Resolve aliases before enforcing confirmation.
            tool_name = self._TOOL_ALIASES.get(tool_name, tool_name)
            tool_args = dict(step.get("args") or {})

            # Normalise arg-key variants that live LLMs return
            for alias, canon in (("start_time", "start"), ("end_time", "end"),
                                  ("room_name", "room"), ("issue", "description")):
                if alias in tool_args and canon not in tool_args:
                    tool_args[canon] = tool_args.pop(alias)

            # Never trust LLM-generated confirmation for write tools.
            if tool_name in (
                "book_room",
                "modify_booking",
                "cancel_booking",
                "raise_maintenance_ticket",
            ):
                tool_args["confirm"] = False

            sig = f"{tool_name}:{sorted(tool_args.items())}"
            if sig in failed:
                last = scratchpad[-1].get("message", "I couldn't complete that.")
                return f"{last} Could you adjust the details?"

            result = self._run_tool(tool_name, tool_args)
            if result is None:
                scratchpad.append({"tool": tool_name, "ok": False,
                                   "message": "unknown tool"})
                failed.add(sig)
                continue
            # Confirmation gate: pause before any write.
            if result.needs_confirmation:
                self.pending = {
                    "kind": "tool",
                    "description": result.confirmation_preview,
                    "tool": tool_name,
                    "args": {**tool_args, "confirm": True},
                }
                pending_save(self.conn, self.account_id,
                             self.member_id, self.pending)
                return f"{result.confirmation_preview} Shall I go ahead? (yes/no)"
            scratchpad.append({"tool": tool_name, "ok": result.ok,
                               "message": result.message, "data": result.data})
            if not result.ok:
                failed.add(sig)
        last = scratchpad[-1].get("message", "") if scratchpad else ""
        return last or "I couldn't complete that in time."

    # ── Act ───────────────────────────────────────────────────────────────────

    def _run_tool(self, name: str, args: dict) -> ToolResult | None:
        # Resolve hallucinated tool names to canonical names
        name = self._TOOL_ALIASES.get(name, name)
        fn = TOOLS.get(name)
        if fn is None:
            return None
        ctx = ToolCtx(conn=self.conn, account_id=self.account_id,
                      member_id=self.member_id, session_date=self.session_date)
        try:
            return fn(ctx, args)
        except ToolError as e:
            return ToolResult(ok=False, message=f"Input problem: {e}")
        except Exception as e:
            return ToolResult(ok=False, message=f"Tool error: {e}")

    # ── confirmation gate ─────────────────────────────────────────────────────

    def _resolve_pending(self, user_text: str) -> str | None:
        p = self.pending

        # NEW: Handle booking time amendments before yes/no.
        if (
            p.get("kind") == "tool"
            and self._TOOL_ALIASES.get(
                p.get("tool"), p.get("tool")
            ) == "book_room"
        ):
            times = re.findall(
                r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b"
                r"|\b\d{1,2}:\d{2}\b",
                user_text,
                re.I
            )

            if times or re.search(
                r"\b(?:change|update|adjust|reschedule|time|instead)\b",
                user_text,
                re.I
            ):
                # Block confirmation of the old slot until
                # a valid amendment has been provided.
                p.setdefault("payload", {})[
                    "time_revision_required"
                ] = True

                pending_save(
                    self.conn,
                    self.account_id,
                    self.member_id,
                    p
                )

                # Require both revised times.
                if len(times) != 2:
                    return (
                        "Please provide both new times, "
                        "e.g. 10 am to 10:30 am."
                    )

                start, end = _parse_times(
                    " to ".join(times)
                )

                # Validate the time range.
                if not start or not end or start >= end:
                    return (
                        "Invalid time range. "
                        "Please provide both new times."
                    )

                # Preserve the existing room and date.
                # Do not execute the booking yet.
                args = {
                    **p["args"],
                    "start": start,
                    "end": end,
                    "confirm": False
                }

                # Validate the revised booking.
                preview = self._run_tool(
                    "book_room", args
                )

                if (
                    not preview
                    or not preview.ok
                    or not preview.needs_confirmation
                ):
                    return (
                        preview.message
                        if preview
                        else "Unable to validate booking."
                    ) + " Please provide new times."

                # Check availability for the revised slot.
                free = self._run_tool(
                    "check_room_availability",
                    {
                        "date": args["date"],
                        "start": start,
                        "end": end
                    }
                )

                if not free or not free.ok:
                    return (
                        "Unable to check availability. "
                        "Please provide new times."
                    )

                if not any(
                    r["name"].lower()
                    == args["room"].lower()
                    for r in (free.data or [])
                ):
                    return (
                        "Room unavailable at the revised time. "
                        "Please provide new times."
                    )

                # Replace the old pending action.
                self.pending = {
                    **p,
                    "description": preview.confirmation_preview,
                    "args": {
                        **args,
                        "confirm": True
                    },
                    "payload": {}
                }

                # Persist the revised pending action.
                pending_save(
                    self.conn,
                    self.account_id,
                    self.member_id,
                    self.pending
                )

                # Synchronise conversation slots.
                self.slots.update({
                    "room": args["room"],
                    "date": args["date"],
                    "start": start,
                    "end": end
                })

                # Request fresh confirmation.
                return (
                    "I've updated your booking time. "
                    f"{preview.confirmation_preview} "
                    "Shall I go ahead? (yes/no)"
                )

        # Cancellation logic.
        if (
            _DENY.search(user_text)
            and not _AFFIRM.search(user_text)
        ):
            self.pending = None

            pending_clear(
                self.conn,
                self.account_id,
                self.member_id
            )

            self.slots.clear()

            return (
                "No problem, I won't do that. "
                "Anything else?"
            )

        # Execute only after explicit confirmation.
        if _AFFIRM.search(user_text):

            # NEW: Never approve the old booking if
            # a requested time amendment has failed.
            if p.get("payload", {}).get(
                "time_revision_required"
            ):
                return (
                    "Please provide valid new times "
                    "or say no to cancel."
                )

            # Keep room bookings recoverable until the idempotent tool returns.
            booking = p["kind"] == "tool" and self._TOOL_ALIASES.get(
                p["tool"], p["tool"]
            ) == "book_room"
            if not booking:
                pending_clear(self.conn, self.account_id, self.member_id)
                self.pending = None

            if p["kind"] == "save_pref":
                payload = p.get("payload", {})

                self.mem.save(
                    payload.get("key", "preference"),
                    payload.get("value", ""),
                    scope=payload.get("scope", "private")
                )

                self.slots.clear()

                return "Got it — I'll remember that."

            # Execute the confirmed action.
            result = self._run_tool(
                p["tool"], p["args"]
            )
            if booking:
                pending_clear(self.conn, self.account_id, self.member_id)
                self.pending = None

            self.slots.clear()

            if result and result.ok:
                return result.message

            return (
                result.message
                if result
                else "That didn't go through."
            ) + " Nothing was changed."

        return (
            f"Just to confirm: {p['description']} (yes/no)"
        )

    # ── AM/PM clarification helpers ───────────────────────────────────────────

    def _ask_ampm_clarification(self) -> str:
        """Ask the user whether bare parsed times are AM or PM, then wait."""
        start, end = self.slots["start"], self.slots["end"]
        h1, h2 = int(start[:2]), int(end[:2])
        pm_start = f"{(h1 + 12) % 24:02d}:{start[3:]}"
        pm_end   = f"{(h2 + 12) % 24:02d}:{end[3:]}"
        self.slots["_time_ambiguous"] = {
            "am_start": start, "am_end": end,
            "pm_start": pm_start, "pm_end": pm_end,
        }
        self.slots.pop("start", None)
        self.slots.pop("end", None)
        return (
            f"Just to confirm — did you mean {_fmt_time(start)} to {_fmt_time(end)}, "
            f"or {_fmt_time(pm_start)} to {_fmt_time(pm_end)}?"
        )

    def _resolve_time_ambiguity(self, user_text: str) -> str:
        """Pick AM or PM based on user reply, then run the pending intent."""
        ambig = self.slots.pop("_time_ambiguous")
        if re.search(r"\bpm\b", user_text, re.I):
            self.slots["start"] = ambig["pm_start"]
            self.slots["end"]   = ambig["pm_end"]
        else:
            self.slots["start"] = ambig["am_start"]
            self.slots["end"]   = ambig["am_end"]
        pending_intent = self.slots.get("_pending_intent", "check_availability")
        nlu = {"intent": pending_intent, "entities": {}, "missing": [], "out_of_scope": False}
        return self._react_loop(nlu, user_text)

    # ── memory helpers ────────────────────────────────────────────────────────

    def _propose_save(self, user_text: str) -> str:
        value = re.sub(
            r"^(please remember (our|that|my)|remember (our|that|my)|i prefer|"
            r"note that i|please note|note that|our)\s*",
            "", user_text.strip(), flags=re.I,
        ).strip(" .")
        shared = bool(re.search(r"\bour\b|shared|everyone|address|office",
                                user_text, re.I))
        scope = "shared" if shared else "private"
        self.pending = {
            "kind": "save_pref",
            "description": f'remember "{value}"',
            "payload": {"key": "preference", "value": value, "scope": scope},
        }
        pending_save(self.conn, self.account_id, self.member_id, self.pending)
        label = "for the whole account" if shared else "for you"
        return f'You said: "{value}". Shall I save this {label}? (yes/no)'

    def _do_forget(self, user_text: str) -> str:
        term = re.sub(r"^.*\bforget\b\s*", "", user_text, flags=re.I).strip(" .?")
        term = re.sub(r"^(my|that|about)\s+", "", term, flags=re.I).strip()
        removed = self.mem.forget_matching(term)
        return (f"Done — forgotten. ({removed} item(s) removed.)"
                if removed else "I didn't find anything matching that to forget.")

    # ── helpers ───────────────────────────────────────────────────────────────

    def _parse_json(self, text: str, fallback: dict) -> dict:
        """Extract the first valid JSON object from LLM output."""
        # Strip closed <think>...</think> blocks
        clean = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I).strip()
        # Strip unclosed <think> (truncated thinking)
        clean = re.sub(r"<think>.*$", "", clean, flags=re.S | re.I).strip()
        # Strip markdown code fences
        clean = re.sub(r"```(?:json)?\s*", "", clean).strip()
        # Try every { position so prose before JSON doesn't block extraction
        decoder = json.JSONDecoder()
        for idx, ch in enumerate(clean):
            if ch != "{":
                continue
            try:
                obj, _ = decoder.raw_decode(clean, idx)
                if isinstance(obj, dict):
                    return obj
            except (ValueError, json.JSONDecodeError):
                continue
        return fallback

    def _normalize_slots(self) -> None:
        """Normalize date/time slots that a real LLM may return as natural language."""
        if "date" in self.slots:
            d = str(self.slots["date"])
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", d):
                resolved = _resolve_date(d, self.session_date)
                if resolved:
                    self.slots["date"] = resolved
                else:
                    self.slots.pop("date", None)
        for key in ("start", "end"):
            if key in self.slots:
                t = str(self.slots[key])
                if not re.match(r"^\d{2}:\d{2}$", t):
                    parsed_s, parsed_e = _parse_times(t)
                    val = parsed_s if key == "start" else parsed_e
                    if val:
                        self.slots[key] = val
                    else:
                        self.slots.pop(key, None)

    def _log(self, stage: str, purpose: str,
             ptok: int, ctok: int, ms: float) -> None:
        self.call_log.append({
            "turn": self.turn, "stage": stage, "purpose": purpose,
            "prompt_tokens": ptok, "completion_tokens": ctok, "latency_ms": ms,
        })

    def _finish(self, reply: str) -> str:
        self.history.add("assistant", reply)
        return reply

    # ── debug surface ─────────────────────────────────────────────────────────

    @property
    def state(self):
        """Lightweight debug snapshot — used by the Streamlit UI."""
        from types import SimpleNamespace
        return SimpleNamespace(
            turn=self.turn,
            pending=self.pending,
            slots=dict(self.slots),
        )


# ── convenience factory ───────────────────────────────────────────────────────

def start_session(
    *,
    member_id: str,
    session_date: str,
    backend: str,
    conn,
    account_id: str = "ACC-100",
) -> Agent:
    """Create a fresh Agent for a Streamlit session."""
    import os
    os.environ["SERVICEMATE_LLM"] = backend
    return Agent(
        conn,
        account_id=account_id,
        member_id=member_id,
        session_date=session_date,
    )
