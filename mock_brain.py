"""
mock_brain.py — Mock LLM Implementation
Task 2: NLU (intent detection + entity extraction)
Group 110 | Variant V03 | AIMLCZG521

Provides two LLM backends through a single interface:

  mock   — deterministic rule-based engine; runs entirely offline;
            used for all evaluation so results are reproducible without
            an API key.  Zero cost.

  gemini — Google Gemini REST API; real language understanding.
           Set SERVICEMATE_LLM=gemini and GEMINI_API_KEY to enable.

Both backends expose:
  llm_call(messages, purpose)  → (text, prompt_tokens, completion_tokens)
  purpose is 'nlu' or 'react'

NLU supports 11 intents:
  check_availability, book_room, cancel_booking, raise_ticket,
  list_bookings, room_info, recall_memory, forget_memory,
  save_preference, smalltalk, out_of_scope

Author: Dinesh B M (2025AA05364)
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

_ROOM_NAMES = ("kestrel", "merlin", "harrier", "osprey", "kite")
_WEEKDAYS   = ["monday", "tuesday", "wednesday", "thursday",
               "friday", "saturday", "sunday"]


# ── token estimation ──────────────────────────────────────────────────────────

def _tok(text: str) -> int:
    """Rough token estimate: 1 token ≈ 4 chars."""
    return max(1, len(text) // 4)


# ── message helpers ───────────────────────────────────────────────────────────

def _session_date(messages: list[dict]) -> str:
    for m in messages:
        mm = re.search(r"SESSION_DATE:\s*(\d{4}-\d{2}-\d{2})",
                       m.get("content", ""))
        if mm:
            return mm.group(1)
    return datetime.utcnow().strftime("%Y-%m-%d")


def _last_user(messages: list[dict]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            return m.get("content", "")
    return ""


# ── date / time parsing ───────────────────────────────────────────────────────

def _resolve_date(text: str, session_date: str) -> str | None:
    base = datetime.strptime(session_date, "%Y-%m-%d")
    t    = text.lower()
    m    = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", t)
    if m:
        return m.group(1)
    if "day after tomorrow" in t:
        return (base + timedelta(days=2)).strftime("%Y-%m-%d")
    if "tomorrow" in t:
        return (base + timedelta(days=1)).strftime("%Y-%m-%d")
    if "today" in t:
        return base.strftime("%Y-%m-%d")
    if re.search(r"this month|current month|this week|current week", t):
        return base.strftime("%Y-%m-%d")
    # Named month: "in december", "in january 2027"
    months = ["january","february","march","april","may","june",
              "july","august","september","october","november","december"]
    for idx, mo in enumerate(months, 1):
        if mo in t:
            yr_m = re.search(r"\b(\d{4})\b", t)
            yr = int(yr_m.group(1)) if yr_m else base.year
            from datetime import date as _date
            import calendar
            last_day = calendar.monthrange(yr, idx)[1]
            # pick the first future day in that month, or the 1st
            if yr == base.year and idx == base.month:
                return base.strftime("%Y-%m-%d")
            return f"{yr:04d}-{idx:02d}-01"
    for i, wd in enumerate(_WEEKDAYS):
        if wd in t:
            delta = (i - base.weekday()) % 7 or 7
            return (base + timedelta(days=delta)).strftime("%Y-%m-%d")
    return None


def _to24(hour: int, ampm: str | None, minute: int = 0) -> str:
    if ampm == "pm" and hour != 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def _parse_times(text: str) -> tuple[str | None, str | None]:
    t = text.lower()
    times: list[str] = []
    for m in re.finditer(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t):
        if m.group(3) is None and m.group(2) is None:
            span = t[max(0, m.start() - 6): m.end() + 6]
            if not re.search(r"\b(at|from|to|pm|am|:|o'clock)\b", span):
                continue
        hour = int(m.group(1))
        if hour > 23:
            continue
        times.append(_to24(hour, m.group(3), int(m.group(2) or 0)))
    s = times[0] if times else None
    e = times[1] if len(times) > 1 else None
    if s and not e:
        hh, mm = int(s[:2]), int(s[3:])
        total  = hh * 60 + mm + 60
        e = f"{(total // 60) % 24:02d}:{total % 60:02d}"
    return s, e


# ── entity extraction ─────────────────────────────────────────────────────────

def extract_entities(text: str, session_date: str) -> dict:
    """Extract structured entities from raw user text."""
    t   = text.lower()
    ent: dict = {}

    d = _resolve_date(text, session_date)
    if d:
        ent["date"] = d

    t_t = re.sub(r"\d{4}-\d{2}-\d{2}", " ", t)

    # Remove booking references before parsing times.
    t_t = re.sub(
        r"\bbk-[0-9a-f]{8}\b",
        " ",
        t_t,
        flags=re.I
    )
    s, e = _parse_times(t_t)
    if s:
        ent["start"] = s
    if e:
        ent["end"] = e

    cap = (re.search(r"(\d+)\s*(people|persons?|seats?|pax)", t)
           or re.search(r"\bfor\s+(\d+)\b", t))
    if cap:
        ent["capacity"] = int(cap.group(1))

    fl = (re.search(r"floor\s*(\d+)", t)
          or re.search(r"(\d+)(?:st|nd|rd|th)\s*floor", t))
    if fl:
        ent["floor"] = fl.group(1)

    if re.search(r"\bvc\b|video\s*conf|video call", t):
        ent["needs_vc"] = True

    for r in _ROOM_NAMES:
        if r in t:
            ent["room"] = r.capitalize()
            break

    bk = re.search(r"\b(bk-[0-9a-f]{8})\b", t)
    if bk:
        ent["booking_id"] = "BK-" + bk.group(1)[3:]

    return ent


# ── intent detection ──────────────────────────────────────────────────────────

def detect_intent(text: str) -> str:
    """Map raw user text to one of 11 supported intents."""
    t = text.lower()

    # ── forget memory (before recall so "forget my preference" doesn't match "my preference") ─
    if re.search(
        r"\bforget\b|don't remember|stop remembering"
        r"|clear.*memory|delete.*preference|remove.*memory"
        r"|wipe.*preference|reset.*memory|erase.*memory",
        t,
    ):
        return "forget_memory"

    # ── recall memory ─────────────────────────────────────────────────────────
    if re.search(
        r"what do you (remember|know) about me|what do you remember"
        r"|recall.*preference|my (saved )?preference|what.*you know"
        r"|what (have i|did i) (tell|save|store)|do you remember"
        r"|what.*you.*saved|my (notes|settings|profile)",
        t,
    ):
        return "recall_memory"


    # ── save preference ─────────────────────
    if re.search(
        r"\bi prefer\b|remember that|please remember|note that i"
        r"|save (this|that|my)|note (this|that|down)|keep in mind"
        r"|don't forget that|always prefer|always (use|book|want)",
        t,
    ):
        return "save_preference"

    # ── modify booking (NEW) ────────────────
    if re.search(
        r"\b(modify|reschedule|change|update|move|amend)\b",
        t,
    ) and re.search(
        r"\b(bookings?|reservations?|time|date|slot)\b|\bbk-",
        t,
    ):
        return "modify_booking"

    # ── cancel booking ──────────────────────
    if re.search(
        r"\bcancel\b|remove.*booking|delete.*booking|undo.*booking"
        r"|don.?t need.*room|release.*room|free up.*room|drop.*booking",
        t,
    ):
        return "cancel_booking"

    # ── maintenance ticket ──────────────────

    if re.search(
        r"maintenance|broken|not working|not functioning|out of order"
        r"|leak(ing)?|flicker(ing)?|\bticket\b|ac is|projector"
        r"|something.*wrong|problem with|issue with|need.*repair"
        r"|fix the|report.*problem|needs? attention|fault|malfunction"
        r"|damaged|doesn.?t work|stopped working|light.*out|no (power|water|ac|heat)",
        t,
    ):
        return "raise_ticket"

    # ── list bookings (before book_room so "what did i book" lands here) ─────
    if re.search(
        r"my bookings|what have i booked|what did i book|list.*booking|show.*booking"
        r"|booking.*i have|what.*booking|all.*booking|my reservations"
        r"|do i have.*booking|upcoming.*room|my meetings"
        r"|any (active )?booking|rooms? (i.ve |i )(booked|reserved)"
        r"|what (all |else )?do i have|show.*i have|rooms? i have",
        t,
    ):
        return "list_bookings"

    # ── book room ─────────────────────────────────────────────────────────────
    if re.search(
        r"\bbook\b|reserve|schedule.*room|grab.*room|block.*room"
        r"|arrange.*room|set up.*room|room for.*meeting"
        r"|need a room|want a room|get me a room|book me a room"
        r"|i need.*room|can i (get|have|book).*room",
        t,
    ):
        return "book_room"

    # ── check availability ────────────────────────────────────────────────────
    if re.search(
        r"available|availability|free room|any room|rooms? free|is .* free|\bfree\b"
        r"|which rooms?|rooms? open|empty room|vacant|find.*room|search.*room"
        r"|what rooms?|any space|is there.*room|rooms? available|can i use"
        r"|show.*rooms?|list.*rooms?",
        t,
    ):
        return "check_availability"

    # ── room info ─────────────────────────────────────────────────────────────
    if re.search(
        r"details of|info on|capacity of|which floor|tell me about"
        r"|describe.*room|room details|room spec|how many people"
        r"|does .* have (vc|video)|features of"
        r"|about .*(kestrel|merlin|harrier|osprey|kite)"
        r"|what is .*(kestrel|merlin|harrier|osprey|kite)",
        t,
    ):
        return "room_info"

    # ── smalltalk ─────────────────────────────────────────────────────────────
    if re.search(
        r"\b(hi|hello|hey|thanks|thank you|bye|goodbye|good morning"
        r"|good afternoon|good evening|how are you|what can you do"
        r"|your capabilities|see you later|cheers|welcome back)\b",
        t,
    ):
        return "smalltalk"

    # ── out of scope ──────────────────────────────────────────────────────────
    if re.search(
        r"weather|stock price|joke|football|cricket|salary|hr policy"
        r"|leave balance|news|translate|restaurant|movie|who is|what time is it"
        r"|recipe|ingredient|how to cook|multipl|calculat|\d+\s+\+\s+\d+"
        r"|how much is\s+\d|what is\s+\d",
        t,
    ):
        return "out_of_scope"

    return "unknown"


# ── mock NLU call ─────────────────────────────────────────────────────────────

def _mock_nlu(messages: list[dict]) -> str:
    utter    = _last_user(messages)
    sdate    = _session_date(messages)
    intent   = detect_intent(utter)
    entities = extract_entities(utter, sdate)
    missing: list[str] = []
    if intent in ("check_availability", "book_room"):
        missing = [f for f in ("date", "start", "end") if f not in entities]
    elif intent in ("cancel_booking", "modify_booking"):
        if "booking_id" not in entities:
            missing.append("booking_id")
    return json.dumps({
        "intent": intent, "entities": entities, "missing": missing,
        "out_of_scope": intent == "out_of_scope",
        "requires_confirmation": intent in ("book_room", "cancel_booking",
                                            "modify_booking", "raise_ticket"),
    })


def _ask_missing(fields: list[str]) -> str:
    labels = {"date": "which date", "start": "what start time",
              "end": "what end time"}
    return "Could you tell me " + ", ".join(
        labels.get(f, f) for f in fields) + "?"


def _did(scratchpad: list[dict], tool: str) -> dict | None:
    for s in scratchpad:
        if s.get("tool") == tool:
            return s
    return None


# ── mock ReAct step ───────────────────────────────────────────────────────────

def _mock_react(messages: list[dict]) -> str:
    try:
        state = json.loads(_last_user(messages))
    except Exception:
        return json.dumps({"final": "Could you rephrase that?"})
    nlu     = state.get("nlu", {})
    slots   = state.get("slots", {})
    scratch = state.get("scratchpad", [])
    intent  = nlu.get("intent", "unknown")

    if nlu.get("out_of_scope"):
        return json.dumps({
            "final": "Sorry, that's outside what the facilities desk can help with. "
                     "I can check room availability, book rooms, modify or cancel existing bookings, "
                     "and raise maintenance tickets."})
    if intent == "smalltalk":
        return json.dumps({
            "final": "I can check room availability, book rooms, modify or cancel existing bookings, "
                     "or raise a ticket. What do you need?"})
    if intent in ("recall_memory", "forget_memory", "save_preference"):
        return json.dumps({
            "tool": {"recall_memory": "__recall__",
                     "forget_memory":  "__forget__",
                     "save_preference": "__save_pref__"}[intent],
            "args": {}})
    if intent == "list_bookings":
        # Compound: check availability too if user asked + date/time slots present
        raw = state.get("raw_user", "").lower()
        if (re.search(r"available|availability|free|rooms?\s+free", raw)
                and all(k in slots for k in ("date", "start", "end"))):
            avail = _did(scratch, "check_room_availability")
            if not avail:
                a = {k: slots[k] for k in ("date", "start", "end") if k in slots}
                return json.dumps({"tool": "check_room_availability", "args": a})
        if not _did(scratch, "list_my_bookings"):
            return json.dumps({"tool": "list_my_bookings", "args": {}})
        lb = (_did(scratch, "list_my_bookings") or {}).get("message", "")
        avail = _did(scratch, "check_room_availability")
        if avail:
            return json.dumps({"final": avail.get("message", "") + " " + lb})
        return json.dumps({"final": lb})
    if intent == "room_info":
        if not slots.get("room"):
            return json.dumps({"ask_user": "Which room would you like details on?"})
        if not _did(scratch, "get_room_info"):
            return json.dumps({"tool": "get_room_info", "args": {"room": slots["room"]}})
        return json.dumps({"final": (_did(scratch, "get_room_info") or {}).get("message", "")})
    if intent in ("check_availability", "book_room"):
        missing = [f for f in ("date", "start", "end") if not slots.get(f)]
        if missing:
            return json.dumps({"ask_user": _ask_missing(missing)})
        avail = _did(scratch, "check_room_availability")
        if not avail:
            a = {k: slots[k] for k in ("date", "start", "end") if k in slots}
            for k in ("capacity", "floor", "needs_vc"):
                if slots.get(k) is not None:
                    a[k] = slots[k]
            return json.dumps({"tool": "check_room_availability", "args": a})
        free = avail.get("data") or []
        if intent == "check_availability":
            # Compound request: also list bookings if user asked
            raw = state.get("raw_user", "").lower()
            if re.search(r"\bbookings?\b|reservations?|what (do )?i have", raw):
                if not _did(scratch, "list_my_bookings"):
                    return json.dumps({"tool": "list_my_bookings", "args": {}})
                lb = _did(scratch, "list_my_bookings")
                combined = avail.get("message", "") + " " + lb.get("message", "")
                return json.dumps({"final": combined})
            return json.dumps({"final": avail.get("message", "")})
        if not free:
            return json.dumps({"final": avail.get("message", "No rooms free.")})
        room = slots.get("room") or free[0]["name"]
        done = _did(scratch, "book_room")
        if not done:
            return json.dumps({"tool": "book_room",
                               "args": {"room": room, "date": slots["date"],
                                        "start": slots["start"],
                                        "end": slots["end"]}})
        return json.dumps({"final": done.get("message", "Done.")})
      
    if intent == "modify_booking":

        if not slots.get("booking_id"):
            return json.dumps({
                "ask_user": "Please provide your booking reference."
            })

        changes = {
            k: slots[k]
            for k in ("room", "date", "start", "end")
            if slots.get(k)
        }

        if not changes:
            raw = state.get("raw_user", "").lower().strip()

            if raw == "time":
                question = (
                    "Please provide the new start and end times, "
                    "e.g. 11 am to 11:30 am."
                )
            elif raw == "date":
                question = "What is the new booking date?"
            elif raw == "room":
                question = "Which room would you like instead?"
            else:
                question = (
                    "What would you like to change: "
                    "the room, date or time?"
                )

            return json.dumps({"ask_user": question})

        done = _did(scratch, "modify_booking")

        if not done:
            return json.dumps({
                "tool": "modify_booking",
                "args": {
                    "booking_id": slots["booking_id"],
                    **changes,
                    "confirm": False
                }
            })

        return json.dumps({
            "final": done.get("message", "Booking processed.")
        })

    if intent == "cancel_booking":
        if not slots.get("booking_id"):
            return json.dumps({"ask_user": "Which booking ID should I cancel?"})
        done = _did(scratch, "cancel_booking")
        if not done:
            return json.dumps({"tool": "cancel_booking",
                               "args": {"booking_id": slots["booking_id"]}})
        return json.dumps({"final": done.get("message", "Cancelled.")})
    if intent == "raise_ticket":
        if not slots.get("location"):
            return json.dumps({"ask_user": "Which room or area is affected?"})
        if not slots.get("description"):
            return json.dumps({"ask_user": "Please describe the problem."})
        done = _did(scratch, "raise_maintenance_ticket")
        if not done:
            return json.dumps({"tool": "raise_maintenance_ticket",
                               "args": {"location":    slots["location"],
                                        "description": slots["description"]}})
        return json.dumps({"final": done.get("message", "Ticket raised.")})
    return json.dumps({
        "final": "I can check availability, book or cancel rooms, "
                 "and raise maintenance tickets."})


# ── public interface ──────────────────────────────────────────────────────────

def llm_call(messages: list[dict], *, purpose: str) -> tuple[str, int, int]:
    """
    Call the mock LLM backend.

    Returns (response_text, prompt_tokens, completion_tokens).
    purpose: 'nlu' | 'react'
    """
    text = _mock_nlu(messages) if purpose == "nlu" else _mock_react(messages)
    ptok = sum(_tok(m["content"]) for m in messages)
    ctok = _tok(text)
    return text, ptok, ctok
