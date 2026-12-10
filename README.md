# ServiceMate
**Group 110 | Variant V03 | AIMLCZG521**

Conversational agent for an office facilities desk — room bookings, availability checks, maintenance tickets, and shared/private memory for a shared team account.

## Contributors

| Member | ID | Tasks |
|--------|----|-------|
| Dinesh B M | 2025AA05364 | Task 1 (agent architecture), Task 2 (NLU) |
| Twinkle Jhamb | 2025AA05367 | Task 1 (ReAct agent, tools, DB), Task 3 (confirmation gate, restart recovery) |
| Mohammed Nihal Shareef | 2025AA05953 | Task 4 (LTM storage, retrieval strategies, conversation state, token budget) |

## File Map

### Member 1 — Dinesh B M

| File | Purpose |
|------|---------|
| `app.py` | Application orchestration (database + tools + ReAct agent) |
| `structured.py` | Structured output schema and NLU validation |
| `mock_brain.py` | Mock LLM (intent detection + entity extraction + Gemini backend) |
| `extract_lifecycle.py` | Agent lifecycle demo + NLU accuracy evaluation |
| `streamlit_app.py` | Streamlit chat interface |
| `prompts/system_prompt_v1.txt` | Initial system prompt |
| `prompts/system_prompt_v2.txt` | Improved system prompt (V03 rules, tool list) |
| `.streamlit/config.toml` | UI theme configuration |

### Member 2 — Twinkle Jhamb

| File | Purpose |
|------|---------|
| `agent.py` | Core ReAct agent (Understand → Plan → Act → Observe → Respond) |
| `baseline.py` | Baseline single-turn agent (evaluation comparison) |
| `tools/base.py` | Tool definitions — ToolError, ToolCtx, ToolResult, validators |
| `tools/facilities.py` | 6 office facilities tools + TOOLS registry |
| `db/database.py` | SQLite schema, get_conn(), reset_db(), seed() |
| `pending.py` | Pending action persistence (Task 3c/3d confirmation gate) |
| `tests/test_agent.py` | Agent behaviour tests (16 cases) |
| `tests/test_tools.py` | Tool unit tests (25 cases) |
| `tests/test_restart.py` | Restart recovery tests (8 cases) |

### Member 3 — Mohammed Nihal Shareef

| File | Purpose |
|------|---------|
| `conversation.py` | ConversationState — unified short-term + LTM context for the agent |
| `memory/short_term.py` | ShortTermMemory — sliding-window turn history with token tracking |
| `memory/store.py` | MemoryStore — LTM persistence; keyword+recency retrieval (78% vs 33%) |
| `tokens.py` | count_tokens(), TokenBudget — token counting and session budget management |
| `tests/test_memory.py` | Memory tests: scope isolation, LTM accuracy benchmark, STM, token budget |

## Quick Start

```bash
# Agent lifecycle demo + NLU accuracy eval (Task 1 & 2)
python3 extract_lifecycle.py

# Interactive REPL
python3 app.py

# Run all tests (Task 3)
pip install pytest
pytest tests/ -v

# Web UI
pip install streamlit
streamlit run streamlit_app.py
```

No third-party packages needed for the CLI demos — pure stdlib (Python 3.10+).

## Optional: Gemini backend

```bash
export SERVICEMATE_LLM=gemini
export GEMINI_API_KEY=<your-key>
python3 app.py
```

## Architecture

```
User utterance
      │
      ▼
 Understand ── mock_brain.llm_call(purpose='nlu')        [Member 1]
      │         detect_intent() + extract_entities()
      ▼         structured.parse_nlu() validates output
 Plan/Think ── mock_brain.llm_call(purpose='react')       [Member 2]
      │         ReAct step: tool | ask_user | final
      ▼
    Act ─────── tools/facilities.TOOLS[name](ctx, args)   [Member 2]
      │         write tools → needs_confirmation gate
      │         pending saved to DB (survives restart)
      ▼
  Observe ───── append to scratchpad
      │
      ▼
  Respond ───── natural-language answer to user
```

## V03 Shared Account Design
- All members share one `account_id` (ACC-100).
- `memory_facts.scope='shared'` → visible to all members.
- `memory_facts.scope='private'` → visible only to that member.
- Bookings and tickets are member-scoped — no cross-member cancellation.
