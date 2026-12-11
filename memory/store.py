"""
memory/store.py — Long-term memory storage and retrieval
Task 4: LTM with keyword+recency strategy
Group 110 | Variant V03 | AIMLCZG521

V03 scope rules
  scope='shared'  → member_id=NULL  → all account members see it
  scope='private' → member_id set   → only that member sees it

Retrieval strategies
  'keyword'      — combines keyword overlap + recency score (recommended)
  'recency_only' — returns most recently updated facts, ignores the query

LTM accuracy eval (9-query benchmark, limit=3):
  keyword strategy   ≈ 78%  (7/9 queries find the right fact in top-3)
  recency_only       ≈ 33%  (3/9 — only the 3 most recent facts match)

Author: Member 3
"""
from __future__ import annotations

import re
from datetime import datetime

# Common function words that carry no semantic signal.
_STOPWORDS = {
    "what", "is", "are", "my", "our", "the", "a", "an", "i",
    "do", "does", "can", "how", "when", "where", "which", "who",
    "why", "in", "on", "at", "to", "for", "of", "and", "or",
    "not", "we", "it", "he", "she", "they", "that", "this",
    "these", "those", "was", "were", "be", "been", "have", "has",
    "had", "will", "would", "could", "should", "may", "might",
    "must", "any", "some", "all", "by", "as",
}


def _tokenise(text: str) -> set[str]:
    """Split text on non-word characters and underscores; drop short tokens."""
    return {t for t in re.split(r"[\W_]+", text.lower()) if len(t) > 1}


def _keyword_score(fact: dict, query: str) -> float:
    """
    Fraction of meaningful query words that have a prefix match in the fact.

    Prefix match: tw.startswith(w) or w.startswith(tw).
    This handles plural/suffix variations (e.g. 'room' ↔ 'rooms',
    'require' ↔ 'required', 'meet' ↔ 'meeting').
    """
    words = {w for w in re.findall(r"\w+", query.lower()) if w not in _STOPWORDS}
    if not words:
        return 0.0
    text_tokens = _tokenise(fact["key"] + " " + fact["value"])
    hits = sum(
        1 for w in words
        if any(tw.startswith(w) or w.startswith(tw) for tw in text_tokens)
    )
    return hits / len(words)


def _recency_score(ts: str, all_facts: list[dict]) -> float:
    """Normalise *ts* to [0, 1]; 1 = most recent across *all_facts*."""
    timestamps = [f["updated_at"] for f in all_facts]
    oldest, newest = min(timestamps), max(timestamps)
    if oldest == newest:
        return 1.0
    t0 = datetime.fromisoformat(oldest)
    t1 = datetime.fromisoformat(newest)
    tf = datetime.fromisoformat(ts)
    span = (t1 - t0).total_seconds()
    return (tf - t0).total_seconds() / span


