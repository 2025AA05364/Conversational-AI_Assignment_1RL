"""
llm.py — LLM backend integration
Task 5: Pluggable backend with structured logging
Group 110 | Variant V03 | AIMLCZG521

Provides call() — routes to MockLLM, Google Gemini, or Groq:

  SERVICEMATE_LLM=mock                  (default, offline rule-based)
  SERVICEMATE_LLM=gemini-3.5-flash-lite requires GEMINI_API_KEY
  SERVICEMATE_LLM=gemini-2.5-pro        requires GEMINI_API_KEY
  SERVICEMATE_LLM=groq-qwen             requires GROQ_API_KEY
  SERVICEMATE_LLM=groq-allam            requires GROQ_API_KEY

Backend routing uses MODEL_CONFIGS["provider"]:
  "google"  → _call_gemini()   (google-genai SDK)
  "groq"    → _call_groq()     (OpenAI-compatible, api.groq.com)
  anything  → _mock_llm_call() (offline fallback)

Author: Member 4
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from logging_util import get_logger, log_llm_call
from mock_brain import llm_call as _mock_llm_call
from tokens import count_tokens

_logger = get_logger("llm")

# ── Gemini backend (google-genai SDK) ─────────────────────────────────────────

def _call_gemini(messages: list[dict], model_id: str) -> tuple[str, int, int]:
    """
    Call Google Gemini via the google-genai SDK.
    Set GEMINI_API_KEY before use.
    """
    try:
        from google import genai  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError(
            "google-genai not installed. Run: pip install google-genai"
        ) from exc

    api_key = os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)

    # Flatten OpenAI-style messages into a single prompt string.
    prompt = "\n\n".join(
        f"[{m.get('role','user').upper()}]\n{m.get('content','')}"
        for m in messages
    )

    response = client.models.generate_content(model=model_id, contents=prompt)
    text = response.text or ""

    usage = getattr(response, "usage_metadata", None)
    if usage:
        ptok = getattr(usage, "prompt_token_count",      count_tokens(prompt))
        ctok = getattr(usage, "candidates_token_count",  count_tokens(text))
    else:
        ptok = count_tokens(prompt)
        ctok = count_tokens(text)

    return text, int(ptok), int(ctok)


# ── Groq backend (OpenAI-compatible) ─────────────────────────────────────────

def _call_groq(messages: list[dict], model_id: str) -> tuple[str, int, int]:
    """
    Call Groq inference via its OpenAI-compatible REST API.
    Set GROQ_API_KEY before use.
    """
    try:
        from openai import OpenAI  # type: ignore[import]
    except ImportError as exc:
        raise RuntimeError(
            "openai package not installed. Run: pip install openai"
        ) from exc

    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY environment variable is not set.")

    client = OpenAI(
        api_key=api_key,
        base_url="https://api.groq.com/openai/v1",
    )

    response = client.chat.completions.create(
        model=model_id,
        messages=messages,  # type: ignore[arg-type]
    )

    text = response.choices[0].message.content or ""
    usage = response.usage
    ptok = usage.prompt_tokens     if usage else count_tokens(str(messages))
    ctok = usage.completion_tokens if usage else count_tokens(text)

    return text, int(ptok), int(ctok)


# ── Public call() ─────────────────────────────────────────────────────────────

def call(
    messages: list[dict],
    *,
    purpose:  str        = "react",
    backend:  str | None = None,
) -> tuple[str, int, int]:
    """
    Call the configured LLM backend.

    Returns (text, prompt_tokens, completion_tokens).

    Backend selection priority:
      1. `backend` argument (explicit override)
      2. SERVICEMATE_LLM environment variable
      3. 'mock' (default)

    Routing is based on MODEL_CONFIGS[resolved]["provider"]:
      "google" → Gemini, "groq" → Groq, anything else → MockLLM.
    """
    from config import MODEL_CONFIGS

    resolved  = backend or os.getenv("SERVICEMATE_LLM", "mock")
    # Accept short aliases from the Streamlit radio ("groq" / "gemini")
    _ALIASES = {
        "groq":   "groq-qwen",
        "gemini": "gemini-3.5-flash-lite",
    }
    resolved  = _ALIASES.get(resolved, resolved)
    cfg       = MODEL_CONFIGS.get(resolved, {})
    provider  = cfg.get("provider", "local")
    model_id  = cfg.get("api_model_id", resolved)

    t0 = time.perf_counter()

    if provider == "google":
        text, ptok, ctok = _call_gemini(messages, model_id)
    elif provider == "groq":
        text, ptok, ctok = _call_groq(messages, model_id)
    else:
        # Mock / unknown / google_legacy — always falls back to rule-based MockLLM
        text, ptok, ctok = _mock_llm_call(messages, purpose=purpose)

    ms = (time.perf_counter() - t0) * 1000
    log_llm_call(
        _logger,
        purpose=purpose,
        backend=resolved,
        prompt_tokens=ptok,
        completion_tokens=ctok,
        latency_ms=ms,
    )
    return text, ptok, ctok


# ── Session tracker ───────────────────────────────────────────────────────────

@dataclass
class LLMSession:
    """
    Accumulates token usage across multiple LLM calls for one session.

    Usage:
        session = LLMSession()
        text, p, c = call(messages)
        session.record(p, c)
        print(session.report())
    """
    backend: str = "mock"
    _prompt_tokens:     int            = field(default=0, repr=False)
    _completion_tokens: int            = field(default=0, repr=False)
    _calls:             list[dict]     = field(default_factory=list, repr=False)

    def record(self, prompt_tokens: int, completion_tokens: int, *, purpose: str = "?") -> None:
        self._prompt_tokens     += prompt_tokens
        self._completion_tokens += completion_tokens
        self._calls.append({
            "purpose":           purpose,
            "prompt_tokens":     prompt_tokens,
            "completion_tokens": completion_tokens,
        })

    @property
    def total_tokens(self) -> int:
        return self._prompt_tokens + self._completion_tokens

    def report(self) -> dict:
        return {
            "backend":           self.backend,
            "calls":             len(self._calls),
            "prompt_tokens":     self._prompt_tokens,
            "completion_tokens": self._completion_tokens,
            "total_tokens":      self.total_tokens,
        }
