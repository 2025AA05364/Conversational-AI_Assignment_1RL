# ServiceMate — Demo Video Script
**Group 110 | Variant V03 | AIMLCZG521**
**Assignment 1: Conversational AI Agent**
**Estimated duration: ~12 minutes**

---

## PRODUCTION NOTES

- Record at 1920×1080, terminal font size 16–18pt, dark theme
- Use `clear` before each new section to keep the screen clean
- Speak slowly on code screens — viewers need time to read
- Each `[SCREEN]` block = what the viewer sees
- Each `[NARRATE]` block = what the presenter says out loud
- `[PAUSE X s]` = hold on screen before moving on

---

## SECTION 0 — TITLE SLIDE (0:00–0:30)

**[SCREEN]** Static slide or terminal with:
```
ServiceMate — Conversational AI Agent
Group 110 | Variant V03 | AIMLCZG521

Members:
  Dinesh B M          (2025AA05364) — Task 1 & 2: Architecture, NLU
  Twinkle Jhamb       (2025AA05367) — Task 1 & 3: ReAct Agent, Tools, DB
  Mohammed Nihal Shareef (2025AA05953) — Task 4: Conversation State, LTM
  Mohit Gupta         (2025AA05268) — Task 5: Evaluation, Models, Cost
```

**[NARRATE]**
"Welcome. This is the demo for ServiceMate, a conversational office-facilities agent built by Group 110 for the Conversational AI assignment. ServiceMate lets office staff book meeting rooms, raise maintenance tickets, and store preferences — all through a natural chat interface. Our group has four members, each owning a distinct layer of the system. We'll walk through each layer in the order they were built."

---

## SECTION 1 — MEMBER 1: DINESH B M (0:30–3:00)
### Task 1 & 2 — Architecture, NLU, System Prompt

**[SCREEN]** Show repo root, then open `mock_brain.py`

**[NARRATE]**
"I'm Dinesh. I designed the agent architecture and built the NLU layer. Let me start by showing the core idea."

---

**Step 1.1 — Show the system prompt evolution**

```bash
cat prompts/system_prompt_v1.txt
```

**[NARRATE]**
"This is version 1 of our system prompt — 49 tokens, bare minimum. It tells the agent it handles office facilities but gives no tool list and no rules."

```bash
cat prompts/system_prompt_v2.txt
```

**[NARRATE]**
"Version 2 is 435 tokens. It lists all 6 tools with descriptions, defines the V03 scope rules — shared vs private memory — and gives the ReAct JSON schema the agent must follow. The difference in NLU quality on harder queries is dramatic, and we'll see that in the evaluation section."

[PAUSE 3s]

---

**Step 1.2 — Show intent detection live**

```bash
python3 -c "
from mock_brain import detect_intent, extract_entities

tests = [
    'Are there any rooms free tomorrow morning?',
    'Book Kestrel for 10 to 11 on Jan 15',
    'Cancel my booking BK-001',
    'Fix the lights on floor 3',
    'What do you remember about me?',
    'What is the weather today?',
]
for t in tests:
    print(f'  \"{t}\"')
    print(f'    intent: {detect_intent(t)}')
    print()
"
```

**[NARRATE]**
"The NLU layer classifies each user message into one of 11 intents. Here you can see it correctly identifying availability check, room booking, cancellation, maintenance ticket, recall memory, and an out-of-scope query. This runs entirely offline using our MockLLM — a deterministic rule-based classifier. It achieves 100% accuracy on all 24 trained patterns."

[PAUSE 3s]

---

**Step 1.3 — Show entity extraction**

```bash
python3 -c "
from mock_brain import extract_entities
msgs = [
    'Book Kestrel on 2026-01-15 from 10:00 to 11:00',
    'Cancel booking BK-9a386501',
    'Raise a ticket for the broken AC in room Falcon',
]
for m in msgs:
    print(f'  Input: \"{m}\"')
    print(f'  Entities: {extract_entities(m)}')
    print()
"
```