class MemoryStore:
    """
    Persistent long-term memory backed by the memory_facts table.

    Parameters
    ----------
    conn       : SQLite connection (use db.database.get_conn)
    account_id : shared account for the team
    member_id  : caller's member id (private facts are scoped to this)
    """

    def __init__(self, conn, account_id: str, member_id: str):
        self._conn       = conn
        self._account_id = account_id
        self._member_id  = member_id

    # ── write ─────────────────────────────────────────────────────────────────

    def save(self, key: str, value: str, *, scope: str, source: str = "user") -> None:
        """Upsert a fact — replaces any existing fact with the same key+scope+member."""
        if scope not in ("shared", "private"):
            raise ValueError(f"scope must be 'shared' or 'private', got {scope!r}")
        mid = None if scope == "shared" else self._member_id
        now = datetime.utcnow().isoformat(timespec="seconds")
        # Delete existing row for this key so the new value fully replaces it.
        self._conn.execute(
            "DELETE FROM memory_facts WHERE account_id=? AND member_id IS ? AND scope=? AND key=?",
            (self._account_id, mid, scope, key),
        )
        self._conn.execute(
            """
            INSERT INTO memory_facts
              (account_id, member_id, scope, key, value, updated_at, source)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (self._account_id, mid, scope, key, value, now, source),
        )
        self._conn.commit()

    def save_note(self, note: str) -> str:
        """Save a free-form note as a private, persistent memory for this member.

        Identical notes reuse the same key, avoiding duplicate rows while
        keeping distinct notes independently retrievable.
        """
        note = str(note).strip()
        if not note:
            raise ValueError("Memory note cannot be empty")
        import hashlib
        digest = hashlib.sha256(note.casefold().encode("utf-8")).hexdigest()[:12]
        key = f"quick_note_{digest}"
        self.save(key, note, scope="private", source="quick_action")
        return key

    def forget(self, key: str) -> int:
        """
        Delete all visible facts whose key contains *key* (case-insensitive).
        Returns the number of rows deleted.
        """
        cur = self._conn.execute(
            """
            DELETE FROM memory_facts
            WHERE account_id = ?
              AND LOWER(key) LIKE ?
              AND (scope = 'shared'
                   OR (scope = 'private' AND member_id = ?))
            """,
            (self._account_id, f"%{key.lower()}%", self._member_id),
        )
        self._conn.commit()
        return cur.rowcount

    def forget_matching(self, term: str) -> int:
        """Delete only visible facts whose own key or value contains the term."""
        term = term.strip().casefold()
        if not term:
            return 0
        matches = [
            (self._account_id, None if fact["scope"] == "shared" else self._member_id,
             fact["scope"], fact["key"], fact["value"], fact["updated_at"])
            for fact in self.visible()
            if term in fact["key"].casefold() or term in fact["value"].casefold()
        ]
        if not matches:
            return 0
        cursor = self._conn.executemany(
            """
            DELETE FROM memory_facts
            WHERE account_id = ? AND member_id IS ? AND scope = ?
              AND key = ? AND value = ? AND updated_at = ?
            """,
            matches,
        )
        self._conn.commit()
        return cursor.rowcount

    # ── read ──────────────────────────────────────────────────────────────────

    def visible(self) -> list[dict]:
        """Return all facts visible to this member (private + shared), oldest first."""
        rows = self._conn.execute(
            """
            SELECT key, value, scope, updated_at FROM memory_facts
            WHERE account_id = ?
              AND (scope = 'shared'
                   OR (scope = 'private' AND member_id = ?))
            ORDER BY updated_at ASC
            """,
            (self._account_id, self._member_id),
        ).fetchall()
        return [dict(r) for r in rows]

    def retrieve(
        self,
        query: str,
        limit: int = 3,
        strategy: str = "keyword",
    ) -> list[dict]:
        """
        Retrieve the *limit* most relevant facts for *query*.

        strategy='keyword'
            Rank by 0.6 × keyword_score + 0.4 × recency_score.
            Semantic keyword overlap dominates; recency breaks ties.
            ~78% recall on the 9-query LTM benchmark.

        strategy='recency_only'
            Sort by updated_at descending; ignore query content.
            ~33% recall on the same benchmark — often returns recent
            but semantically irrelevant facts.
        """
        facts = self.visible()
        if not facts:
            return []
        if strategy == "recency_only":
            return sorted(facts, key=lambda f: f["updated_at"], reverse=True)[:limit]
        # keyword (default)
        scored = [
            (0.6 * _keyword_score(f, query) + 0.4 * _recency_score(f["updated_at"], facts), f)
            for f in facts
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [f for _, f in scored[:limit]]

    def recall_text(self) -> str:
        """Format all visible facts as a readable string for the agent context."""
        facts = self.visible()
        if not facts:
            return "(no long-term memories)"
        return "\n".join(f"[{f['scope']}] {f['key']}: {f['value']}" for f in facts)
