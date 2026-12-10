# ServiceMate — Individual Contribution (Dinesh B M)
**Group 110 | Variant V03 | AIMLCZG521**
**Author: Dinesh B M (2025AA05364)**

## Tasks Covered
- **Task 1** — Agent architecture: SQLite schema, 6 domain tools, ReAct lifecycle
- **Task 2** — NLU: intent detection (11 intents), entity extraction, Gemini + mock backends

## File Map

| File | Purpose |
|------|---------|
| `app.py` | Application orchestration (database + tools + ReAct agent) |
| `structured.py` | Structured output schema and NLU validation |
| `prompts/system_prompt_v1.txt` | Initial system prompt |
| `prompts/system_prompt_v2.txt` | Improved system prompt (V03 rules, tool list) |
| `mock_brain.py` | Mock LLM implementation (intent detection + entity extraction) |
| `extract_lifecycle.py` | Agent lifecycle demo + NLU accuracy evaluation |
| `streamlit_app.py` | Streamlit chat interface |
| `.streamlit/config.toml` | UI theme configuration |

## Quick Start

```bash
# Task 1 — agent lifecycle demo + token trace
python3 extract_lifecycle.py

# Task 2 — NLU accuracy eval (included in above, or standalone)
python3 -c "from extract_lifecycle import run_nlu_eval; run_nlu_eval()"

# Interactive REPL
python3 app.py

# Web UI (requires: pip install streamlit)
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
 Understand ── mock_brain.llm_call(purpose='nlu')
      │         detect_intent() + extract_entities()
      ▼         structured.parse_nlu() validates output
 Plan/Think ── mock_brain.llm_call(purpose='react')
      │         ReAct step: tool | ask_user | final
      ▼
    Act ─────── TOOLS[tool_name](ctx, args)
      │         write tools: needs_confirmation gate
      ▼
  Observe ───── append to scratchpad
      │
      ▼
  Respond ───── natural-language answer to user
```

### V03 Shared Account
- All members share one `account_id` (ACC-100).
- `memory_facts.scope='shared'` → visible to all members.
- `memory_facts.scope='private'` → visible only to that member.
- Bookings and tickets are member-scoped (no cross-member cancellation).
