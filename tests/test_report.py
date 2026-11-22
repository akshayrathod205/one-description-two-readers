"""Tests for the FP3 pilot outputs in odtr.analysis.report.

The working parts (`build_registry`, the `analyze` command) are covered end to end by
tests/test_pipeline.py.

Tests marked `todo` cover skeleton functions: they are expected to fail with
NotImplementedError. When you implement a function, delete `@todo` from its tests.
"""

from __future__ import annotations

import csv

import pytest

from odtr.analysis.report import (
    PILOT_COLUMNS,
    estimate_cost_usd,
    estimate_hours,
    markdown_table,
    metric_check_agreement,
    metric_check_sample,
    pilot_table,
    write_metric_check_sheet,
    write_pilot_outputs,
)
from odtr.analysis.scoring import load_complete_runs, pilot_scores
from odtr.contracts import ResultRow

todo = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="skeleton")


def row(selector: str, condition_id: str, metric: str, value: float) -> ResultRow:
    return ResultRow(
        table="pilot", selector=selector, condition_id=condition_id, metric=metric,
        value=value, n=30,
    )  # fmt: skip


# --- Pilot tables ----------------------------------------------------------------------------


@todo
def test_pilot_table_pivots_one_block():
    rows = [
        row("qwen3-8b", "unified/d0/bm25", "acc_ret", 0.4),
        row("qwen3-8b", "unified/d0/bm25", "recall_at_10", 0.6),
        row("qwen3-1.7b", "unified/d0/bm25", "acc_ret", 0.3),
        row("qwen3-8b", "oracle/d0", "acc_orc", 0.7),  # other block: left out
    ]
    table = pilot_table(rows, "unified")
    assert [(t["selector"], t["condition_id"]) for t in table] == [
        ("qwen3-1.7b", "unified/d0/bm25"),
        ("qwen3-8b", "unified/d0/bm25"),
    ]
    assert tuple(table[1]) == PILOT_COLUMNS
    assert table[1]["accuracy"] == 0.4 and table[1]["recall_at_10"] == 0.6
    assert table[0]["recall_at_10"] is None  # missing metric


@todo
def test_markdown_table():
    text = markdown_table([{"view": "d0", "acc": 0.5, "recall": None}], ["view", "acc", "recall"])
    assert text == "| view | acc | recall |\n|---|---|---|\n| d0 | 0.500 | - |\n"


# --- Metric check ----------------------------------------------------------------------------


@todo
def test_metric_check_sample_is_seeded(fixture_runs_dir):
    runs = load_complete_runs(fixture_runs_dir)  # 5 runs x 6 records = 30
    first = metric_check_sample(runs, seed=1)
    assert len(first) == 20
    assert first == metric_check_sample(runs, seed=1)
    assert first != metric_check_sample(runs, seed=2)


@todo
def test_metric_check_sample_needs_enough_records(fixture_runs_dir):
    runs = load_complete_runs(fixture_runs_dir)
    with pytest.raises(ValueError):
        metric_check_sample(runs, seed=1, n=31)


@todo
def test_metric_check_sheet_round_trip(fixture_runs_dir, tmp_path):
    records = metric_check_sample(load_complete_runs(fixture_runs_dir), seed=1, n=4)
    sheet = tmp_path / "metric_check.csv"
    assert write_metric_check_sheet(sheet, records) == 4

    # A person fills in the sheet: agrees with the code on every row but the last.
    with sheet.open(newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["human_correct"] = "yes" if r["correct"] == "True" else "no"
    rows[-1]["human_correct"] = "no" if rows[-1]["correct"] == "True" else "yes"
    with sheet.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    assert metric_check_agreement(sheet) == (3, 4)


@todo
def test_metric_check_sheet_is_never_overwritten(fixture_runs_dir, tmp_path):
    records = metric_check_sample(load_complete_runs(fixture_runs_dir), seed=1, n=4)
    sheet = tmp_path / "metric_check.csv"
    write_metric_check_sheet(sheet, records)
    with pytest.raises(FileExistsError):
        write_metric_check_sheet(sheet, records)


# --- FP4 estimate ----------------------------------------------------------------------------


@todo
def test_estimate_hours():
    assert estimate_hours(3_600, mean_latency_s=1.0) == pytest.approx(1.0)
    assert estimate_hours(3_600, mean_latency_s=1.0, concurrency=4) == pytest.approx(0.25)


@todo
def test_estimate_cost_usd():
    # Made-up prices, for the arithmetic only: 1,000 calls x (1,000 x 0.30 + 10 x 2.50) / 1e6
    cost = estimate_cost_usd(1_000, 1_000, 10, usd_per_million_input=0.30,
                             usd_per_million_output=2.50)  # fmt: skip
    assert cost == pytest.approx(0.325)


# --- Everything together ---------------------------------------------------------------------


@todo
def test_write_pilot_outputs(fixture_runs_dir, tmp_path):
    paths = write_pilot_outputs(fixture_runs_dir, tmp_path, seed=1)
    names = {p.name for p in paths}
    assert {"pilot_scores.csv", "pilot_unified.md", "pilot_oracle.md", "pilot_split.md"} <= names
    assert "metric_check.csv" in names


@todo
def test_pilot_scores_feed_the_tables(fixture_runs_dir):
    rows = [r for m, recs in load_complete_runs(fixture_runs_dir) for r in pilot_scores(m, recs)]
    oracle = pilot_table(rows, "oracle")
    assert [t["condition_id"] for t in oracle] == ["oracle/d0", "oracle/dfull"]
    assert oracle[0]["accuracy"] == pytest.approx(2 / 6)
