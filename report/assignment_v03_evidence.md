# Group 110, V03 assignment benchmark

The fixed test plan is [assignment_v03.json](../tests/test_data/assignment_v03.json). It exercises the application agent used by the CLI and the existing single-turn baseline. Each case uses its own temporary SQLite database. Each session starts a fresh Python process. Sessions within a case share only the case database, with their dates and member identities specified in the fixture.

Run from the repository root with Python 3.11 or later.

```powershell
python -m scripts.assignment_eval --output logs/assignment_v03_local.jsonl
```

The output path must be new. The offline run evaluates the original ReAct prompt, the baseline, and a shorter ReAct prompt. Use `--repeats 3` for repeated timing measurements. Case success requires every expected reply check and database check to pass. Reply checks inspect required or forbidden phrases on specific turns. Database checks verify changes and non-changes such as the exact booked slot, ownership, confirmation state, and duplicate writes. A tool failure can be part of a passing recovery scenario.

## Coverage

| Cases | Coverage and rationale |
|---|---|
| V03-01 to V03-04 | Read-only facilities requests exercise lookup and filtering. |
| V03-05 to V03-09 | Missing slots and identifiers exercise clarification. Two compound requests exercise whether both asks are handled. |
| V03-10 to V03-12 | Unrelated requests exercise explicit refusal and absence of booking changes. |
| V03-13 to V03-18 | Booking, denial, slot completion, maintenance, and cancellation exercise consent and final database state. |
| V03-19 to V03-24 | Invalid inputs, conflict recovery, idempotency, and process restart exercise persistence and safe failure. |
| V03-25 to V03-30 | Two-member isolation and the same customer on three different dates exercise visibility, replacement, forgetting, and past booking history. |

The JSONL manifest identifies the workload by SHA-256. Per-turn events link model requests, tool calls, and check results by case, session, and turn. A check's index is its 1-based position within the fixture's reply, exclusion, or state list. Log evidence contains numeric checks and outcomes, with no raw prompts, replies, arguments, member identifiers, or error messages.

## Live model and cost comparison

Install the optional clients with `python -m pip install google-genai openai`. Set `GEMINI_API_KEY` and `GROQ_API_KEY` in your shell. Create a local pricing JSON file with this structure and fill in the model IDs and published USD rates per million tokens for those exact models. Record the pricing source and date in the file. The runner uses the same inputs, temperature 0, and prompt pair for both providers. The manifest records model IDs, SDK versions, pricing, and run settings.

```json
{
  "gemini": {
    "model": "REPLACE_WITH_ENABLED_MODEL_ID",
    "input_per_million": null,
    "output_per_million": null,
    "source": "REPLACE_WITH_PROVIDER_PRICING_URL_AND_DATE"
  },
  "groq": {
    "model": "REPLACE_WITH_ENABLED_MODEL_ID",
    "input_per_million": null,
    "output_per_million": null,
    "source": "REPLACE_WITH_PROVIDER_PRICING_URL_AND_DATE"
  }
}
```

```powershell
python -m scripts.assignment_eval --live pricing.local.json --repeats 3 --output logs/assignment_v03_live.jsonl
```

Compare case success, median turn latency, and provider-reported token totals. End-to-end case success captures both the assistant reply and database behavior. Median turn latency measures typical user wait while limiting the effect of slow outliers. For monthly cost, the example assumes 50 sessions per workday across 22 workdays for an office desk. It multiplies the measured mean token cost across the fixed session mix by 1,100. Failed provider runs have no monthly estimate. Check individual case outcomes before calling the shorter prompt equivalent. Paid usage depends on the selected models, rates, and actual traffic.

## Evidence for the team report

The [offline evidence log](../logs/assignment_v03_offline.jsonl) is an unedited run. V03-13 shows the booking count before and after consent. V03-22 shows a rejected conflicting booking followed by a successful alternative. V03-24 shows a pending action confirmed in a fresh process. V03-30 checks persistent preference updates and forgetting across three dates.

The final PDF should use the verified live results once available. It also needs Prayogshala screenshots, a response-quality sample and rubric, the team contribution matrix with commit links and review evidence, and the faculty-accessible video link and timestamps. Disclose the AI assistance used to draft the test cases, runner, and evidence notes.

### Offline results

| Configuration | Cases passed | Estimated input tokens | Estimated output tokens |
|---|---:|---:|---:|
| ReAct with original prompt | 22/30 | 41,929 | 3,076 |
| Single-turn baseline | 12/30 | 2,125 | 2,195 |
| ReAct with shorter prompt | 22/30 | 22,021 | 3,076 |

The shorter prompt reduced estimated total token use by 44.2% and matched the original mock run on every case. The mock planner is rule-based, so the live comparison is needed to establish the quality and cost trade-off with real models.

Both agents missed the two compound requests and gave generic capability replies for two unrelated requests. ReAct passed all six multi-step cases and the pending-action restart case. It failed the past-booking refusal in V03-20 and the preference persistence cases V03-28 to V03-30. Those cases record gaps in the application exercised by the benchmark. The final evidence should be regenerated after any application fixes.
