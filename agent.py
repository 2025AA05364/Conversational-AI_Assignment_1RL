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
from typing import Any

from db.database import get_conn
from mock_brain import llm_call
from pending import pending_clear, pending_load, pending_save
from tools.base import ToolCtx, ToolError, ToolResult
from tools.facilities import TOOLS

_AFFIRM = re.compile(
    r"\b(yes|yep|yeah|sure|ok|okay|confirm|go ahead|do it|please do|correct)\b", re.I
)
_DENY = re.compile(
    r"\b(no|nope|don't|dont|cancel that|stop|never mind|nevermind)\b", re.I
)

MAX_STEPS = 5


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
        session_date: str = "2026-01-15",
        session_id:   str = "S-1",
    ):
        self.conn         = conn
        self.account_id   = account_id
        self.member_id    = member_id
        self.session_date = session_date
        self.session_id   = session_id
        self.turn         = 0
        self.slots:  dict = {}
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

        # Understand
        nlu = self._run_nlu(user_text)
        self.slots.update(nlu.get("entities", {}))
        # Ticket: carry room as location if location is missing
        if nlu.get("intent") == "raise_ticket":
            if "room" in self.slots and "location" not in self.slots:
                self.slots["location"] = self.slots["room"]
            if "description" not in self.slots and len(user_text) >= 8:
                self.slots["description"] = user_text.strip()

        # Dispatch memory intents directly (no tool call needed).
        intent = nlu.get("intent", "unknown")
        if intent == "recall_memory":
            return self._finish("(Long-term memory module — Task 4)")
        if intent == "save_preference":
            return self._finish(self._propose_save(user_text))
        if intent == "forget_memory":
            return self._finish("(Forget not implemented in this module)")

        # Plan → Act → Observe → Respond
        return self._finish(self._react_loop(nlu, user_text))

    # ── Understand ────────────────────────────────────────────────────────────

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
        self._log("Understand", "nlu", ptok, ctok, ms)
        try:
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            return {"intent": "unknown", "entities": {}, "missing": [],
                    "out_of_scope": False}

    # ── Plan ──────────────────────────────────────────────────────────────────

    def _decide(self, nlu: dict, scratchpad: list, user_text: str) -> dict:
        state = json.dumps({
            "nlu": nlu, "slots": self.slots,
            "scratchpad": scratchpad, "raw_user": user_text,
            "session_date": self.session_date,
        })
        sys_p = (
            "You are ServiceMate, an office facilities assistant.\n"
            "Available tools: " + ", ".join(TOOLS) + "\n"
            'Reply ONLY with JSON: {"thought":str,"tool":str|null,'
            '"args":object,"ask_user":str|null,"final":str|null}'
        )
        messages = ([{"role": "system", "content": sys_p}]
                    + self.history.messages()[:-1]
                    + [{"role": "user", "content": state}])
        t0 = time.perf_counter()
        text, ptok, ctok = llm_call(messages, purpose="react")
        ms = (time.perf_counter() - t0) * 1000
        self._log("Plan", "react", ptok, ctok, ms)
        try:
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            return {"final": "Sorry, I had trouble there. Could you rephrase?"}

    # ── ReAct loop ────────────────────────────────────────────────────────────

    def _react_loop(self, nlu: dict, user_text: str) -> str:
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
            sig = f"{tool_name}:{sorted((step.get('args') or {}).items())}"
            if sig in failed:
                last = scratchpad[-1].get("message", "I couldn't complete that.")
                return f"{last} Could you adjust the details?"
            result = self._run_tool(tool_name, step.get("args") or {})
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
                    "args": {**(step.get("args") or {}), "confirm": True},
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
        if _DENY.search(user_text) and not _AFFIRM.search(user_text):
            self.pending = None
            pending_clear(self.conn, self.account_id, self.member_id)
            return "No problem, I won't do that. Anything else?"
        if _AFFIRM.search(user_text):
            self.pending = None
            pending_clear(self.conn, self.account_id, self.member_id)
            if p["kind"] == "save_pref":
                self.slots.clear()
                return "Got it — I'll remember that."
            result = self._run_tool(p["tool"], p["args"])
            self.slots.clear()
            if result and result.ok:
                return result.message
            return (result.message if result else "That didn't go through.") + \
                   " Nothing was changed."
        return f"Just to confirm: {p['description']} (yes/no)"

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

    # ── helpers ───────────────────────────────────────────────────────────────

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
