"""
app.py — Application Orchestration
Task 1: Agent Architecture (database + tools + ReAct agent)
Group 110 | Variant V03 | AIMLCZG521

Wires together:
  DATABASE  — SQLite schema (rooms, bookings, tickets, memory, pending)
  TOOLS     — 6 domain tools; write tools require explicit confirmation
  AGENT     — ReAct loop: Understand → Plan → Act → Observe → Respond
  MAIN      — interactive REPL entry point

Author: Dinesh B M (2025AA05364)
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from mock_brain import llm_call

# ═══════════════════════════════════════════════════════════════════════════════
# DATABASE
# ═══════════════════════════════════════════════════════════════════════════════

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY, label TEXT NOT NULL,
    office TEXT, floor TEXT, plan TEXT);

CREATE TABLE IF NOT EXISTS members (
    member_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, name TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS rooms (
    room_id TEXT PRIMARY KEY, name TEXT NOT NULL, floor TEXT NOT NULL,
    capacity INTEGER NOT NULL, has_vc INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, member_id TEXT NOT NULL,
    room_id TEXT NOT NULL, date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL,
    idem_key TEXT UNIQUE);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY, account_id TEXT NOT NULL, member_id TEXT NOT NULL,
    location TEXT NOT NULL, description TEXT NOT NULL, status TEXT NOT NULL,
    created_at TEXT NOT NULL, idem_key TEXT UNIQUE);

CREATE TABLE IF NOT EXISTS memory_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL, member_id TEXT,
    scope TEXT NOT NULL,
    key TEXT NOT NULL, value TEXT NOT NULL,
    updated_at TEXT NOT NULL, source TEXT);

CREATE TABLE IF NOT EXISTS memory_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL, member_id TEXT NOT NULL,
    date TEXT NOT NULL, kind TEXT NOT NULL, summary TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS pending_actions (
    account_id TEXT NOT NULL, member_id TEXT NOT NULL,
    kind TEXT NOT NULL, description TEXT NOT NULL,
    tool TEXT, args_json TEXT NOT NULL, payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (account_id, member_id));
"""

_SEED_ROOMS = [
    ("R-501", "Kestrel", "5", 4,  1),
    ("R-502", "Merlin",  "5", 8,  1),
    ("R-503", "Harrier", "5", 2,  0),
    ("R-601", "Osprey",  "6", 12, 1),
    ("R-602", "Kite",    "6", 6,  0),
]


