"""
conversation.py — Conversation state management
Task 4: Multi-turn context and memory integration
Group 110 | Variant V03 | AIMLCZG521

ConversationState combines:
  ShortTermMemory  — sliding-window in-session turn history (token-aware)
  MemoryStore      — persistent LTM (keyword+recency retrieval)
  slots            — accumulated entity slots across turns

It exposes the same interface as the _History stub in agent.py so it can
serve as a drop-in upgrade: add() / messages() for short-term history,
recall_text() / retrieve() / save() / forget() / visible() for LTM.

Author: Member 3
"""
from __future__ import annotations

from memory.short_term import ShortTermMemory
from memory.store import MemoryStore


class ConversationState:
    """
    Unified conversation context: short-term history + long-term memory.

    Parameters
    ----------
    conn        : SQLite connection (use db.database.get_conn)
    account_id  : shared account for the team
    member_id   : caller's member id
    stm_maxlen  : max turns kept in the sliding window (default 20)
    """

    def __init__(
        self,
        conn,
        account_id: str,
        member_id:  str,
        stm_maxlen: int = 20,
    ):
        self.account_id = account_id
        self.member_id  = member_id
        self.slots: dict = {}
        self.turn:  int  = 0

        self._stm = ShortTermMemory(maxlen=stm_maxlen)
        self._ltm = MemoryStore(conn, account_id, member_id)

    # ── short-term proxies (same interface as _History in agent.py) ───────────

    def add(self, role: str, content: str) -> None:
        """Append a turn to the sliding window; evict oldest if over capacity."""
        self._stm.add(role, content)
        self.turn += 1

    def messages(self) -> list[dict]:
        """Current short-term window as plain role/content dicts."""
        return self._stm.messages()

    def token_usage(self) -> dict:
        """Short-term window token snapshot: turns, tokens, maxlen."""
        return self._stm.token_usage()

    # ── long-term proxies ─────────────────────────────────────────────────────

    def save(self, key: str, value: str, *, scope: str, source: str = "user") -> None:
        """Persist a fact to LTM.  scope = 'shared' | 'private'."""
        self._ltm.save(key, value, scope=scope, source=source)

    def retrieve(
        self, query: str, limit: int = 3, strategy: str = "keyword"
    ) -> list[dict]:
        """Retrieve relevant LTM facts for *query* (see MemoryStore.retrieve)."""
        return self._ltm.retrieve(query, limit=limit, strategy=strategy)

    def forget(self, key: str) -> int:
        """Delete visible facts whose key contains *key*.  Returns count deleted."""
        return self._ltm.forget(key)

    def visible(self) -> list[dict]:
        """All LTM facts visible to this member (private + shared)."""
        return self._ltm.visible()

    def recall_text(self) -> str:
        """Visible LTM facts formatted as a string for the agent context."""
        return self._ltm.recall_text()

    # ── convenience ───────────────────────────────────────────────────────────

    def context_summary(self) -> str:
        """Compact agent context block: accumulated slots + LTM highlights."""
        lines: list[str] = []
        if self.slots:
            lines.append("Slots: " + ", ".join(f"{k}={v}" for k, v in self.slots.items()))
        ltm = self.recall_text()
        if ltm != "(no long-term memories)":
            lines.append("LTM:\n" + ltm)
        return "\n".join(lines) if lines else "(empty context)"