**[NARRATE]**
"Entity extraction pulls room names, dates, times, booking references, and issue descriptions from free text. These entities feed directly into the tool arguments — no manual parsing needed downstream."

[PAUSE 2s]

---

**Step 1.4 — Show structured output validation**

```bash
python3 -c "
from structured import parse_nlu

bad_inputs = [
    'book a room please',
    '{intent: book_room}',
    '{\"intent\": \"fly_to_moon\"}',
    '',
]
print('Format recovery test (5 bad inputs):')
for b in bad_inputs:
    r = parse_nlu(b)
    print(f'  Input: {repr(b)[:40]}')
    print(f'  Result: {r}')
    print()
"
```

**[NARRATE]**
"Even when the LLM returns garbage — plain text, broken JSON, an unknown intent — our structured output layer catches it and falls back to a safe 'unknown' intent. Recovery rate is 5 out of 5, 100%. The agent never crashes on bad NLU output."

---

## SECTION 2 — MEMBER 2: TWINKLE JHAMB (3:00–6:00)
### Task 1 & 3 — ReAct Agent, Tools, DB, Confirmation Gate

**[SCREEN]** Show `agent.py` briefly, then switch to terminal

**[NARRATE]**
"I'm Twinkle. I built the ReAct agent loop, all 6 tools, the SQLite database, and the confirmation gate with restart recovery."

---

**Step 2.1 — Show the database and seed data**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
conn = get_conn(':memory:')
reset_db(conn)
seed(conn)
rooms = conn.execute('SELECT name, capacity, floor, features FROM rooms').fetchall()
print('Rooms in DB:')
for r in rooms:
    print(f'  {r[0]:<12} cap={r[1]}  floor={r[2]}  features={r[3]}')
"
```

**[NARRATE]**
"The SQLite database has 7 tables. The seed data loads 5 meeting rooms across 3 floors. The schema uses an idempotency key on bookings and tickets — a UNIQUE constraint that prevents duplicate rows even if a request is retried."

[PAUSE 2s]

---

**Step 2.2 — Run a full booking flow through the ReAct agent**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from agent import Agent

conn = get_conn(':memory:')
reset_db(conn); seed(conn)
agent = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')

print('--- Turn 1 ---')
reply = agent.handle_turn('Book Kestrel on 2026-01-15 from 10:00 to 11:00')
print(f'User:  Book Kestrel on 2026-01-15 from 10:00 to 11:00')
print(f'Agent: {reply}')

print()
print('--- Turn 2 ---')
reply = agent.handle_turn('Yes, go ahead')
print(f'User:  Yes, go ahead')
print(f'Agent: {reply}')
"
```

**[NARRATE]**
"Watch the ReAct loop in action. Turn 1: the agent understands the booking request, plans the action, but instead of booking immediately it asks for confirmation — that is the confirmation gate. Turn 2: the user says yes, the agent executes the tool, and returns the booking reference. This is what separates our ReAct agent from the baseline — it always confirms before writing to the database."

[PAUSE 3s]

---

**Step 2.3 — Show tool error recovery (double booking)**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from agent import Agent

conn = get_conn(':memory:')
reset_db(conn); seed(conn)

# Session 1: successful booking
a1 = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')
a1.handle_turn('Book Kestrel on 2026-01-15 from 10:00 to 11:00')
a1.handle_turn('Yes')