def get_conn(path: str = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def reset_db(conn: sqlite3.Connection) -> None:
    for t in ("pending_actions", "memory_events", "memory_facts",
              "tickets", "bookings", "rooms", "members", "accounts"):
        conn.execute(f"DROP TABLE IF EXISTS {t}")
    conn.commit()
    conn.executescript(SCHEMA)
    conn.commit()


def seed(conn: sqlite3.Connection) -> None:
    conn.executemany("INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?)",
                     [("ACC-100", "Falcon Team",
                       "Bengaluru - Prestige Tech Park", "5", "standard")])
    conn.executemany("INSERT OR REPLACE INTO members VALUES (?,?,?)",
                     [("MEM-1", "ACC-100", "Aarav"),
                      ("MEM-2", "ACC-100", "Diya")])
    conn.executemany("INSERT OR REPLACE INTO rooms VALUES (?,?,?,?,?)", _SEED_ROOMS)
    conn.commit()


# ═══════════════════════════════════════════════════════════════════════════════
# TOOLS
# ═══════════════════════════════════════════════════════════════════════════════

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


class ToolError(Exception):
    """Bad input the agent should report to the user."""


@dataclass
class ToolCtx:
    conn:         Any
    account_id:   str
    member_id:    str
    session_date: str


@dataclass
class ToolResult:
    ok:                   bool
    message:              str
    data:                 Any  = None
    needs_confirmation:   bool = False
    confirmation_preview: str  = ""


# ── validators ────────────────────────────────────────────────────────────────

def _vdate(d: str) -> str:
    if not d or not _DATE_RE.match(d):
        raise ToolError(f"date must be YYYY-MM-DD, got {d!r}")
    try:
        datetime.strptime(d, "%Y-%m-%d")
    except ValueError:
        raise ToolError(f"{d!r} is not a real date")
    return d


def _vtime(t: str, label: str) -> str:
    if not t or not _TIME_RE.match(t):
        raise ToolError(f"{label} must be HH:MM 24h, got {t!r}")
    hh, mm = int(t[:2]), int(t[3:])
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ToolError(f"{label} is not a valid time: {t!r}")
    return t


def _overlaps(conn, room_id, date, start, end) -> bool:
    r = conn.execute(
        "SELECT COUNT(*) c FROM bookings WHERE room_id=? AND date=? AND status='booked'"
        " AND NOT (end <= ? OR start >= ?)", (room_id, date, start, end)).fetchone()
    return r["c"] > 0


def _idem(*parts) -> str:
    return ":".join(str(p) for p in parts)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ── read tools ────────────────────────────────────────────────────────────────

def check_room_availability(ctx: ToolCtx, args: dict) -> ToolResult:
    date  = _vdate(args.get("date", ""))
    start = _vtime(args.get("start", ""), "start")
    end   = _vtime(args.get("end",   ""), "end")
    if start >= end:
        raise ToolError("start must be before end")
    cap   = int(args.get("capacity") or 1)
    floor = args.get("floor")
    vc    = bool(args.get("needs_vc", False))

    q, p = "SELECT * FROM rooms WHERE capacity >= ?", [cap]
    if floor:
        q += " AND floor = ?";   p.append(str(floor))
    if vc:
        q += " AND has_vc = 1"
    rooms = ctx.conn.execute(q, p).fetchall()
    free  = [dict(r) for r in rooms
             if not _overlaps(ctx.conn, r["room_id"], date, start, end)]
    if not free:
        return ToolResult(ok=True,
                          message=f"No rooms free on {date} {start}–{end}.",
                          data=[])
    names = ", ".join(
        f"{r['name']} (cap {r['capacity']}, fl {r['floor']})" for r in free)
    return ToolResult(ok=True,
                      message=f"{len(free)} room(s) free: {names}",
                      data=free)


def list_my_bookings(ctx: ToolCtx, _args: dict) -> ToolResult:
    rows = ctx.conn.execute(
        "SELECT b.*, r.name AS room_name FROM bookings b "
        "JOIN rooms r ON r.room_id=b.room_id "
        "WHERE b.member_id=? AND b.status='booked' ORDER BY b.date, b.start",
        (ctx.member_id,)).fetchall()
    data = [dict(r) for r in rows]
    if not data:
        return ToolResult(ok=True, message="You have no active bookings.", data=[])
    desc = "; ".join(
        f"{r['booking_id']}: {r['room_name']} {r['date']} {r['start']}–{r['end']}"
        for r in data)
    return ToolResult(ok=True, message=f"Your bookings: {desc}", data=data)


def get_room_info(ctx: ToolCtx, args: dict) -> ToolResult:
    name = (args.get("room") or "").strip()
    if not name:
        raise ToolError("room name required")
    row = ctx.conn.execute(
        "SELECT * FROM rooms WHERE lower(name)=lower(?)", (name,)).fetchone()
    if not row:
        return ToolResult(ok=False, message=f"No room named {name!r}.")
    r = dict(row)
    return ToolResult(ok=True,
                      message=(f"{r['name']}: floor {r['floor']}, "
                               f"cap {r['capacity']}, "
                               f"VC={'yes' if r['has_vc'] else 'no'}"),
                      data=r)


# ── write tools ───────────────────────────────────────────────────────────────

def book_room(ctx: ToolCtx, args: dict) -> ToolResult:
    room_name = (args.get("room") or "").strip()
    date  = _vdate(args.get("date", ""))
    start = _vtime(args.get("start", ""), "start")
    end   = _vtime(args.get("end",   ""), "end")
    if start >= end:
        raise ToolError("start must be before end")
    if not room_name:
        raise ToolError("room name required")
    room = ctx.conn.execute(
        "SELECT * FROM rooms WHERE lower(name)=lower(?)", (room_name,)).fetchone()
    if room is None:
        raise ToolError(f"no room named {room_name!r}")

    preview = f"Book {room['name']} on {date} {start}–{end} for you."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)

    key = _idem(ctx.member_id, "book", room["room_id"], date, start, end)
    ex  = ctx.conn.execute(
        "SELECT booking_id, status FROM bookings WHERE idem_key=?",
        (key,)).fetchone()
    if ex and ex["status"] == "booked":
        return ToolResult(ok=True,
                          message=f"Already booked ({ex['booking_id']}).",
                          data={"booking_id": ex["booking_id"], "duplicate": True})
    if _overlaps(ctx.conn, room["room_id"], date, start, end):
        return ToolResult(ok=False,
                          message=f"{room['name']} is no longer free for {date} {start}–{end}.")
    bid = "BK-" + uuid.uuid4().hex[:8]
    ctx.conn.execute(
        "INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?)",
        (bid, ctx.account_id, ctx.member_id, room["room_id"],
         date, start, end, "booked", _now(), key))
    ctx.conn.execute(
        "INSERT INTO memory_events VALUES (NULL,?,?,?,?,?)",
        (ctx.account_id, ctx.member_id, date, "booking",
         f"Booked {room['name']} {start}–{end}"))
    ctx.conn.commit()
    return ToolResult(ok=True,
                      message=f"Booked {room['name']} on {date} {start}–{end}. Ref {bid}.",
                      data={"booking_id": bid})


