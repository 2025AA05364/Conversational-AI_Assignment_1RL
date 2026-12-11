# ServiceMate — Demo Recording Script

Group 110 | V03 | AIMLCZG521 — 16-minute demo, all four members.

---

## Preparation (before recording)

```bash
cd <repo root>
source .venv/bin/activate
export SERVICEMATE_LLM=mock
git status --short
git log -5 --oneline
```

Confirm output shows a clean working tree and recent commits. Have the report PDF open on a second screen.

---

## 0:00–1:00 — Launch and introduction (Dinesh)

```bash
python3 -m streamlit run streamlit_app.py \
  --server.address 127.0.0.1 \
  --server.port 8502 \
  --server.headless true
```

Open `http://127.0.0.1:8502` in the browser. Show the welcome screen with the 5 quick-action buttons.

> "ServiceMate is our office facilities assistant for Group 110, Variant V03. It supports room availability, booking, modification, cancellation, maintenance tickets and preferences. We use synthetic data with a SQLite database. The four of us will now each demonstrate our own component."

---

## 1:00–4:30 — Dinesh B M (2025AA05364) — Tasks 1 & 2

**SCREEN:** Show architecture diagram in report (6 layers). Point to each.

> "Six layers: Presentation is `streamlit_app.py` and `app.py`. Agent Core is `agent.py` — `_react_loop()` drives each planner step, `_decide()` calls the LLM, `pending.py` persists confirmation state. The LLM layer dispatches to `mock_brain.py` or a live provider via `llm_call`. Tools are in `tools/facilities.py` — six functions, all returning a typed `ToolResult`. Persistence is SQLite via `db/database.py`. Evidence is produced by `scripts/assignment_eval.py`."

**SCREEN:** Show prompt comparison.

```bash
wc -l prompts/system_prompt_v1.txt prompts/system_prompt_v2.txt
cat prompts/system_prompt_v1.txt
head -15 prompts/system_prompt_v2.txt
```

> "v1 is 3 lines — it names the assistant and says to confirm writes. v2 is 59 lines — it adds per-tool rules, structured JSON output, V03 scope identity and explicit refusal guidance. The key design decision: v2 makes confirmation a contract in the prompt rather than relying on the planner to infer it."

**SCREEN:** NLU extraction.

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

**Expected output:**
```
check_availability  {'date': '2026-01-16'}        | Are there any rooms free tomorrow...
book_room           {'date':... 'room': 'Kite'}   | Book Kite on 2026-01-16...
cancel_booking      {'booking_id': 'BK-9a386501'} | Cancel booking BK-9a386501
raise_ticket        {'floor': '3'}                | Fix the lights on floor 3
recall_memory       {}                             | What do you remember about me?
out_of_scope        {'date': '2026-01-15'}         | What is the weather today?
```

> "The mock brain is deterministic keyword matching. 'Tomorrow' resolves relative to session date 2026-01-15. Weather is out-of-scope. I separated `detect_intent` from `extract_entities` so the ReAct planner and NLU path share extraction without being coupled."

**SCREEN:** Structured output recovery.

```bash
python3 - <<'PY'
import sys; sys.path.insert(0,'.')
from structured import parse_nlu
for text in ['book a room please', '{intent: book_room}',
             '{"intent":"fly_to_moon"}', '', '{}']:
    print(repr(text)[:35], '->', parse_nlu(text)['intent'])
PY
```

**Expected output:**
```
'book a room please'         -> unknown
'{intent: book_room}'        -> unknown
'{"intent":"fly_to_moon"}'   -> unknown
''                           -> unknown
'{}'                         -> unknown
```

> "5 of 5 inputs parse without raising. `parse_nlu` wraps `json.loads` in try/except, validates intent against a known set, returns a safe default on any failure. No input can crash the agent loop."

**SCREEN:** Tests and commit.

```bash
python3 -m pytest tests/test_agent.py tests/test_tools.py -q
git show db519e6 --stat
```

**Expected:** `41 passed in 0.09s`

> "My initial commit `db519e6` introduced the architecture, `mock_brain.py`, `structured.py`, the system prompts and the agent and tools tests. One issue I fixed: `parse_nlu` originally raised `KeyError` on unknown intents — I added intent validation before returning. For generation settings: temperature is fixed at 0 in the live adapter for repeatability; a controlled comparison is planned but not yet measured."

---

## 4:30–8:00 — Twinkle Jhamb (2025AA05367) — Tasks 1, 3 & 6

**SCREEN:** Show `agent.py` → `_react_loop`, `tools/facilities.py` → `book_room` / `modify_booking`, PR #1 on GitHub.

> "I built the ReAct loop, tools, database layer and confirmation workflow. The improvement I added is confirmed booking modification. During development, a polite request to change the pending time was being interpreted as confirmation, and modification clarification was incorrectly switching to cancellation. I fixed confirmation matching, preserved the modification intent and cleared stale slots."

**SCREEN:** Full booking + modification flow.