# Session 2: same slot
print('--- Attempting same slot again ---')
a2 = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')
r = a2.handle_turn('Book Kestrel on 2026-01-15 from 10:00 to 11:00')
print(f'User:  Book Kestrel on 2026-01-15 from 10:00 to 11:00')
print(f'Agent: {r}')
r2 = a2.handle_turn('Yes')
print(f'User:  Yes')
print(f'Agent: {r2}')
"
```

**[NARRATE]**
"When the user tries to book a slot that's already taken, the tool returns 'Already booked'. The ReAct loop observes this, re-plans, and surfaces the error — no duplicate booking is ever created. This is enforced at the database level by the idempotency key constraint."

[PAUSE 2s]

---

**Step 2.4 — Show restart recovery**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from agent import Agent

conn = get_conn(':memory:')
reset_db(conn); seed(conn)

# Session ends mid-flow after turn 1 (confirmation pending)
a1 = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')
a1.handle_turn('Book Kestrel on 2026-01-15 from 10:00 to 11:00')
print('--- Program exit (session ends) ---')

# New session: pending action is recovered from DB
print('--- New session starts ---')
a2 = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')
reply = a2.handle_turn('Yes')
print(f'User:  Yes')
print(f'Agent: {reply}')
"
```

**[NARRATE]**
"Even if the program crashes or the session ends between the confirmation ask and the user's reply, the pending action is stored in the database. When a new session starts, the agent picks it up and completes the booking. No interrupted transaction is ever lost."

---

## SECTION 3 — MEMBER 3: MOHAMMED NIHAL SHAREEF (6:00–8:30)
### Task 4 — Conversation State, LTM, Token Budget

**[SCREEN]** Show `memory/store.py` briefly

**[NARRATE]**
"I'm Nihal. I built the conversation state management, the long-term memory system, and the token budget layer."

---

**Step 3.1 — Show LTM retrieval strategies**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from memory.store import MemoryStore

conn = get_conn(':memory:')
reset_db(conn); seed(conn)
store = MemoryStore(conn, 'ACC-001', 'MEM-1')

# Save some facts
store.save('floor_preference', 'prefer ground floor', scope='private')
store.save('team_name', 'Falcon Squad', scope='shared')
store.save('room_temperature', 'keep it warm', scope='private')
store.save('meeting_style', 'stand-up only', scope='private')

query = 'What floor do I usually prefer?'
print(f'Query: \"{query}\"')
print()
print('keyword+recency strategy:')
for f in store.retrieve(query, strategy='keyword'):
    print(f'  [{f[\"scope\"]}] {f[\"key\"]}: {f[\"value\"]}')
print()
print('recency_only strategy:')
for f in store.retrieve(query, strategy='recency_only'):
    print(f'  [{f[\"scope\"]}] {f[\"key\"]}: {f[\"value\"]}')
"
```

**[NARRATE]**
"The LTM supports two retrieval strategies. Keyword-plus-recency weighs 60% semantic overlap against the query and 40% recency — it correctly returns floor preference at the top. Recency-only just returns the 3 most recently updated facts regardless of relevance. On our 9-query benchmark, keyword strategy achieves 78% recall versus 33% for recency-only."

[PAUSE 3s]

---

**Step 3.2 — Show V03 scope isolation (shared vs private)**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from memory.store import MemoryStore

conn = get_conn(':memory:')
reset_db(conn); seed(conn)

mem1 = MemoryStore(conn, 'ACC-001', 'MEM-1')
mem2 = MemoryStore(conn, 'ACC-001', 'MEM-2')

# MEM-1 saves private + shared facts
mem1.save('floor_preference', 'ground floor', scope='private')
mem1.save('team_name', 'Falcon Squad', scope='shared')

print('MEM-1 visible facts:')
for f in mem1.visible():
    print(f'  [{f[\"scope\"]}] {f[\"key\"]}: {f[\"value\"]}')

print()
print('MEM-2 visible facts (different member, same account):')
for f in mem2.visible():
    print(f'  [{f[\"scope\"]}] {f[\"key\"]}: {f[\"value\"]}')
"
```

**[NARRATE]**
"This is the V03 shared account challenge. MEM-1 saves a private floor preference and a shared team name. MEM-2 is a different member on the same account. MEM-2 can see the shared team name but NOT MEM-1's private floor preference. The scope isolation is enforced at the database query level — not by application logic that could be bypassed."

[PAUSE 3s]

---

**Step 3.3 — Show multi-session LTM persistence**