def cancel_booking(ctx: ToolCtx, args: dict) -> ToolResult:
    bid = (args.get("booking_id") or "").strip()
    if not bid:
        raise ToolError("booking_id required")
    row = ctx.conn.execute(
        "SELECT * FROM bookings WHERE booking_id=? COLLATE NOCASE",
        (bid,)).fetchone()
    if row is None:
        raise ToolError(f"no booking {bid!r}")
    if row["member_id"] != ctx.member_id:
        return ToolResult(ok=False, message=f"Booking {bid} is not yours.")
    if row["status"] != "booked":
        return ToolResult(ok=True,
                          message=f"Booking {bid} is already {row['status']}.")
    preview = f"Cancel booking {bid}."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)
    ctx.conn.execute(
        "UPDATE bookings SET status='cancelled' WHERE booking_id=?",
        (row["booking_id"],))
    ctx.conn.commit()
    return ToolResult(ok=True, message=f"Cancelled booking {bid}.",
                      data={"booking_id": bid})


def raise_maintenance_ticket(ctx: ToolCtx, args: dict) -> ToolResult:
    location    = (args.get("location") or "").strip()
    description = (args.get("description") or "").strip()
    if not location:
        raise ToolError("location required")
    if len(description) < 3:
        raise ToolError("please describe the issue (at least 3 chars)")
    preview = f"Raise ticket for {location}: {description!r}."
    if not args.get("confirm"):
        return ToolResult(ok=True, needs_confirmation=True,
                          confirmation_preview=preview, message=preview)
    key = _idem(ctx.member_id, "ticket", location, description, ctx.session_date)
    ex  = ctx.conn.execute(
        "SELECT ticket_id FROM tickets WHERE idem_key=?", (key,)).fetchone()
    if ex:
        return ToolResult(ok=True,
                          message=f"Ticket already open ({ex['ticket_id']}).",
                          data={"ticket_id": ex["ticket_id"], "duplicate": True})
    tid = "TK-" + uuid.uuid4().hex[:8]
    ctx.conn.execute(
        "INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)",
        (tid, ctx.account_id, ctx.member_id, location,
         description, "open", _now(), key))
    ctx.conn.execute(
        "INSERT INTO memory_events VALUES (NULL,?,?,?,?,?)",
        (ctx.account_id, ctx.member_id, ctx.session_date, "ticket",
         f"Raised ticket for {location}"))
    ctx.conn.commit()
    return ToolResult(ok=True,
                      message=f"Raised ticket {tid} for {location}.",
                      data={"ticket_id": tid})


TOOLS: dict[str, Any] = {
    "check_room_availability":  check_room_availability,
    "list_my_bookings":         list_my_bookings,
    "get_room_info":            get_room_info,
    "book_room":                book_room,
    "cancel_booking":           cancel_booking,
    "raise_maintenance_ticket": raise_maintenance_ticket,
}


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT
# ═══════════════════════════════════════════════════════════════════════════════

_AFFIRM = re.compile(
    r"\b(yes|yep|yeah|sure|ok|okay|confirm|go ahead|do it|please do|correct)\b", re.I)
_DENY = re.compile(
    r"\b(no|nope|don't|dont|cancel that|stop|never mind|nevermind)\b", re.I)

MAX_STEPS = 5


def _load_prompt(version: int = 2) -> str:
    from pathlib import Path
    p = Path(__file__).parent / "prompts" / f"system_prompt_v{version}.txt"
    return p.read_text() if p.exists() else ""


