"""Summarize Task 5 directly from a single assignment benchmark JSONL log."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def build_report(log_bytes: bytes) -> str:
    records = [json.loads(line) for line in log_bytes.splitlines() if line.strip()]
    if not records or records[0].get("event") != "manifest":
        raise ValueError("Expected an assignment benchmark log with a manifest")
    manifest = records[0]
    summaries = {}
    for record in records:
        if record["event"] == "summary":
            key = (record["agent"], record["provider"], record["model"], record["compact"])
            if key in summaries:
                raise ValueError("Duplicate benchmark summary")
            summaries[key] = record

    expected_total = manifest["cases"] * manifest["repeats"]
    expected_turns = manifest.get("turns_per_variant")
    providers = manifest.get("pricing", {})
    lines = [
        "# Task 5 benchmark results",
        "",
        f"- ReAct entry point: {manifest.get('entry_point', 'app.Agent (legacy log)')}",
        f"- Workload: {manifest['cases']} fixed cases x {manifest['repeats']} repetitions",
        f"- Plan SHA-256: `{manifest['plan_sha256']}`",
        f"- Source log SHA-256: `{hashlib.sha256(log_bytes).hexdigest()}`",
        "",
        "| Agent | Model | Prompt | Run status | Cases passed | Median turn (ms) | Input tokens | Output tokens |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for (agent, provider, model, compact), summary in summaries.items():
        status = summary.get("measurement_status", "offline" if provider == "mock" else "unverified")
        if summary["total"] != expected_total:
            status = "incomplete"
        latency = summary["median_turn_ms"]
        latency_text = f"{latency:.2f}" if latency is not None else "—"
        prompt = "Shorter" if compact else "Original"
        lines.append(f"| {agent} | {model} | {prompt} | {status} | "
                     f"{summary['passed']}/{summary['total']} | {latency_text} | "
                     f"{summary['prompt_tokens']:,} | {summary['completion_tokens']:,} |")

    lines.extend(["", "## Monthly cost before and after", ""])
    if not providers:
        lines.append("This log contains offline measurements. Monthly live cost is unavailable.")
    else:
        lines.append(f"Workload assumption: {manifest['sessions_per_month']:,} sessions per month.")
        lines.append("")
        for provider, prices in providers.items():
            model = prices["model"]
            pair = [summaries.get(("react", provider, model, compact)) for compact in (False, True)]
            complete = all(
                row is not None
                and row.get("measurement_status") == "live"
                and row.get("execution_errors") == 0
                and row.get("turns_completed") == expected_turns
                and row["total"] == expected_total
                and "monthly_usd" in row
                for row in pair
            )
            if not complete:
                lines.append(f"- {model}: cost unavailable. Both live prompt variants must complete with provider token usage.")
                continue
            original, shorter = pair
            lines.append(f"- {model}: ${original['monthly_usd']:,.4f} original, "
                         f"${shorter['monthly_usd']:,.4f} shorter. "
                         f"Case success: {original['passed']}/{expected_total} original, "
                         f"{shorter['passed']}/{expected_total} shorter.")
    lines.extend(["", "Check individual case outcomes before concluding that the shorter prompt preserves quality.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--output", type=Path, help="New Markdown file; defaults to stdout")
    args = parser.parse_args()
    try:
        report = build_report(args.log.read_bytes())
        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(report)
        else:
            print(report, end="")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
