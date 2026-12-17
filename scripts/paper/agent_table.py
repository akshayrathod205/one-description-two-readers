"""Agent table (paper, Table 7) from the agent runs' summary.json files.

Usage (from the repo root):
    uv run python scripts/paper/agent_table.py \
        --runs results/fp4/agent --out results/fp4/agent.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, default=Path("results/fp4/agent"))
    ap.add_argument("--out", type=Path, default=Path("results/fp4/agent.md"))
    args = ap.parse_args()

    lines = [
        "# Agent (Gemini 3.5 Flash-Lite, BM25 search, at most 3 searches)",
        "",
        (
            "| Index / prompt | Requests | Acc | Gold seen | Acc when seen | Searches | Calls "
            "| Input tok / req | no_suitable_tool |"
        ),
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for run in sorted(args.runs.iterdir()):
        path = run / "summary.json"
        if not path.is_file():
            continue
        s = json.loads(path.read_text())
        pair = run.name.split("__")[2].replace("-", " / ")
        n = s["requests"]
        lines.append(
            f"| {pair} | {n} | {s['accuracy']:.3f} | {s['gold_seen']:.3f} "
            f"| {s['accuracy_when_gold_seen']:.3f} | {s['mean_searches']:.2f} "
            f"| {s['mean_model_calls']:.2f} | {s['input_tokens'] / n:,.0f} "
            f"| {s['outcomes'].get('no_suitable_tool', 0)} |"
        )
    args.out.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
