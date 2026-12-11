# ServiceMate — Architecture Diagrams

## High-Level Overview

```mermaid
flowchart LR
    User(["👤 User"])

    subgraph SM["ServiceMate System"]
        direction TB
        UI["🖥️ Presentation Layer\nStreamlit Chat UI · Info Panel"]
        Agent["🤖 Agent Core\nReAct Loop · Slot Filling · Confirmation Gate"]
        LLM["💬 LLM Layer\nMock · Groq · Gemini"]
        Tools["🔧 Facilities Tools\n6 domain tools · Read / Write"]
        DB[("🗄️ Persistence\nSQLite · Memory · Pending")]
    end

    Eval["📋 Evaluation\nBenchmark · Cost · Report"]

    User -->|"message"| UI
    UI -->|"handle_turn"| Agent
    Agent -->|"nlu / react"| LLM
    Agent -->|"tool calls"| Tools
    Tools --> DB
    Agent --> DB
    UI -->|"reply"| User
    Eval -.->|"tests"| Agent
```

---

## Detailed System Architecture

```mermaid
flowchart TD
    User(["👤 User"])

    subgraph UI["Presentation Layer"]
        Chat["💬 Chat Interface\nstreamlit_app.py"]
        Panel["📊 Info Panel\nBookings · Memory · Analytics"]
    end

    subgraph AgentCore["Agent Core  —  agent.py"]
        direction TB
        NLU["① Understand\nrun_nlu — extract intent + entities\nmerge into session slots"]
        Plan["② Plan\n_decide — ReAct call\ntool | ask_user | final"]
        Act["③ Act\n_run_tool — execute ToolCtx"]
        Obs["④ Observe\nappend result to scratchpad"]
        Resp["⑤ Respond\nreturn final answer string"]
        NLU --> Plan --> Act --> Obs
        Obs -->|"no final yet  ≤ 5 steps"| Plan
        Obs --> Resp
    end

    subgraph LLMLayer["LLM Layer  —  llm.py"]
        Mock["🤖 Mock Brain\nmock_brain.py\ndeterministic · offline"]
        Groq["⚡ Groq API\nQwen / Llama"]
        Gemini["✨ Gemini API\ngemini-flash-lite"]
    end

    subgraph ToolsLayer["Facilities Tools  —  tools/"]
        direction TB
        ReadTools["READ  (no confirmation)\n─────────────────\ncheck_room_availability\nlist_my_bookings\nget_room_info"]
        WriteTools["WRITE  (confirmation gate ✓)\n─────────────────\nbook_room\ncancel_booking\nraise_maintenance_ticket"]
    end

    subgraph PersistLayer["Persistence Layer"]
        DB[("🗄️ SQLite\nservicemate.db\n──────────\nrooms · bookings\ntickets · memory_events\npending_actions")]
        MemStore["🧠 Memory Store\nmemory/store.py\nprivate + shared facts"]
        PendingMod["⏳ Pending\npending.py\n24-hour confirmation\nsurvival across restarts"]
    end

    subgraph EvalLayer["Evaluation Layer"]
        AppPy["🖥️ app.py\nCLI application entry point"]
        Eval["📋 scripts/evaluate.py\n22-case V03 benchmark\nReAct vs Baseline comparison"]
        Cost["💰 scripts/model_cost.py\ntoken usage + cost estimation\nbefore/after optimisation"]
        OptPrompt["✏️ scripts/optimize_prompt.py\nprompt token count\ninstruction coverage analysis"]
        Evidence["📄 scripts/evidence.py\nruns eval suite\ngenerates logs/run.log + report.pdf"]
    end

    %% ── Request flow ──────────────────────────────────────────────────────────
    User       -->|"① user message"| Chat
    Chat       -->|"② handle_turn(text)"| NLU

    %% ── LLM calls ─────────────────────────────────────────────────────────────
    NLU        -->|"③ nlu call"| LLMLayer
    LLMLayer   -->|"④ intent + entities"| NLU
    Plan       -->|"⑤ react call"| LLMLayer
    LLMLayer   -->|"⑥ tool / ask / final"| Plan

    %% ── Tool execution ────────────────────────────────────────────────────────
    Act        -->|"⑦ tool call + args"| ToolsLayer
    ToolsLayer -->|"⑧ ToolResult"| Obs

    %% ── Response flow ─────────────────────────────────────────────────────────
    Resp       -->|"⑨ reply string"| Chat
    Chat       -->|"⑩ renders reply"| User
    Chat       -->|"⑪ sidebar refresh"| Panel
    Panel      -->|"bookings + memory shown"| User

    %% ── Persistence ───────────────────────────────────────────────────────────
    ToolsLayer <-->|"SQL"| DB
    MemStore   <-->|"SQL"| DB
    PendingMod <-->|"SQL"| DB
    AgentCore  <-->|"recall / save / forget"| MemStore
    AgentCore  <-->|"save / load / clear"| PendingMod

    %% ── Evaluation ────────────────────────────────────────────────────────────
    AppPy      -->|"drives"| AgentCore
    Eval       -->|"runs via"| AppPy
    Cost       -->|"reads"| DB
    Evidence   -->|"runs via"| AppPy
```

## Layer Descriptions

| Layer | Files | Responsibility |
|---|---|---|
| **Presentation** | `streamlit_app.py` | Streamlit chat UI + info panel |
| **Agent Core** | `agent.py` | 5-stage ReAct loop, slot filling, confirmation gate |
| **LLM** | `llm.py`, `mock_brain.py` | Backend dispatch: mock / Groq / Gemini |
| **Tools** | `tools/base.py`, `tools/facilities.py` | 6 domain tools; read tools run freely, write tools require confirmation |
| **Persistence** | `db/database.py`, `memory/store.py`, `pending.py` | SQLite for all state; memory survives sessions; pending survives restarts |
| **Evaluation** | `app.py`, `scripts/evaluate.py`, `scripts/model_cost.py`, `scripts/optimize_prompt.py`, `scripts/evidence.py` | CLI entry point; 22-case ReAct vs Baseline benchmark; cost/prompt analysis; evidence generation |

## Key Data Flows

### Normal turn (read intent)
```
① User sends message
② Chat calls handle_turn(text)
③ NLU call → intent + entities extracted
④ Slots merged and normalised
⑤ ReAct call → decide: tool | ask_user | final
⑥ Tool executed → SQL query → ToolResult
⑦ Result added to scratchpad → loop if no final
⑧ Final answer string returned
⑨ Chat renders reply to User
⑩ Sidebar refreshes bookings + memory panel
```

### Confirmation gate (write tools only)
```
⑦ book_room / cancel_booking / raise_ticket called
   → needs_confirmation = True
⑧ pending saved to DB  (survives restart)
⑨ Agent asks: "Shall I go ahead? (yes/no)"
⑩ User replies:
   yes → execute tool → commit → clear pending → reply
   no  → clear pending → "No problem" → reply
```

### AM/PM clarification (bare-number time input)
```
User: "10 11"  (no am/pm context)
Agent: "Did you mean 10:00 AM to 11:00 AM, or 10:00 PM to 11:00 PM?"
User: "am" / "pm"
Agent: proceeds with resolved time → tool call → result
```
