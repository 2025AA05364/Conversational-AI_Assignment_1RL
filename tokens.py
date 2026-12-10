"""
tokens.py — Token counting and budget management
Task 4: Usage tracking across the conversation
Group 110 | Variant V03 | AIMLCZG521

count_tokens() uses the standard 4-chars-per-token approximation.
TokenBudget accumulates prompt+completion tokens across LLM calls and
can trim a message list to fit within a remaining budget.

Author: Member 3
"""
from __future__ import annotations


def count_tokens(text: str) -> int:
    """Approximate token count: 1 token ≈ 4 characters."""
    return max(1, len(text) // 4)


def count_message_tokens(messages: list[dict]) -> int:
    """Sum of token counts for a list of role/content message dicts."""
    return sum(count_tokens(m.get("content", "")) for m in messages)


class TokenBudget:
    """
    Tracks prompt and completion tokens across LLM calls for one session.

    Parameters
    ----------
    limit : total token budget for the session (default 8192)
    """

    def __init__(self, limit: int = 8192):
        self.limit      = limit
        self.prompt     = 0
        self.completion = 0

    def record(self, prompt_tokens: int, completion_tokens: int) -> None:
        """Accumulate tokens from one LLM call."""
        self.prompt     += prompt_tokens
        self.completion += completion_tokens

    @property
    def total(self) -> int:
        return self.prompt + self.completion

    def remaining(self) -> int:
        return max(0, self.limit - self.total)

    def within_budget(self) -> bool:
        return self.total < self.limit

    def trim_messages(self, messages: list[dict], reserve: int = 512) -> list[dict]:
        """
        Remove oldest messages until the list fits in the remaining budget.

        Always keeps at least the last 2 messages so the conversation
        does not become incoherent.
        """
        budget = self.remaining() - reserve
        if budget <= 0:
            return messages[-2:] if len(messages) >= 2 else list(messages)
        result: list[dict] = []
        used = 0
        for msg in reversed(messages):
            t = count_tokens(msg.get("content", ""))
            if used + t > budget:
                break
            result.insert(0, msg)
            used += t
        return result if result else (messages[-2:] if len(messages) >= 2 else list(messages))

    def report(self) -> dict:
        return {
            "prompt_tokens":    self.prompt,
            "completion_tokens": self.completion,
            "total_tokens":     self.total,
            "limit":            self.limit,
            "remaining":        self.remaining(),
            "within_budget":    self.within_budget(),
        }
