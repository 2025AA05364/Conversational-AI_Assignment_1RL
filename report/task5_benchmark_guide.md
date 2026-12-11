# Reproduce the Task 5 benchmark

Run these commands from the repository root with Python 3.11 or later. Use new output filenames for each run.

```powershell
python -m scripts.assignment_eval --target streamlit --output logs/v03_streamlit_offline.jsonl
python -m scripts.assignment_report logs/v03_streamlit_offline.jsonl --output report/v03_streamlit_offline.md
```

The Streamlit target uses the same agent factory as the demo without opening the UI. Every case uses its own temporary SQLite database, and each session starts in a fresh Python process. The default target is `cli`, which reproduces the existing command-line comparison. Both targets include the same single-turn baseline. The log records the chosen entry point and the SHA-256 of the fixed 30-case plan. An offline token count is an estimate.

## Live comparison

Install `google-genai` and `openai` in the benchmark environment, and set `GEMINI_API_KEY` and `GROQ_API_KEY` in the shell. Create a local JSON file with this structure. Fill in the exact enabled model IDs and their published USD-per-million-token rates. Keep credentials out of the pricing file.

```json
{
  "gemini": {
    "model": "YOUR_GEMINI_MODEL_ID",
    "input_per_million": null,
    "output_per_million": null,
    "source": "Provider pricing URL and date checked"
  },
  "groq": {
    "model": "YOUR_GROQ_MODEL_ID",
    "input_per_million": null,
    "output_per_million": null,
    "source": "Provider pricing URL and date checked"
  }
}
```

```powershell
python -m scripts.assignment_eval --target streamlit --live pricing.local.json --repeats 3 --output logs/v03_streamlit_live.jsonl
python -m scripts.assignment_report logs/v03_streamlit_live.jsonl --output report/v03_streamlit_live.md
```

Use case success for quality and median turn latency for typical response time. Compare original and shorter prompts within the same target and model. Compare individual case results even when the totals match. The report publishes before-and-after costs for a model when both live variants complete with provider-reported usage. The monthly estimate assumes 50 sessions per workday across 22 workdays. Keep the source JSONL with the report so the measurements can be checked against the log hash.
