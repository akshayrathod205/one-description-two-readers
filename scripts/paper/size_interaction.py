"""Size interaction for RQ2 (paper, Table 3 "Size gap" and the Holm correction).

For each prompt view, the per-query change from d0 in oracle accuracy for
Qwen3-1.7B minus the same change for Qwen3-8B, with a paired bootstrap over the
600 test queries (10,000 resamples, seed 6983, as in odtr.analysis.stats). Also
the Holm-corrected p-values of Qwen3-1.7B's view effects (read from
view_effects.csv) and the mean interaction over the six non-control views.

Usage (from the repo root):
    uv run python scripts/paper/size_interaction.py \
        --runs results/fp4/runs --out results/fp4/size_interaction.md
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from odtr.analysis.stats import percentile

VIEWS = ["d0_func", "d0_tags", "d0_whenlim", "dfull", "d0_queries", "dcon", "d0_pad"]
NON_CONTROL = VIEWS[:6]
MODELS = {"1.7B": "qwen3-1.7b-vllm", "8B": "qwen3-8b-vllm"}
SEED = 6983
RESAMPLES = 10_000


def correct(runs: Path, view: str, selector: str) -> dict[str, int]:
    path = runs / f"test__oracle__{view}__{selector}__t0" / "records.jsonl"
    with path.open() as f:
        return {r["query_id"]: int(bool(r["correct"])) for r in map(json.loads, f)}


def bootstrap(d: list[float]) -> tuple[float, float, float, float]:
    n = len(d)
    rng = random.Random(SEED)
    bs = [sum(rng.choices(d, k=n)) / n for _ in range(RESAMPLES)]
    p = 2 * min(sum(x <= 0 for x in bs), sum(x >= 0 for x in bs)) / RESAMPLES
    return sum(d) / n, percentile(bs, 2.5), percentile(bs, 97.5), min(p, 1.0)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvals.items(), key=lambda kv: kv[1])
    m, running, out = len(ordered), 0.0, {}
    for i, (k, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=Path, default=Path("results/fp4/runs"))
    ap.add_argument("--view-effects", type=Path, default=Path("results/fp4/view_effects.csv"))
    ap.add_argument("--out", type=Path, default=Path("results/fp4/size_interaction.md"))
    args = ap.parse_args()

    base = {m: correct(args.runs, "d0", s) for m, s in MODELS.items()}
    qs = sorted(base["8B"])
    delta = {
        (m, v): {q: correct(args.runs, v, s)[q] - base[m][q] for q in qs}
        for m, s in MODELS.items()
        for v in VIEWS
    }

    lines = [
        "# Size interaction (Qwen3-1.7B change minus Qwen3-8B change, oracle pool)",
        "",
        f"Paired bootstrap over {len(qs)} test queries, {RESAMPLES:,} resamples, seed {SEED}.",
        "",
        "| View | 1.7B Δ − 8B Δ | 95% CI | bootstrap p |",
        "|---|---|---|---|",
    ]
    for v in VIEWS:
        d = [delta["1.7B", v][q] - delta["8B", v][q] for q in qs]
        est, lo, hi, p = bootstrap(d)
        lines.append(f"| {v} | {est:+.3f} | [{lo:+.3f}, {hi:+.3f}] | {p:.4f} |")

    pooled = [
        sum(delta["1.7B", v][q] - delta["8B", v][q] for v in NON_CONTROL) / len(NON_CONTROL)
        for q in qs
    ]
    est, lo, hi, _ = bootstrap(pooled)
    lines += ["", f"Mean over the six non-control views: {est:+.3f} [{lo:+.3f}, {hi:+.3f}]", ""]

    with args.view_effects.open() as f:
        raw = {
            r["condition_id"].split("/", 1)[1]: float(r["p_value"])
            for r in csv.DictReader(f)
            if r["selector"] == MODELS["1.7B"]
            and r["metric"] == "delta_acc_orc"
            and r["condition_id"].startswith("oracle/")
        }
    adj = holm({v: raw[v] for v in VIEWS})
    lines += [
        "# Holm correction, Qwen3-1.7B view effects (7 views)",
        "",
        "| View | raw p | Holm-adjusted p |",
        "|---|---|---|",
    ]
    lines += [f"| {v} | {raw[v]:.4f} | {adj[v]:.3f} |" for v in sorted(VIEWS, key=raw.get)]

    args.out.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