# ── in-memory history stub ────────────────────────────────────────────────────

class _MemoryStub:
    def __init__(self):
        self._turns: list[dict] = []

    def add(self, role: str, content: str) -> None:
        self._turns.append({"role": role, "content": content})
        if len(self._turns) > 20:
            self._turns.pop(0)

    def messages(self) -> list[dict]:
        return list(self._turns)

    def recall_text(self) -> str:
        return "(Long-term memory module — Task 4)"

    def retrieve(self, _query: str) -> list[dict]:
        return []

    def visible(self) -> list[dict]:
        return []

    def save(self, key: str, value: str, *, scope: str, **_) -> dict:
        return {"action": "skipped", "key": key, "scope": scope}

    def forget(self, _key: str) -> int:
        return 0


# ── pending persistence ───────────────────────────────────────────────────────

def _pending_save(conn, account_id, member_id, p: dict) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO pending_actions VALUES (?,?,?,?,?,?,?,?)",
        (account_id, member_id, p["kind"], p["description"],
         p.get("tool"), json.dumps(p.get("args", {})),
         json.dumps(p.get("payload", {})), _now()))
    conn.commit()


def _pending_load(conn, account_id, member_id) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pending_actions WHERE account_id=? AND member_id=?",
        (account_id, member_id)).fetchone()
    if row is None:
        return None
    return {"kind": row["kind"], "description": row["description"],
            "tool": row["tool"],
            "args":    json.loads(row["args_json"]),
            "payload": json.loads(row["payload_json"])}


def _pending_clear(conn, account_id, member_id) -> None:
    conn.execute(
        "DELETE FROM pending_actions WHERE account_id=? AND member_id=?",
        (account_id, member_id))
    conn.commit()


# ── agent class ───────────────────────────────────────────────────────────────

