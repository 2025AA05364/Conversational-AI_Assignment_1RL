"""
config.py — Model and system configuration
Task 5: Backend selection and cost management
Group 110 | Variant V03 | AIMLCZG521

MODEL_CONFIGS holds provider-level metadata and pricing for each supported
LLM backend.  Cost is in USD per 1 000 input / output tokens (as of 2026-01).

Supported backends (set via SERVICEMATE_LLM env var):
  mock                  — offline rule-based MockLLM (default)
  gemini-3.5-flash-lite — Google Gemini 3.5 Flash Lite  (needs GEMINI_API_KEY)
  gemini-2.5-pro        — Google Gemini 2.5 Pro          (needs GEMINI_API_KEY)
  groq-qwen             — Groq + Qwen 3.8-27B            (needs GROQ_API_KEY)
  groq-allam            — Groq + Allam 2-7B              (needs GROQ_API_KEY)

Legacy model IDs (kept for cost-report comparisons only):
  gemini-1.5-flash, gemini-1.5-pro, gemini-2.0-flash

Author: Member 4
"""
from __future__ import annotations

import os

# ── backend selection ─────────────────────────────────────────────────────────

ACTIVE_BACKEND: str = os.getenv("SERVICEMATE_LLM", "mock")

# ── model catalogue ───────────────────────────────────────────────────────────

MODEL_CONFIGS: dict[str, dict] = {
    # ── Offline ──────────────────────────────────────────────────────────────
    "mock": {
        "id":                      "mock",
        "api_model_id":            "mock",
        "name":                    "MockLLM (rule-based, offline)",
        "provider":                "local",
        "prompt_cost_per_1k":      0.0,
        "completion_cost_per_1k":  0.0,
        "max_context_tokens":      4_096,
        "supports_json_mode":      True,
    },

    # ── Google Gemini (live) ──────────────────────────────────────────────────
    "gemini-3.5-flash-lite": {
        "id":                      "gemini-3.5-flash-lite",
        "api_model_id":            "gemini-3.5-flash-lite",
        "name":                    "Gemini 3.5 Flash Lite",
        "provider":                "google",
        "prompt_cost_per_1k":      0.075,
        "completion_cost_per_1k":  0.30,
        "max_context_tokens":      1_048_576,
        "supports_json_mode":      True,
    },
    "gemini-2.5-pro": {
        "id":                      "gemini-2.5-pro",
        "api_model_id":            "gemini-2.5-pro",
        "name":                    "Gemini 2.5 Pro",
        "provider":                "google",
        "prompt_cost_per_1k":      1.25,
        "completion_cost_per_1k":  10.00,
        "max_context_tokens":      1_048_576,
        "supports_json_mode":      True,
    },

    # ── Groq inference (live) ─────────────────────────────────────────────────
    "groq-qwen": {
        "id":                      "groq-qwen",
        "api_model_id":            "qwen/qwen3.8-27b",
        "name":                    "Groq — Qwen 3.8-27B",
        "provider":                "groq",
        "prompt_cost_per_1k":      0.09,     # USD per 1K tokens (Groq 2026-01)
        "completion_cost_per_1k":  0.09,
        "max_context_tokens":      32_768,
        "supports_json_mode":      True,
    },
    "groq-allam": {
        "id":                      "groq-allam",
        "api_model_id":            "allam-2-7b",
        "name":                    "Groq — Allam 2-7B",
        "provider":                "groq",
        "prompt_cost_per_1k":      0.05,
        "completion_cost_per_1k":  0.05,
        "max_context_tokens":      32_768,
        "supports_json_mode":      False,
    },

    # ── Legacy entries (cost-report reference only, not callable) ─────────────
    "gemini-1.5-flash": {
        "id":                      "gemini-1.5-flash",
        "api_model_id":            "gemini-1.5-flash",
        "name":                    "Gemini 1.5 Flash (legacy)",
        "provider":                "google_legacy",
        "prompt_cost_per_1k":      0.075,
        "completion_cost_per_1k":  0.30,
        "max_context_tokens":      1_048_576,
        "supports_json_mode":      True,
    },
    "gemini-1.5-pro": {
        "id":                      "gemini-1.5-pro",
        "api_model_id":            "gemini-1.5-pro",
        "name":                    "Gemini 1.5 Pro (legacy)",
        "provider":                "google_legacy",
        "prompt_cost_per_1k":      1.25,
        "completion_cost_per_1k":  5.00,
        "max_context_tokens":      2_097_152,
        "supports_json_mode":      True,
    },
    "gemini-2.0-flash": {
        "id":                      "gemini-2.0-flash",
        "api_model_id":            "gemini-2.0-flash",
        "name":                    "Gemini 2.0 Flash (legacy)",
        "provider":                "google_legacy",
        "prompt_cost_per_1k":      0.10,
        "completion_cost_per_1k":  0.40,
        "max_context_tokens":      1_048_576,
        "supports_json_mode":      True,
    },
}

# ── runtime defaults ──────────────────────────────────────────────────────────

DEFAULT_BACKEND:    str = "mock"
DEFAULT_MAX_STEPS:  int = 5
SESSION_DATE:       str = "2026-01-15"
ACCOUNT_ID:         str = "ACC-100"
MEMBER_ID:          str = "MEM-1"
LOG_PATH:           str = "logs/run.log"
SCENARIOS_PATH:     str = "tests/test_data/scenarios.json"
REPORT_DRAFT_PATH:  str = "report/report_draft.md"
REPORT_PDF_PATH:    str = "report/report.pdf"