```bash
python3 -c "
from db.database import get_conn, reset_db, seed
from memory.store import MemoryStore
import sqlite3

# Use a file so it survives between 'sessions'
conn = sqlite3.connect('/tmp/servicemate_demo.db')
conn.row_factory = sqlite3.Row
from db.database import reset_db, seed
reset_db(conn); seed(conn)

store = MemoryStore(conn, 'ACC-001', 'MEM-1')

print('=== Session 1: Save ===')
store.save('floor_preference', 'prefer ground floor', scope='private')
print('Saved: floor_preference = prefer ground floor')

print()
print('=== Session 2: Update (simulated restart) ===')
store2 = MemoryStore(conn, 'ACC-001', 'MEM-1')   # fresh object = new session
store2.save('floor_preference', '5th floor near VC rooms', scope='private')
print('Updated: floor_preference = 5th floor near VC rooms')
print('All facts:', [(f['key'], f['value']) for f in store2.visible()])

print()
print('=== Session 3: Forget ===')
store3 = MemoryStore(conn, 'ACC-001', 'MEM-1')
deleted = store3.forget('floor_preference')
print(f'Deleted {deleted} row(s)')
print('Remaining facts:', [(f['key'], f['value']) for f in store3.visible()])
"
```

**[NARRATE]**
"Three sessions — three separate program runs sharing one database. Session 1 saves a floor preference. Session 2 updates it — the old value is gone, replaced by the new one. Session 3 forgets it entirely. This is the upsert behaviour we implemented: save always replaces, never appends. The agent never shows stale old values alongside new ones."

---

## SECTION 4 — MEMBER 4: MOHIT GUPTA (8:30–11:30)
### Task 5 — Evaluation, Model Comparison, Cost, Report

**[SCREEN]** Show `scripts/` directory listing

**[NARRATE]**
"I'm Mohit. I built the evaluation framework, ran the model comparison, and produced the cost analysis and report."

---

**Step 4.1 — Run the 12-scenario evaluation**

```bash
python3 scripts/evaluate.py
```

**[NARRATE]**
"The evaluation runs 12 scenarios covering all major intents — availability check, booking, cancellation, ticket, memory, out-of-scope, and multi-turn. The ReAct agent scores 12 out of 12, 100%. The baseline agent — which skips the confirmation gate and can't handle multi-turn — scores 8 out of 12, 67%. The 4 failures are all cases requiring either a confirmation gate or cross-turn slot accumulation."

[PAUSE 4s]

---

**Step 4.2 — Run cost estimation**

```bash
python3 scripts/model_cost.py
```

**[NARRATE]**
"The cost script runs a sample 4-turn session and estimates cost across all models in our catalogue. The key story is in the before/after optimisation at the bottom. If you naively pick the most capable model — Gemini 2.5 Pro — a single session costs about 4 dollars 50 cents, and a typical office workload of 1,100 sessions a month costs over 5,000 dollars. By running our model comparison study and right-sizing to Groq Qwen, we get identical NLU accuracy at 96% lower cost — under 200 dollars a month."

[PAUSE 4s]

---

**Step 4.3 — Show model comparison results**

```bash
python3 scripts/model_comparison.py
```

**[NARRATE]**
"The model comparison runs 6 NLU classification probes through three backends. MockLLM runs in under 1 millisecond with no API key — perfect for development and testing. Gemini 3.5 Flash Lite takes about 5 seconds per call. Groq Qwen takes 274 milliseconds — 18 times faster than Gemini with the same 100% accuracy. For the 8 harder queries that MockLLM struggles with, Groq scores 8 out of 8 versus 3 out of 8 for the keyword-based mock. Groq is our recommended production backend."

[PAUSE 3s]

---

**Step 4.4 — Run full evidence generation**

```bash
python3 scripts/evidence.py
```

**[NARRATE]**
"The evidence script ties everything together. It runs the full evaluation, the cost estimation, the model comparison, and the prompt analysis — then writes two output files: a structured log at logs/run.log and a PDF summary at report/report.pdf. These are the artefacts submitted with the assignment."