class Agent:
    """
    ReAct agent for the office facilities desk.

    Each turn follows: Understand → Plan → Act → Observe → Respond
    Write operations are gated behind explicit user confirmation (Task 3c).
    Pending state survives restart via pending_actions table (Task 3d).
    """

    def __init__(self, conn, *,
                 account_id:   str = "ACC-100",
                 member_id:    str = "MEM-1",
                 session_date: str = "2026-01-15",
                 session_id:   str = "S-1"):
        self.conn         = conn
        self.account_id   = account_id
        self.member_id    = member_id
        self.session_date = session_date
        self.session_id   = session_id
        self.turn         = 0
        self.slots:  dict = {}
        self.mem          = _MemoryStub()
        self.call_log: list[dict] = []
        self.pending: dict | None = _pending_load(conn, account_id, member_id)
        self._system_prompt = _load_prompt(2)

    # ── public ────────────────────────────────────────────────────────────────

    def handle_turn(self, user_text: str) -> str:
        self.turn += 1
        self.mem.add("user", user_text)

        if self.pending:
            reply = self._resolve_pending(user_text)
            if reply is not None:
                self.mem.add("assistant", reply)
                return reply

        # Understand
        nlu = self._run_nlu(user_text)
        self.slots.update(nlu.get("entities", {}))
        if nlu.get("intent") == "raise_ticket":
            if "room" in self.slots and "location" not in self.slots:
                self.slots["location"] = self.slots["room"]
            if "description" not in self.slots and len(user_text) >= 8:
                self.slots["description"] = user_text.strip()

        intent = nlu.get("intent", "unknown")
        if intent == "recall_memory":
            return self._finish(self.mem.recall_text())
        if intent == "save_preference":
            return self._finish(self._propose_save(user_text))
        if intent == "forget_memory":
            return self._finish(self._do_forget(user_text))

        return self._finish(self._react_loop(nlu, user_text))

    # ── Understand ────────────────────────────────────────────────────────────

    def _run_nlu(self, user_text: str) -> dict:
        sys_msg = (f"Extract JSON: intent, entities, missing, out_of_scope, "
                   f"requires_confirmation.\nSESSION_DATE: {self.session_date}")
        messages = [{"role": "system", "content": sys_msg},
                    {"role": "user",   "content": user_text}]
        t0 = time.perf_counter()
        text, ptoks, ctoks = llm_call(messages, purpose="nlu")
        ms = (time.perf_counter() - t0) * 1000
        self.call_log.append({"turn": self.turn, "stage": "Understand",
                               "purpose": "nlu",
                               "prompt_tokens": ptoks,
                               "completion_tokens": ctoks, "latency_ms": ms})
        try:
            return json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            return {"intent": "unknown", "entities": {}, "missing": [],
                    "out_of_scope": False}

    # ── Plan / Think ──────────────────────────────────────────────────────────

    def _decide(self, nlu: dict, scratchpad: list, user_text: str) -> dict:
        mem_facts = self.mem.retrieve(user_text)
        mem_text  = ("Known facts: " + "; ".join(
            f"{f['key']}={f['value']}" for f in mem_facts)) if mem_facts else ""
        state = json.dumps({"nlu": nlu, "slots": self.slots,
                            "scratchpad": scratchpad, "raw_user": user_text,
                            "session_date": self.session_date})
        sys_p = (f"{self._system_prompt}\n{mem_text}\n"
                 "Available tools: " + ", ".join(TOOLS) +
                 ", __recall__, __save_pref__, __forget__\n"
                 'Reply ONLY with JSON: {"thought":str,"tool":str|null,'
                 '"args":object,"ask_user":str|null,"final":str|null}')
        messages = ([{"role": "system", "content": sys_p}]
                    + self.mem.messages()[:-1]
                    + [{"role": "user", "content": state}])
        t0 = time.perf_counter()
        text, ptoks, ctoks = llm_call(messages, purpose="react")
        ms = (time.perf_counter() - t0) * 1000
        self.call_log.append({"turn": self.turn, "stage": "Plan",
                               "purpose": "react",
                               "prompt_tokens": ptoks,
                               "completion_tokens": ctoks, "latency_ms": ms})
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
            if tool_name.startswith("__"):
                return self._virtual_tool(tool_name, user_text)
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
            if result.needs_confirmation:
                self.pending = {"kind": "tool",
                                "description": result.confirmation_preview,
                                "tool": tool_name,
                                "args": {**(step.get("args") or {}), "confirm": True}}
                _pending_save(self.conn, self.account_id,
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
            _pending_clear(self.conn, self.account_id, self.member_id)
            return "No problem, I won't do that. Anything else?"
        if _AFFIRM.search(user_text):
            self.pending = None
            _pending_clear(self.conn, self.account_id, self.member_id)
            if p["kind"] == "save_pref":
                res = self.mem.save(p["payload"]["key"], p["payload"]["value"],
                                    scope=p["payload"]["scope"])
                self.slots.clear()
                return f"Got it — I'll remember that ({res['action']})."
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
            "", user_text.strip(), flags=re.I).strip(" .")
        shared = bool(re.search(
            r"\bour\b|shared|everyone|address|office", user_text, re.I))
        scope = "shared" if shared else "private"
        key   = "office" if re.search(r"office|address", user_text, re.I) \
                else "preference"
        self.pending = {"kind": "save_pref",
                        "description": f'remember "{value}"',
                        "payload": {"key": key, "value": value, "scope": scope}}
        _pending_save(self.conn, self.account_id, self.member_id, self.pending)
        label = "for the whole account" if shared else "for you"
        return f'You said: "{value}". Shall I save this {label}? (yes/no)'

    def _do_forget(self, user_text: str) -> str:
        term = re.sub(r"^.*\bforget\b\s*", "", user_text, flags=re.I).strip(" .?")
        term = re.sub(r"^(my|that|about)\s+", "", term, flags=re.I).strip()
        removed = sum(
            self.mem.forget(f["key"]) for f in self.mem.visible()
            if term and (term.lower() in f["key"].lower()
                         or term.lower() in f["value"].lower()))
        return (f"Done — forgotten. ({removed} item(s) removed.)"
                if removed else "I didn't find anything matching that to forget.")

    def _virtual_tool(self, name: str, user_text: str) -> str:
        if name == "__recall__":    return self.mem.recall_text()
        if name == "__forget__":    return self._do_forget(user_text)
        if name == "__save_pref__": return self._propose_save(user_text)
        return "Okay."

    def _finish(self, reply: str) -> str:
        self.mem.add("assistant", reply)
        return reply


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN — interactive REPL
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    conn = get_conn(":memory:")
    reset_db(conn)
    seed(conn)
    agent = Agent(conn)
    print("ServiceMate  (type 'quit' to exit)\n")
    while True:
        try:
            utt = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not utt or utt.lower() in ("quit", "exit", "bye"):
            break
        print(f"Agent: {agent.handle_turn(utt)}\n")
