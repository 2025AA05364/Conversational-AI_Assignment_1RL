"""
scripts/optimize_prompt.py — Prompt optimisation analysis
Task 5: Inspect and score the system prompts
Group 110 | Variant V03 | AIMLCZG521

Reads the two system prompt versions from prompts/ and reports:
  • Token count
  • Instruction coverage (tool list, V03 rules, confirmation gate, scope)
  • Suggested improvements

Usage:
    python scripts/optimize_prompt.py

Author: Member 4
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tokens import count_tokens
from logging_util import get_logger

_logger = get_logger("optimize_prompt")

_PROMPT_FILES = {
    "v1": "prompts/system_prompt_v1.txt",
    "v2": "prompts/system_prompt_v2.txt",
}

# Signals that a well-formed ServiceMate prompt should contain.
_COVERAGE_CHECKS = {
    "tool_list":        ["check_room_availability", "book_room", "cancel_booking",
                         "raise_maintenance_ticket", "list_my_bookings", "get_room_info"],
    "v03_rules":        ["shared", "private", "scope"],
    "confirmation":     ["confirm", "yes/no", "shall"],
    "out_of_scope":     ["out_of_scope", "outside", "facilities only"],
    "react_format":     ["tool", "thought", "final", "json"],
}


def analyse_prompt(path: str, version: str) -> dict:
    if not os.path.isfile(path):
        return {"version": version, "error": f"not found: {path}"}

    text = open(path, encoding="utf-8").read()
    tokens = count_tokens(text)
    low = text.lower()

    coverage: dict[str, bool] = {}
    for category, signals in _COVERAGE_CHECKS.items():
        coverage[category] = any(s.lower() in low for s in signals)

    score = sum(coverage.values()) / len(coverage)
    return {
        "version":        version,
        "path":           path,
        "characters":     len(text),
        "approx_tokens":  tokens,
        "coverage":       coverage,
        "coverage_score": round(score, 2),
    }


def suggest_improvements(analysis: dict) -> list[str]:
    suggestions = []
    cov = analysis.get("coverage", {})
    if not cov.get("tool_list"):
        suggestions.append("Add an explicit list of all 6 tool names with one-line descriptions.")
    if not cov.get("v03_rules"):
        suggestions.append("Document V03 shared/private scope rules for memory_facts.")
    if not cov.get("confirmation"):
        suggestions.append("Explain the confirmation gate: write tools need yes/no before execution.")
    if not cov.get("out_of_scope"):
        suggestions.append("Add an out_of_scope refusal policy (non-facilities queries).")
    if not cov.get("react_format"):
        suggestions.append("Specify the JSON output schema for the ReAct step (thought/tool/args/final).")
    if not suggestions:
        suggestions.append("Coverage is complete — no improvements needed.")
    return suggestions


def print_analysis(analyses: list[dict]) -> None:
    print(f"\n{'='*66}")
    print("  ServiceMate — System Prompt Analysis  |  Group 110  |  V03")
    print(f"{'='*66}")
    for a in analyses:
        if "error" in a:
            print(f"\n  {a['version'].upper()}: {a['error']}")
            continue
        print(f"\n  Prompt {a['version'].upper()}  ({a['path']})")
        print(f"    Characters : {a['characters']:,}   Approx tokens: {a['approx_tokens']}")
        print(f"    Coverage   : {a['coverage_score']:.0%}")
        print("    Detail:")
        for cat, ok in a["coverage"].items():
            mark = "✓" if ok else "✗"
            print(f"      {mark}  {cat}")
        suggestions = suggest_improvements(a)
        print("    Suggestions:")
        for s in suggestions:
            print(f"      • {s}")
    print(f"\n{'='*66}\n")

    # Log summary
    for a in analyses:
        if "error" not in a:
            _logger.info(
                "prompt_%s tokens=%d coverage=%.0f%%",
                a["version"], a["approx_tokens"], a["coverage_score"] * 100,
            )


def main() -> None:
    analyses = [analyse_prompt(path, ver) for ver, path in _PROMPT_FILES.items()]
    print_analysis(analyses)


if __name__ == "__main__":
    main()
