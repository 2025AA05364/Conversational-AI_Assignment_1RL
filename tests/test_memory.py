"""
tests/test_memory.py — Memory module tests
Task 4: LTM storage, retrieval strategies, V03 scope isolation,
        short-term memory, token counting, and conversation state.
Group 110 | Variant V03 | AIMLCZG521

LTM accuracy benchmark (9 queries, limit=3):
  keyword strategy   ≈ 78% — retrieves semantically relevant facts
  recency_only       ≈ 33% — returns recent but often irrelevant facts

Author: Member 3
"""
from contextlib import closing

import pytest
from agent import Agent
from app import Agent as CliAgent
from db.database import get_conn, reset_db, seed
from memory.store import MemoryStore
from memory.short_term import ShortTermMemory
from tokens import TokenBudget, count_tokens, count_message_tokens
from conversation import ConversationState


@pytest.mark.parametrize("agent_class", [Agent, CliAgent])
def test_forget_one_preference_preserves_same_key_after_restart(tmp_path, agent_class, monkeypatch):
    monkeypatch.setenv("SERVICEMATE_LLM", "mock")
    path = str(tmp_path / "memory.db")
    with closing(get_conn(path)) as db:
        seed(db)
        owner = MemoryStore(db, "ACC-100", "MEM-1")
        owner.save("preference", "quiet rooms", scope="private")
        owner.save("preference", "projector rooms", scope="shared")
        other = MemoryStore(db, "ACC-100", "MEM-2")
        other.save("preference", "quiet rooms", scope="private")

    with closing(get_conn(path)) as db:
        reply = agent_class(db).handle_turn("Forget quiet rooms")
        assert "1 item(s) removed" in reply

    with closing(get_conn(path)) as db:
        owner = MemoryStore(db, "ACC-100", "MEM-1")
        other = MemoryStore(db, "ACC-100", "MEM-2")
        assert {fact["value"] for fact in owner.visible()} == {"projector rooms"}
        assert {fact["value"] for fact in other.visible()} == {"projector rooms", "quiet rooms"}


@pytest.fixture
def conn():
    c = get_conn(":memory:")
    reset_db(c)
    seed(c)
    return c


# ── MemoryStore: basic save / visible / recall_text ───────────────────────────

