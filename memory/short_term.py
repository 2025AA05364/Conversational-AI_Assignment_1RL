"""
memory/short_term.py — Short-term memory strategies
Task 4: In-session turn history with token tracking
Group 110 | Variant V03 | AIMLCZG521

ShortTermMemory keeps recent turns in a sliding window and tracks
the cumulative approximate token count so the agent can honour
context budgets when constructing LLM prompts.

Author: Member 3
"""
from __future__ import annotations

from tokens import count_tokens


class ShortTermMemory:
    """
    Sliding-window in-session turn history.

    Keeps the last *maxlen* turns and evicts the oldest when the
    window is full.  Tracks cumulative token usage so the caller
    can decide when to trim the prompt before an LLM call.

    Parameters
    ----------
    maxlen : maximum number of turns to retain (default 20)
    """

    def __init__(self, maxlen: int = 20):
        self._maxlen        = maxlen
        self._turns: list[dict] = []
        self._total_tokens  = 0

    def add(self, role: str, content: str) -> None:
        """Append a turn; evict the oldest if over capacity."""
        t = count_tokens(content)
        self._turns.append({"role": role, "content": content, "_tokens": t})
        self._total_tokens += t
        if len(self._turns) > self._maxlen:
            evicted = self._turns.pop(0)
            self._total_tokens -= evicted["_tokens"]

    def messages(self) -> list[dict]:
        """Return turns as plain role/content dicts (strips internal fields)."""
        return [{"role": m["role"], "content": m["content"]} for m in self._turns]

    def token_usage(self) -> dict:
        """Snapshot of current window size and approximate token count."""
        return {
            "turns":  len(self._turns),
            "tokens": self._total_tokens,
            "maxlen": self._maxlen,
        }

    def clear(self) -> None:
        self._turns.clear()
        self._total_tokens = 0
