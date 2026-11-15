"""STUB (WS-0 bootstrap). Owner: WS-D. Extend to the full scoring in PLAN.md Phase 7.

Scores come from records on disk only (Rule 7). Failure records (`error` set) and parse
failures stay in the denominator and count as incorrect.
"""

from __future__ import annotations

from pathlib import Path

from odtr.contracts import ResultRow, RunManifest, RunRecord, read_json, read_jsonl


def load_runs(runs_dir: Path) -> list[tuple[RunManifest, list[RunRecord]]]:
    """Every run directory with a manifest, in sorted order, with its records."""
    runs = []
    for manifest_path in sorted(Path(runs_dir).glob("*/manifest.json")):
        manifest = read_json(manifest_path, RunManifest)
        records_path = manifest_path.parent / "records.jsonl"
        records = read_jsonl(records_path, RunRecord) if records_path.exists() else []
        runs.append((manifest, records))
    return runs


def load_complete_runs(runs_dir: Path) -> list[tuple[RunManifest, list[RunRecord]]]:
    """Only runs whose manifest says complete; analysis never reads partial runs."""
    return [(m, r) for m, r in load_runs(runs_dir) if m.status == "complete"]


def score_run(manifest: RunManifest, records: list[RunRecord]) -> list[ResultRow]:
    n = len(records)
    if n == 0:
        return []
    acc_metric = "acc_orc" if records[0].pool_type == "oracle" else "acc_ret"
    with_tokens = [r.prompt_tokens for r in records if r.prompt_tokens is not None]
    values = {
        acc_metric: sum(r.correct for r in records) / n,
        "parse_failure_rate": sum(r.parse_failure for r in records) / n,
        "failure_rate": sum(r.error is not None for r in records) / n,
        "mean_prompt_tokens": sum(with_tokens) / len(with_tokens) if with_tokens else 0.0,
    }
    return [
        ResultRow(
            table="scores",
            selector=manifest.selector,
            condition_id=manifest.condition_id,
            metric=metric,
            value=value,
            n=n,
        )
        for metric, value in values.items()
    ]