```bash
python3 - <<'PY'
from db.database import get_conn, seed
from agent import Agent
c = get_conn(':memory:'); seed(c)
a = Agent(c, session_date='2026-01-15')
def turn(q):
    print('User: ', q)
    print('Agent:', a.handle_turn(q), '\n')

turn('Book Kite on 2026-01-16 from 14:00 to 15:00')
turn('Please change the time to 10 am to 11 am')
print('DB rows before Yes:', c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0])
turn('Yes')

row = c.execute('SELECT booking_id,start,end,status FROM bookings').fetchone()
print('Created:', dict(row))
bid = row['booking_id']

turn(f'Modify booking {bid}')
turn('time')
turn('11 am to 11:30 am')
print('Before approval:', dict(c.execute(
    'SELECT start,end,status FROM bookings WHERE booking_id=?',(bid,)).fetchone()))
turn('Yes')
print('After approval: ', dict(c.execute(
    'SELECT start,end,status FROM bookings WHERE booking_id=?',(bid,)).fetchone()))
print('Total rows:', c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0])
PY
```

**Expected output:**
```
User:  Book Kite on 2026-01-16 from 14:00 to 15:00
Agent: Book Kite on 2026-01-16 2:00 PM–3:00 PM for you. Shall I go ahead? (yes/no)

User:  Please change the time to 10 am to 11 am
Agent: I've updated your booking time. Book Kite on 2026-01-16 10:00 AM–11:00 AM for you. Shall I go ahead? (yes/no)

DB rows before Yes: 0
Agent: Booked Kite on 2026-01-16 10:00 AM–11:00 AM. Ref BK-xxxxxxxx.
Created: {'booking_id': 'BK-...', 'start': '10:00', 'end': '11:00', 'status': 'booked'}

Agent: What would you like to change: the room, date or time?
Agent: Please provide the new start and end times...
Agent: Modify booking BK-... Revised: Kite 11:00 AM–11:30 AM. Shall I go ahead? (yes/no)

Before approval: {'start': '10:00', 'end': '11:00', 'status': 'booked'}
Agent: Booking BK-... successfully updated. Kite on 2026-01-16 11:00 AM–11:30 AM.
After approval:  {'start': '11:00', 'end': '11:30', 'status': 'booked'}
Total rows: 1
```

> "Zero rows before the first Yes — nothing written until consent. Same booking ID after modification. One row total — no duplicate. The update validates ownership, active status, date and slot availability."

**SCREEN:** Regression tests.

```bash
python3 -m pytest tests/test_modify_booking.py tests/test_restart.py -q
```

**Expected:** `15 passed in 0.09s`

**SCREEN:** Separate-process restart.

```bash
export DEMO_DB=$(mktemp /tmp/sm-restart-XXXXXX.db)

python3 - <<'PY'
import os
from db.database import get_conn, seed
from agent import Agent
c = get_conn(os.environ['DEMO_DB']); seed(c)
a = Agent(c, session_date='2026-01-15')
print(a.handle_turn('Book Kite on 2026-01-16 from 14:00 to 15:00'))
c.close()
PY

python3 - <<'PY'
import os
from db.database import get_conn
from agent import Agent
c = get_conn(os.environ['DEMO_DB'])
a = Agent(c, session_date='2026-01-16')
print('Pending recovered:', bool(a.pending))
print(a.handle_turn('Yes'))
print('Booking count:', c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0])
c.close()
PY
```

**Expected output:**
```
Book Kite on 2026-01-16 2:00 PM–3:00 PM for you. Shall I go ahead? (yes/no)
Pending recovered: True
Booked Kite on 2026-01-16 2:00 PM–3:00 PM. Ref BK-xxxxxxxx.
Booking count: 1
```

> "Two completely separate Python processes share one SQLite file. The first exits before confirming. The second recovers the pending action from the database — `pending.py` persists it — and confirms. Booking count is 1. This is the restart scenario V03-24."

---

## 8:00–11:30 — Mohammed Nihal Shareef (2025AA05953) — Task 4 & V03

**SCREEN:** Show `memory/store.py` → `save` / `visible` / `forget`, `memory/short_term.py`, `tokens.py`.

> "My component stores durable facts separately from short-term history. Shared facts are visible to both members; private preferences are member-scoped. I'll show three separate processes sharing one database."

**SCREEN:** V03 scoped memory across processes.

