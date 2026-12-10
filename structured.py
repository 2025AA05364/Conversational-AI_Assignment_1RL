"""
structured.py — Structured Output & Validation
Task 2: NLU JSON Schema and Parsing
Group 110 | Variant V03 | AIMLCZG521

Defines the contract between the user utterance and the structured NLU
result that the agent uses to plan its next action.

  IntentType    — 11 valid intent labels
  Entities      — typed slots extracted from the utterance
  NLUOutput     — full NLU result returned by the LLM / mock brain
  ReActStep     — one step in the ReAct loop (tool call or final answer)

Parsing and validation functions ensure the agent always works with
clean, predictable data regardless of LLM output format.

Author: Dinesh B M (2025AA05364)
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal, TypedDict

# ── type definitions ──────────────────────────────────────────────────────────

IntentType = Literal[
    "check_availability",
    "book_room",
    "cancel_booking",
    "raise_ticket",
    "list_bookings",
    "room_info",
    "recall_memory",
    "forget_memory",
    "save_preference",
    "smalltalk",
    "out_of_scope",
]

VALID_INTENTS: frozenset[str] = frozenset(IntentType.__args__)  # type: ignore[attr-defined]


class Entities(TypedDict, total=False):
    date:       str          # YYYY-MM-DD
    start:      str          # HH:MM 24h
    end:        str          # HH:MM 24h
    capacity:   int          # number of attendees
    floor:      str          # floor number as string
    needs_vc:   bool         # requires video-conferencing equipment
    room:       str          # room name, title-cased
    booking_id: str          # BK-xxxxxxxx


class NLUOutput(TypedDict):
    intent:                 str
    entities:               Entities
    missing:                list[str]
    out_of_scope:           bool
    requires_confirmation:  bool


class ReActStep(TypedDict, total=False):
    thought:   str
    tool:      str | None
    args:      dict[str, Any]
    ask_user:  str | None
    final:     str | None


# ── JSON schema for prompt injection ─────────────────────────────────────────

NLU_JSON_SCHEMA = """\
Return ONLY valid JSON matching this schema — no markdown, no prose:
{
  "intent": "<one of: check_availability | book_room | cancel_booking | raise_ticket | list_bookings | room_info | recall_memory | forget_memory | save_preference | smalltalk | out_of_scope>",
  "entities": {
    "date":       "YYYY-MM-DD or null",
    "start":      "HH:MM or null",
    "end":        "HH:MM or null",
    "capacity":   "<integer or null>",
    "floor":      "<string or null>",
    "needs_vc":   "<true | false>",
    "room":       "<room name or null>",
    "booking_id": "<BK-xxxxxxxx or null>"
  },
  "missing":               ["<field names the user did not provide>"],
  "out_of_scope":          "<true | false>",
  "requires_confirmation": "<true | false>"
}"""

REACT_JSON_SCHEMA = """\
Return ONLY valid JSON — no markdown, no prose:
{
  "thought":  "<reasoning about what to do next>",
  "tool":     "<tool name or null>",
  "args":     {<tool arguments>},
  "ask_user": "<clarification question for user, or null>",
  "final":    "<final answer to send to user, or null>"
}
Exactly one of tool, ask_user, or final must be non-null."""


# ── parsing helpers ───────────────────────────────────────────────────────────

def _extract_json(text: str) -> dict:
    """Extract first JSON object from text, stripping markdown fences."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object found in LLM output")
    return json.loads(m.group(0))


def parse_nlu(text: str) -> NLUOutput:
    """
    Parse raw LLM text into a validated NLUOutput.
    Falls back to safe defaults on any parse error.
    """
    try:
        raw = _extract_json(text)
    except Exception:
        return NLUOutput(intent="unknown", entities={}, missing=[],
                         out_of_scope=False, requires_confirmation=False)

    intent = raw.get("intent", "unknown")
    if intent not in VALID_INTENTS:
        intent = "unknown"

    raw_ent = raw.get("entities") or {}
    entities: Entities = {}
    if isinstance(raw_ent.get("date"), str):
        entities["date"] = raw_ent["date"]
    if isinstance(raw_ent.get("start"), str):
        entities["start"] = raw_ent["start"]
    if isinstance(raw_ent.get("end"), str):
        entities["end"] = raw_ent["end"]
    if raw_ent.get("capacity") is not None:
        try:
            entities["capacity"] = int(raw_ent["capacity"])
        except (TypeError, ValueError):
            pass
    if isinstance(raw_ent.get("floor"), str):
        entities["floor"] = raw_ent["floor"]
    if raw_ent.get("needs_vc") is True:
        entities["needs_vc"] = True
    if isinstance(raw_ent.get("room"), str):
        entities["room"] = raw_ent["room"]
    if isinstance(raw_ent.get("booking_id"), str):
        entities["booking_id"] = raw_ent["booking_id"]

    return NLUOutput(
        intent=intent,
        entities=entities,
        missing=[str(f) for f in raw.get("missing", []) if f],
        out_of_scope=bool(raw.get("out_of_scope", False)),
        requires_confirmation=bool(raw.get("requires_confirmation", False)),
    )


def parse_react_step(text: str) -> ReActStep:
    """
    Parse raw LLM text into a validated ReActStep.
    Falls back to a final-answer step on any parse error.
    """
    try:
        raw = _extract_json(text)
    except Exception:
        return ReActStep(final="Sorry, I had trouble there. Could you rephrase?")

    return ReActStep(
        thought=raw.get("thought", ""),
        tool=raw.get("tool") or None,
        args=raw.get("args") or {},
        ask_user=raw.get("ask_user") or None,
        final=raw.get("final"),
    )


def validate_intent(intent: str) -> str:
    """Return the intent if valid, else 'unknown'."""
    return intent if intent in VALID_INTENTS else "unknown"