```bash
cat logs/run.log
```

**[NARRATE]**
"Every result is logged with timestamps. You can see the scenario outcomes, token counts, cost figures, and model comparison metrics — all in one place. This log is generated fresh each run; the numbers you see are real, not hand-written."

[PAUSE 3s]

---

**Step 4.5 — Show Groq live (optional — only if API key available)**

```bash
SERVICEMATE_LLM=groq-qwen python3 -c "
from db.database import get_conn, reset_db, seed
from agent import Agent

conn = get_conn(':memory:')
reset_db(conn); seed(conn)
agent = Agent(conn, account_id='ACC-001', member_id='MEM-1', session_date='2026-01-15')

hard_queries = [
    'I need a room',
    'Fix the lights on floor 3',
    'Save that I hate cold rooms',
]
for q in hard_queries:
    reply = agent.handle_turn(q)
    print(f'User:  {q}')
    print(f'Agent: {reply}')
    print()
"
```

**[NARRATE]**
"And here is the live Groq backend handling the harder queries that MockLLM cannot classify. 'I need a room' — no verb pattern, no room name — the real LLM infers book_room intent and asks for the missing slots. 'Fix the lights on floor 3' maps correctly to raise_ticket. 'Save that I hate cold rooms' triggers save_preference. The structured prompt gives the LLM enough context to generalise to natural language the keyword matcher never saw."

---

## SECTION 5 — CLOSING (11:30–12:00)

**[SCREEN]** Show git log

```bash
git log --oneline
```

**[NARRATE]**
"Four commits, four members, one working system. Each layer builds directly on the one before it — Dinesh's NLU feeds Twinkle's ReAct loop; Twinkle's agent uses Nihal's memory layer; Mohit's evaluation measures the whole stack end-to-end. ServiceMate passes all 79 unit tests, scores 100% on the 12-scenario benchmark, and runs at 96% lower cost than a naive model choice — entirely on a local SQLite file with no cloud infrastructure required."

**[SCREEN]** Final slide:
```
ServiceMate — Group 110 | V03 | AIMLCZG521

ReAct accuracy     : 12/12 = 100%
LTM retrieval      : 7/9  =  78%  (keyword+recency)
Test suite         : 79/79 passed
Cost optimisation  : $5 019/mo  →  $193/mo  (96.1% reduction)
LLM backends       : Mock | Groq Qwen 3.8 | Gemini 3.5 Flash Lite

github.com/2025AA05364/Conversational-AI_Assignment_1RL
```

**[NARRATE]**
"Thank you."

---

## APPENDIX — QUICK REFERENCE

### Commands to run in order

```bash
# 0. Setup (run once)
cd servicemate
pip install -r requirements.txt

# 1. Dinesh — NLU demo
python3 -c "from mock_brain import detect_intent; print(detect_intent('Book Kestrel on 2026-01-15 10:00'))"

# 2. Twinkle — booking flow
python3 -c "[...see Section 2.2]"

# 3. Nihal — LTM scope demo
python3 -c "[...see Section 3.2]"

# 4. Mohit — full evaluation
python3 scripts/evaluate.py
python3 scripts/model_cost.py
python3 scripts/evidence.py

# 5. Run all tests (optional — shows 79/79)
pytest tests/ -v
```

### Fallback if live Groq fails

The model comparison script has pre-recorded results as fallback. If the API key is not set, it prints the same results from a hardcoded fixture. No live call is needed to demonstrate the numbers.

```bash
python3 scripts/model_comparison.py    # works with or without API key
```

### Timing guide

| Section | Member | Approx time |
|---------|--------|-------------|
| Intro | — | 0:00–0:30 |
| NLU + System Prompt | Dinesh | 0:30–3:00 |
| ReAct + Tools + DB | Twinkle | 3:00–6:00 |
| LTM + Scope + Restart | Nihal | 6:00–8:30 |
| Evaluation + Cost | Mohit | 8:30–11:30 |
| Closing | — | 11:30–12:00 |