def test_save_private_fact_visible_to_owner(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    store.save("floor_pref", "ground floor", scope="private")
    visible = store.visible()
    assert any(f["key"] == "floor_pref" for f in visible)


def test_quick_note_is_saved_as_private_member_memory(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    key = store.save_note("I prefer quiet rooms away from the elevator.")

    saved = next(f for f in store.visible() if f["key"] == key)
    assert saved["value"] == "I prefer quiet rooms away from the elevator."
    assert saved["scope"] == "private"


def test_quick_note_is_not_visible_to_another_member(conn):
    owner = MemoryStore(conn, "ACC-100", "MEM-1")
    other = MemoryStore(conn, "ACC-100", "MEM-2")
    owner.save_note("Please remember my desk is near the window.")

    assert any("near the window" in f["value"] for f in owner.visible())
    assert not any("near the window" in f["value"] for f in other.visible())


def test_saving_same_quick_note_does_not_create_duplicates(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    first_key = store.save_note("I prefer a quiet workspace.")
    second_key = store.save_note("I prefer a quiet workspace.")

    assert first_key == second_key
    rows = conn.execute(
        "SELECT COUNT(*) FROM memory_facts WHERE account_id=? AND member_id=? AND key=?",
        ("ACC-100", "MEM-1", first_key),
    ).fetchone()[0]
    assert rows == 1


def test_quick_note_rejects_empty_text(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    with pytest.raises(ValueError, match="cannot be empty"):
        store.save_note("   ")


def test_private_fact_has_correct_scope(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    store.save("secret", "value", scope="private")
    visible = store.visible()
    row = next(f for f in visible if f["key"] == "secret")
    assert row["scope"] == "private"


def test_shared_fact_has_null_scope_label(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    store.save("office", "Tower B", scope="shared")
    visible = store.visible()
    row = next(f for f in visible if f["key"] == "office")
    assert row["scope"] == "shared"


def test_recall_text_includes_scope_label(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    store.save("pref", "ground floor", scope="private")
    store.save("office", "Tower B", scope="shared")
    text = store.recall_text()
    assert "[private]" in text
    assert "[shared]" in text


def test_recall_text_empty_when_no_facts(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    assert store.recall_text() == "(no long-term memories)"


# ── MemoryStore: V03 scope isolation ─────────────────────────────────────────

def test_private_fact_not_visible_to_other_member(conn):
    s1 = MemoryStore(conn, "ACC-100", "MEM-1")
    s1.save("secret", "only mine", scope="private")

    s2 = MemoryStore(conn, "ACC-100", "MEM-2")
    assert not any(f["key"] == "secret" for f in s2.visible())


def test_shared_fact_visible_to_all_members(conn):
    s1 = MemoryStore(conn, "ACC-100", "MEM-1")
    s1.save("office_location", "Tower B Floor 5", scope="shared")

    s2 = MemoryStore(conn, "ACC-100", "MEM-2")
    assert any(f["key"] == "office_location" for f in s2.visible())


def test_private_facts_across_members_are_independent(conn):
    s1 = MemoryStore(conn, "ACC-100", "MEM-1")
    s2 = MemoryStore(conn, "ACC-100", "MEM-2")
    s1.save("pref", "ground floor", scope="private")
    s2.save("pref", "top floor", scope="private")

    v1 = [f["value"] for f in s1.visible() if f["key"] == "pref"]
    v2 = [f["value"] for f in s2.visible() if f["key"] == "pref"]
    assert v1 == ["ground floor"]
    assert v2 == ["top floor"]


# ── MemoryStore: forget ───────────────────────────────────────────────────────

def test_forget_removes_matching_fact(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    store.save("temp_pref", "something", scope="private")
    removed = store.forget("temp_pref")
    assert removed == 1
    assert not any(f["key"] == "temp_pref" for f in store.visible())


def test_forget_does_not_remove_other_members_facts(conn):
    s1 = MemoryStore(conn, "ACC-100", "MEM-1")
    s2 = MemoryStore(conn, "ACC-100", "MEM-2")
    s2.save("secret", "MEM-2 only", scope="private")

    s1.forget("secret")           # MEM-1 tries to forget MEM-2's private fact
    assert any(f["key"] == "secret" for f in s2.visible())


def test_forget_returns_zero_when_nothing_matches(conn):
    store = MemoryStore(conn, "ACC-100", "MEM-1")
    assert store.forget("nonexistent_key") == 0


# ── MemoryStore: recency_only retrieval ───────────────────────────────────────

# 9 benchmark facts spanning 2026-01-01 → 2026-01-17
_BENCHMARK_FACTS = [
    ("floor_preference",  "prefer ground floor rooms",          "2026-01-01T10:00:00"),
    ("team_name",         "Falcon Squad",                       "2026-01-02T10:00:00"),
    ("meeting_schedule",  "daily standup at 9am",               "2026-01-03T10:00:00"),
    ("user_name",         "Aarav Singh",                        "2026-01-10T10:00:00"),
    ("vc_requirement",    "video conferencing required",        "2026-01-11T10:00:00"),
    ("meeting_link",      "meet.example.com falcon room",       "2026-01-12T10:00:00"),
    ("printer_location",  "floor 3 near the stairs",            "2026-01-15T10:00:00"),
    ("desk_number",       "desk 5-B-23",                        "2026-01-16T10:00:00"),
    ("badge_access",      "5th floor needs security badge",     "2026-01-17T10:00:00"),
]

# 9 queries; expected key = the fact that best answers the query.
#
# Keyword strategy (7/9 ≈ 78%): wins by matching content words.
# Recency-only  (3/9 ≈ 33%): only the 3 most recent facts (badge_access,
# desk_number, printer_location) happen to be the right answers.
#
# 2 keyword failures (Q1, Q3): target fact is old + query words have low
# overlap, so recency score of a newer irrelevant fact tips the blend.
_BENCHMARK_QUERIES = [
    # (query,                                        expected_key,       kw_wins, rc_wins)
    ("find me a space on a high floor",              "floor_preference",  False,   False),
    ("what is our team name",                        "team_name",         True,    False),
    ("do we still meet at nine",                     "meeting_schedule",  False,   False),
    ("what is my name in the system",                "user_name",         True,    False),
    ("does the room require video conferencing",     "vc_requirement",    True,    False),
    ("what is the meeting room link",                "meeting_link",      True,    False),
    ("where is the printer located",                 "printer_location",  True,    True),
    ("what is my desk number",                       "desk_number",       True,    True),
    ("how do I access the 5th floor",                "badge_access",      True,    True),
]


@pytest.fixture
def bench_conn(conn):
    """Inject benchmark facts with controlled timestamps."""
    conn.executemany(
        "INSERT INTO memory_facts "
        "  (account_id, member_id, scope, key, value, updated_at, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [("ACC-100", "MEM-1", "private", k, v, ts, "bench")
         for k, v, ts in _BENCHMARK_FACTS],
    )
    conn.commit()
    return conn


def test_recency_only_returns_newest_three(bench_conn):
    store = MemoryStore(bench_conn, "ACC-100", "MEM-1")
    results = store.retrieve("anything", limit=3, strategy="recency_only")
    keys = [f["key"] for f in results]
    assert keys == ["badge_access", "desk_number", "printer_location"]


def test_keyword_beats_recency_on_older_relevant_fact(bench_conn):
    """
    team_name is the 2nd oldest fact.  Recency-only never surfaces it
    in top-3; keyword strategy does because 'team' and 'name' match.
    """
    store = MemoryStore(bench_conn, "ACC-100", "MEM-1")
    kw = store.retrieve("what is our team name", limit=3, strategy="keyword")
    rc = store.retrieve("what is our team name", limit=3, strategy="recency_only")
    assert any(f["key"] == "team_name" for f in kw)
    assert not any(f["key"] == "team_name" for f in rc)


# ── LTM accuracy comparison benchmark ────────────────────────────────────────

def test_ltm_accuracy_keyword_vs_recency(bench_conn):
    """
    Run the full 9-query benchmark.

    keyword strategy   should achieve ≥ 7/9 (≈ 78%)
    recency_only       should achieve ≤ 3/9 (≈ 33%)
    """
    store = MemoryStore(bench_conn, "ACC-100", "MEM-1")
    kw_hits = 0
    rc_hits = 0

    for query, expected_key, _kw_flag, _rc_flag in _BENCHMARK_QUERIES:
        kw_top3 = store.retrieve(query, limit=3, strategy="keyword")
        rc_top3 = store.retrieve(query, limit=3, strategy="recency_only")
        if any(f["key"] == expected_key for f in kw_top3):
            kw_hits += 1
        if any(f["key"] == expected_key for f in rc_top3):
            rc_hits += 1

    n = len(_BENCHMARK_QUERIES)
    kw_acc = kw_hits / n
    rc_acc = rc_hits / n

    assert kw_acc >= 0.70, f"keyword accuracy {kw_acc:.0%} below expected ≥70%"
    assert rc_acc <= 0.40, f"recency accuracy {rc_acc:.0%} above expected ≤40%"
    assert kw_acc > rc_acc, "keyword strategy should outperform recency_only"


# ── ShortTermMemory ───────────────────────────────────────────────────────────

def test_stm_add_and_messages():
    stm = ShortTermMemory(maxlen=10)
    stm.add("user", "Hello")
    stm.add("assistant", "Hi!")
    msgs = stm.messages()
    assert len(msgs) == 2
    assert msgs[0] == {"role": "user", "content": "Hello"}
    assert msgs[1] == {"role": "assistant", "content": "Hi!"}


def test_stm_messages_strips_internal_tokens_field():
    stm = ShortTermMemory()
    stm.add("user", "test")
    for m in stm.messages():
        assert "_tokens" not in m


def test_stm_sliding_window_evicts_oldest():
    stm = ShortTermMemory(maxlen=3)
    for i in range(5):
        stm.add("user", f"msg {i}")
    msgs = stm.messages()
    assert len(msgs) == 3
    assert msgs[0]["content"] == "msg 2"


def test_stm_token_usage_tracks_count():
    stm = ShortTermMemory()
    stm.add("user", "abcd")          # 4 chars → 1 token
    stm.add("assistant", "abcdefgh") # 8 chars → 2 tokens
    usage = stm.token_usage()
    assert usage["tokens"] == 3
    assert usage["turns"] == 2


def test_stm_eviction_subtracts_tokens():
    stm = ShortTermMemory(maxlen=2)
    stm.add("user", "a" * 40)   # 10 tokens
    stm.add("user", "b" * 20)   # 5 tokens
    before = stm.token_usage()["tokens"]
    stm.add("user", "c" * 8)    # evicts first; adds 2 tokens
    after = stm.token_usage()["tokens"]
    assert after == before - 10 + 2


def test_stm_clear_resets_state():
    stm = ShortTermMemory()
    stm.add("user", "something")
    stm.clear()
    assert stm.messages() == []
    assert stm.token_usage()["tokens"] == 0


# ── TokenBudget ───────────────────────────────────────────────────────────────

def test_count_tokens_approximation():
    assert count_tokens("abcd") == 1
    assert count_tokens("abcdefgh") == 2
    assert count_tokens("") == 1   # max(1, 0//4)


def test_count_message_tokens_sums_all():
    msgs = [{"role": "user", "content": "abcd"},
            {"role": "assistant", "content": "abcdefgh"}]
    assert count_message_tokens(msgs) == 3


def test_token_budget_record_accumulates():
    b = TokenBudget(limit=100)
    b.record(10, 5)
    b.record(20, 15)
    assert b.prompt == 30
    assert b.completion == 20
    assert b.total == 50


def test_token_budget_remaining():
    b = TokenBudget(limit=100)
    b.record(60, 20)
    assert b.remaining() == 20


def test_token_budget_within_budget():
    b = TokenBudget(limit=50)
    b.record(30, 10)
    assert b.within_budget()
    b.record(10, 1)
    assert not b.within_budget()


def test_token_budget_trim_removes_oldest():
    b = TokenBudget(limit=1000)
    # Add enough usage to leave only room for 2 short messages.
    b.record(900, 0)
    msgs = [
        {"role": "user",      "content": "a" * 400},  # 100 tokens
        {"role": "assistant", "content": "b" * 400},  # 100 tokens
        {"role": "user",      "content": "c" * 4},    # 1 token
    ]
    # remaining=100, reserve=512 → budget negative → keep last 2
    trimmed = b.trim_messages(msgs, reserve=512)
    assert len(trimmed) <= 2


def test_token_budget_report_keys():
    b = TokenBudget(limit=200)
    b.record(50, 30)
    r = b.report()
    for key in ("prompt_tokens", "completion_tokens", "total_tokens",
                "limit", "remaining", "within_budget"):
        assert key in r


# ── ConversationState ─────────────────────────────────────────────────────────

def test_conversation_state_add_and_messages(conn):
    cs = ConversationState(conn, "ACC-100", "MEM-1")
    cs.add("user", "Book a room")
    cs.add("assistant", "Sure, which date?")
    msgs = cs.messages()
    assert len(msgs) == 2
    assert cs.turn == 2


def test_conversation_state_ltm_save_and_retrieve(conn):
    cs = ConversationState(conn, "ACC-100", "MEM-1")
    cs.save("floor_pref", "ground floor", scope="private")
    results = cs.retrieve("floor preference")
    assert any(f["key"] == "floor_pref" for f in results)


def test_conversation_state_ltm_scope_isolation(conn):
    cs1 = ConversationState(conn, "ACC-100", "MEM-1")
    cs2 = ConversationState(conn, "ACC-100", "MEM-2")
    cs1.save("secret", "only MEM-1", scope="private")
    assert not any(f["key"] == "secret" for f in cs2.visible())


def test_conversation_state_context_summary_includes_slots(conn):
    cs = ConversationState(conn, "ACC-100", "MEM-1")
    cs.slots["date"] = "2026-01-15"
    summary = cs.context_summary()
    assert "date=2026-01-15" in summary


def test_conversation_state_context_summary_includes_ltm(conn):
    cs = ConversationState(conn, "ACC-100", "MEM-1")
    cs.save("room_pref", "quiet room", scope="private")
    summary = cs.context_summary()
    assert "room_pref" in summary