```bash
export MEM_DB=$(mktemp /tmp/sm-memory-XXXXXX.db)

# Process 1 — save facts
python3 - <<'PY'
import os
from db.database import get_conn, seed
from memory.store import MemoryStore
c = get_conn(os.environ['MEM_DB']); seed(c)
m1 = MemoryStore(c,'ACC-100','MEM-1')
m1.save('floor_preference','ground floor', scope='private')
m1.save('team_name','Falcon Squad', scope='shared')
print('MEM-1:', [(f['key'],f['value'],f['scope']) for f in m1.visible()])
from memory.store import MemoryStore as MS
print('MEM-2:', [(f['key'],f['value'],f['scope']) for f in MS(c,'ACC-100','MEM-2').visible()])
c.close()
PY

# Process 2 — update
python3 - <<'PY'
import os
from db.database import get_conn
from memory.store import MemoryStore
c = get_conn(os.environ['MEM_DB'])
m = MemoryStore(c,'ACC-100','MEM-1')
m.save('floor_preference','5th floor', scope='private')
print('After update:', [(f['key'],f['value']) for f in m.visible()])
c.close()
PY

# Process 3 — forget
python3 - <<'PY'
import os
from db.database import get_conn
from memory.store import MemoryStore
c = get_conn(os.environ['MEM_DB'])
m = MemoryStore(c,'ACC-100','MEM-1')
print('Deleted:', m.forget('floor_preference'))
print('After forget:', [(f['key'],f['value']) for f in m.visible()])
c.close()
PY
```

**Expected output:**
```
MEM-1: [('floor_preference','ground floor','private'), ('team_name','Falcon Squad','shared')]
MEM-2: [('team_name','Falcon Squad','shared')]

After update: [('team_name','Falcon Squad'), ('floor_preference','5th floor')]

Deleted: 1
After forget: [('team_name','Falcon Squad')]
```

> "MEM-2 never sees the private floor preference — only the shared team name. Each process reads from the same file. The update replaces the value in-place using the same key. `forget` returns 1 — one row removed. It cannot remove another member's private fact."

**SCREEN:** Memory tests.

```bash
python3 -m pytest tests/test_memory.py -q
```

**Expected:** `38 passed in 0.08s`

> "Tests cover private/shared isolation, the `save_note` quick-save path, duplicate prevention, the LTM retrieval comparison — keyword strategy achieves 7 of 9 queries correctly (78%), recency-only achieves 3 of 9 (33%) — and short-term window eviction. The sliding window limits context growth; the keyword strategy retrieves semantically relevant older facts that recency-only misses."

---

## 11:30–15:00 — Mohit Gupta (2025AA05268) — Tasks 5 & 7

**SCREEN:** Fresh benchmark run.

```bash
STAMP=$(date +%Y%m%d_%H%M%S)
python3 -m scripts.assignment_eval \
  --target streamlit \
  --output "logs/demo_${STAMP}.jsonl"
```

Wait for it to finish (~10 seconds), then show results:

```bash
python3 -c "
import json, sys
with open('logs/demo_${STAMP}.jsonl') as f:
    for line in f:
        e = json.loads(line)
        if e['event'] == 'summary' and e['agent'] != 'baseline':
            print(e['agent'], 'compact='+str(e['compact']),
                  str(e['passed'])+'/'+str(e['total']),
                  'in='+str(e['prompt_tokens']),
                  'out='+str(e['completion_tokens']))
"
```

**Expected output:**
```
react compact=False  30/30  in=37520  out=3270
react compact=True   30/30  in=27566  out=3270
```

> "30 of 30 cases pass on both standard and compact ReAct. The compact prompt reduces input tokens from 37,520 to 27,566 — a 26.5% reduction — with zero change in case success. Baseline achieves 16 of 30: it passes reads and simple refusals but fails all multi-step, confirmation, restart and V03 isolation cases. These are offline mock estimates; latency and billing tokens are from live provider runs."

**SCREEN:** Full test suite.

```bash
python3 -m pytest tests/ -q
```

**Expected:** `98 passed, 24 warnings in 0.34s`

**SCREEN:** Show live model results (if available) or narrate from report.

> "For live model comparison: Groq Qwen 3.8B-27B achieves 30 of 30 at 2,219 ms median latency, costing $0.1305 per month at 1,100 sessions. Gemini 2.0 Flash Lite achieves 30 of 30 at 3,735 ms, costing $0.1562 per month. We recommend Groq — lower latency, lower cost, same accuracy. Monthly cost = sessions per month × mean per-session cost from the live log."

**SCREEN:** Contribution matrix in report (Table 11).

```bash
git show e1ba227 --stat
```

> "My initial commit introduced the evaluation pipeline, `assignment_eval.py`, the live adapter and cost model. The archived BITS benchmark is preserved unchanged in `logs/assignment_v03_offline.jsonl`."

---

## 15:00–16:00 — Closing (all members)

```bash
git log --oneline -8
git tag --list assignment-1
```

> "ServiceMate demonstrates confirmation, dependent tool calls, durable state and scoped memory. The offline benchmark achieves 30 of 30 ReAct and 16 of 30 baseline with a 26.5% token reduction using compact prompting. Twinkle's booking modification preserves the booking reference and is covered by regression tests. Our full test suite: 98 passed. Remaining gaps — video URL, faculty access, human review scores — are explicitly flagged in the report rather than estimated. Thank you."

---

**After recording:** fill in the video URL, faculty name, peer review commit references and any difference from the expected outputs shown above into the report before final submission.
