# Demo Script — Dinesh B M (2025AA05364)
# Segments: 0:00–1:00 (Launch) · 1:00–4:30 (Tasks 1 & 2)

---

## 0:00–1:00 — Launch and Introduction

**Run in terminal:**
```bash
cd /Users/I545956/Documents/Mtech/Sem3/ConvAI/Assignment1/servicemate
source .venv/bin/activate
export SERVICEMATE_LLM=mock
python3 -m streamlit run streamlit_app.py --server.port 8502
```

Open `http://localhost:8502` in browser. Show the welcome screen with the 5 quick-action buttons.

**Say:**
> "ServiceMate is our office facilities assistant for Group 110, Variant V03.
> It supports room availability, booking, modification, cancellation,
> maintenance tickets and preferences. We use synthetic data with a SQLite
> database. I will now walk through my tasks — architecture, prompts, NLU
> and structured output recovery."

---

## 1:00–2:00 — Architecture (Task 1)

**SCREEN:** Switch to report / architecture diagram showing 6 layers.

**Say:**
> "Six layers. Presentation: `streamlit_app.py` and `app.py`.
> Agent Core: `agent.py` — `_react_loop()` drives each planner step,
> `_decide()` calls the LLM, `pending.py` persists confirmation state.
> LLM Layer: dispatches to `mock_brain.py` or a live provider via `llm_call`.
> Tools: `tools/facilities.py` — six functions, all returning a typed ToolResult.
> Persistence: SQLite via `db/database.py` and `memory/store.py`.
> Evidence: `scripts/assignment_eval.py` — the 30-case benchmark."

---

## 2:00–2:45 — Prompt v1 vs v2 (Task 2)

**Run in terminal:**
```bash
wc -l prompts/system_prompt_v1.txt prompts/system_prompt_v2.txt
cat prompts/system_prompt_v1.txt
head -15 prompts/system_prompt_v2.txt
```

**Actual output:**
```
       3 prompts/system_prompt_v1.txt
      59 prompts/system_prompt_v2.txt
```

**Say:**
> "v1 is 3 lines — it names the assistant and says to confirm writes.
> v2 is 59 lines — it adds per-tool rules, structured JSON output format,
> V03 scope identity and explicit refusal guidance.
> Key design decision: v2 makes confirmation a contract in the prompt
> rather than relying on the planner to infer it."

---

## 2:45–3:30 — NLU Extraction (Task 2)

**Run in terminal — paste the full block:**
```bash
python3 - <<'PY'
import sys; sys.path.insert(0,'.')
from mock_brain import detect_intent, extract_entities
for q in [
    'Are there any rooms free tomorrow morning?',
    'Book Kite on 2026-01-16 from 14:00 to 15:00',
    'Cancel booking BK-9a386501',
    'Fix the lights on floor 3',
    'What do you remember about me?',
    'What is the weather today?',
]:
    print(detect_intent(q), extract_entities(q, '2026-01-15'), '|', q[:40])
PY
```

**Actual output:**
```
check_availability {'date': '2026-01-16'} | Are there any rooms free tomorrow mornin
book_room {'date': '2026-01-16', 'start': '14:00', 'end': '15:00', 'room': 'Kite'} | Book Kite on 2026-01-16 from 14:00 to 15
cancel_booking {'booking_id': 'BK-9a386501'} | Cancel booking BK-9a386501
raise_ticket {'floor': '3'} | Fix the lights on floor 3
recall_memory {} | What do you remember about me?
out_of_scope {'date': '2026-01-15'} | What is the weather today?
```

**Say:**
> "The mock brain is deterministic keyword matching.
> 'Tomorrow' resolves relative to session date 2026-01-15 — gives 2026-01-16.
> Weather is correctly flagged out-of-scope.
> I separated detect_intent from extract_entities so the ReAct planner
> and NLU path share extraction without being coupled."

---

## 3:30–4:00 — Structured Output Recovery (Task 2)

**Run in terminal — paste the full block:**
```bash
python3 - <<'PY'
import sys; sys.path.insert(0,'.')
from structured import parse_nlu
for text in ['book a room please', '{intent: book_room}',
             '{"intent":"fly_to_moon"}', '', '{}']:
    print(repr(text)[:35], '->', parse_nlu(text)['intent'])
PY
```

**Actual output:**
```
'book a room please'                -> unknown
'{intent: book_room}'               -> unknown
'{"intent":"fly_to_moon"}'          -> unknown
''                                  -> unknown
'{}'                                -> unknown
```

**Say:**
> "5 of 5 inputs parse without raising.
> parse_nlu wraps json.loads in try/except, validates intent against a
> known set and returns a safe default on any failure.
> No malformed LLM output can crash the agent loop."

---

## 4:00–4:30 — Tests and Commit (Task 2)

**Run in terminal:**
```bash
python3 -m pytest tests/test_agent.py tests/test_tools.py -q
git show db519e6 --stat
```

**Actual output:**
```
41 passed in 0.07s
```

**Say:**
> "41 tests pass. My commit db519e6 introduced the architecture —
> app.py, mock_brain.py, structured.py, both system prompts and
> the agent and tools test suites.
> 11 files, 1,643 lines added in one commit.
> One fix I made: parse_nlu originally raised KeyError on unknown intents —
> I added intent validation before returning to make recovery safe."

---

**Hand off to Twinkle at 4:30.**
