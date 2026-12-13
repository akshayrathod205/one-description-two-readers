"""Tests for odtr.analysis.report: the pilot outputs, the study-table files, and `analyze`.

The registry and the `analyze` command are also covered end to end by tests/test_pipeline.py.
"""

from __future__ import annotations

import csv

import pytest

from odtr.analysis.report import (
    PILOT_COLUMNS,
    analyze,
    estimate_cost_usd,
    estimate_hours,
    load_tool_names,
    markdown_table,
    metric_check_agreement,
    metric_check_sample,
    pilot_table,
    study_table_markdown,
    write_ed1,
    write_metric_check_sheet,
    write_pilot_outputs,
    write_study_tables,
)
from odtr.analysis.scoring import load_complete_runs, pilot_scores
from odtr.analysis.synthetic import DEFAULT_CONDITIONS, write_synthetic_runs
from odtr.analysis.tables import TABLES
from odtr.contracts import ResultRow, read_csv

PILOT_FILES = {"pilot_scores.csv", "pilot_unified.md", "pilot_oracle.md", "pilot_split.md"}


def row(selector: str, condition_id: str, metric: str, value: float) -> ResultRow:
    return ResultRow(
        table="pilot", selector=selector, condition_id=condition_id, metric=metric,
        value=value, n=30,
    )  # fmt: skip


# --- Pilot tables ----------------------------------------------------------------------------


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


def test_pilot_table_writes_counts_as_integers():
    rows = [
        row("qwen3-8b", "oracle/d0", "n_records", 30.0),
        row("qwen3-8b", "oracle/d0", "n_errors", 2.0),
    ]
    [line] = pilot_table(rows, "oracle")
    assert line["n_records"] == 30 and isinstance(line["n_records"], int)
    assert markdown_table([line], ["n_records", "n_errors"]).endswith("| 30 | 2 |\n")


def test_markdown_table():
    text = markdown_table([{"view": "d0", "acc": 0.5, "recall": None}], ["view", "acc", "recall"])
    assert text == "| view | acc | recall |\n|---|---|---|\n| d0 | 0.500 | - |\n"


# --- Metric check ----------------------------------------------------------------------------


def test_metric_check_sample_is_seeded(fixture_runs_dir):
    runs = load_complete_runs(fixture_runs_dir)  # 5 runs x 6 records = 30
    first = metric_check_sample(runs, seed=1)
    assert len(first) == 20
    assert first == metric_check_sample(runs, seed=1)
    assert first != metric_check_sample(runs, seed=2)


def test_metric_check_sample_needs_enough_records(fixture_runs_dir):
    runs = load_complete_runs(fixture_runs_dir)
    with pytest.raises(ValueError):
        metric_check_sample(runs, seed=1, n=31)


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


def test_metric_check_sheet_is_never_overwritten(fixture_runs_dir, tmp_path):
    records = metric_check_sample(load_complete_runs(fixture_runs_dir), seed=1, n=4)
    sheet = tmp_path / "metric_check.csv"
    write_metric_check_sheet(sheet, records)
    with pytest.raises(FileExistsError):
        write_metric_check_sheet(sheet, records)


def test_metric_check_sheet_names_the_gold_tools(fixture_runs_dir, tmp_path):
    records = metric_check_sample(load_complete_runs(fixture_runs_dir), seed=1, n=4)
    names = {r.gold_ids[0]: f"tool_{r.gold_ids[0]}" for r in records}
    sheet = tmp_path / "metric_check.csv"
    write_metric_check_sheet(sheet, records, tool_names=names)
    with sheet.open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["gold_names"] for r in rows] == [f"tool_{r.gold_ids[0]}" for r in records]
    assert all(r["human_correct"] == "" and r["notes"] == "" for r in rows)


def test_load_tool_names(fixture_data_root):
    names = load_tool_names()
    assert names is not None and names["t08"] == "run_python"


def test_load_tool_names_from_a_view_other_than_d0(fixture_data_root):
    # The pilot's data root may hold only the generated views (`make pilot-inputs`), not d0.
    # Names are the same in every view (Rule 8), so any view gives them.
    views = fixture_data_root / "views"
    for path in views.glob("*.parquet"):
        if path.name != "dcon.parquet":
            path.unlink()
    names = load_tool_names()
    assert names is not None and names["t08"] == "run_python"


def test_load_tool_names_without_a_data_root(monkeypatch):
    monkeypatch.delenv("ODTR_DATA_ROOT", raising=False)
    assert load_tool_names() is None  # `analyze` still runs on logs alone


# --- FP4 estimate ----------------------------------------------------------------------------


def test_estimate_hours():
    # 3,600 calls at the pilot's 1 s of wall-clock time per call take 1 hour.
    assert estimate_hours(3_600, seconds_per_call=1.0) == pytest.approx(1.0)


def test_estimate_cost_usd():
    # Made-up prices, for the arithmetic only: 1,000 calls x (1,000 x 0.30 + 10 x 2.50) / 1e6
    cost = estimate_cost_usd(1_000, 1_000, 10, usd_per_million_input=0.30,
                             usd_per_million_output=2.50)  # fmt: skip
    assert cost == pytest.approx(0.325)


# --- Everything together ---------------------------------------------------------------------


def test_write_pilot_outputs(fixture_runs_dir, tmp_path):
    paths = write_pilot_outputs(fixture_runs_dir, tmp_path, seed=1)
    assert {p.name for p in paths} == PILOT_FILES | {"metric_check.csv"}
    assert all(p.is_file() for p in paths)


def test_write_pilot_outputs_keeps_a_filled_in_sheet(fixture_runs_dir, tmp_path):
    write_pilot_outputs(fixture_runs_dir, tmp_path, seed=1)
    sheet = tmp_path / "metric_check.csv"
    sheet.write_text("a person's answers\n")
    paths = write_pilot_outputs(fixture_runs_dir, tmp_path, seed=1)
    assert {p.name for p in paths} == PILOT_FILES
    assert sheet.read_text() == "a person's answers\n"


def test_write_pilot_outputs_skips_the_sheet_with_too_few_records(tmp_path):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()  # no runs yet
    paths = write_pilot_outputs(runs_dir, tmp_path / "results", seed=1)
    assert {p.name for p in paths} == PILOT_FILES


def test_pilot_scores_feed_the_tables(fixture_runs_dir):
    rows = [r for m, recs in load_complete_runs(fixture_runs_dir) for r in pilot_scores(m, recs)]
    oracle = pilot_table(rows, "oracle")
    assert [t["condition_id"] for t in oracle] == ["oracle/d0", "oracle/dfull"]
    assert oracle[0]["accuracy"] == pytest.approx(2 / 6)


# --- Study tables (FP4) ----------------------------------------------------------------------


def paired(condition_id: str, value: float, low: float, high: float, p: float) -> ResultRow:
    return ResultRow(
        table="view_effects", selector="s", condition_id=condition_id, metric="delta_acc_orc",
        value=value, ci_low=low, ci_high=high, p_value=p, n=30,
    )  # fmt: skip


def test_study_table_markdown():
    rows = [
        paired("oracle/dfull", -0.1, -0.2, 0.0, 0.375),
        paired("oracle/d0_pad", -1 / 30, -0.1, 0.0333, 1.0),
    ]
    assert study_table_markdown(rows) == (
        "| selector | condition_id | n | delta_acc_orc |\n"
        "|---|---|---|---|\n"
        "| s | oracle/d0_pad | 30 | -0.033 [-0.100, 0.033] p=1 |\n"
        "| s | oracle/dfull | 30 | -0.100 [-0.200, 0.000] p=0.375 |\n"
    )


def test_study_table_markdown_counts_and_mixed_n():
    counts = ResultRow(table="fixed_broken", selector="s", condition_id="oracle/dfull",
                       metric="oracle_fixed", value=4.0, n=30)  # fmt: skip
    assert "| 4 |" in study_table_markdown([counts])
    groups = [
        ResultRow(table="injected", selector="s", condition_id="oracle/d0",
                  metric="acc_orc_injected", value=0.0, n=8),
        ResultRow(table="injected", selector="s", condition_id="oracle/d0",
                  metric="acc_orc_retrieved", value=20 / 22, n=22),
    ]  # fmt: skip
    # The two cells have different n, so each states its own and the n column is "-".
    assert study_table_markdown(groups).endswith(
        "| s | oracle/d0 | - | 0.000 (n=8) | 0.909 (n=22) |\n"
    )


def test_write_study_tables(tmp_path):
    write_synthetic_runs(tmp_path / "runs", DEFAULT_CONDITIONS, seed=1)
    paths = write_study_tables(tmp_path / "runs", tmp_path / "results", seed=1)
    assert {p.name for p in paths} == {f"{t}.{ext}" for t in TABLES for ext in ("csv", "md")}
    rows = read_csv(tmp_path / "results" / "view_effects.csv", ResultRow)
    assert rows and all(r.table == "view_effects" for r in rows)


def test_analyze_writes_every_output(tmp_path, monkeypatch):
    monkeypatch.delenv("ODTR_DATA_ROOT", raising=False)
    write_synthetic_runs(tmp_path / "runs", DEFAULT_CONDITIONS, seed=1)
    analyze(runs=tmp_path / "runs", out=tmp_path / "results")
    written = {p.name for p in (tmp_path / "results").iterdir()}
    assert {"run_registry.csv", "scores.csv", "metric_check.csv"} | PILOT_FILES <= written
    assert {f"{t}.csv" for t in TABLES} <= written


def test_write_ed1(tmp_path):
    write_synthetic_runs(tmp_path / "runs", DEFAULT_CONDITIONS, seed=1)
    paths = write_ed1(tmp_path / "runs", tmp_path / "ed1", seed=1, n_target=600)
    assert {p.name for p in paths} == {"ed1.csv", "ed1.md"}
    rows = read_csv(tmp_path / "ed1" / "ed1.csv", ResultRow)
    assert {r.table for r in rows} == {"ed1"}
    metrics = {r.metric for r in rows if r.condition_id == "oracle/dfull"}
    assert {"delta_acc_orc", "discordant_rate", "mde_n600", "mde_n600_approx"} <= metrics


def test_write_ed1_can_reparse_with_tool_names(tmp_path):
    write_synthetic_runs(tmp_path / "runs", DEFAULT_CONDITIONS, seed=1)
    runs = load_complete_runs(tmp_path / "runs")
    names = {t: t for _, recs in runs for r in recs for t in r.candidates}  # synthetic: name = ID
    write_ed1(tmp_path / "runs", tmp_path / "logged", seed=1, n_target=600)
    write_ed1(tmp_path / "runs", tmp_path / "reparsed", seed=1, n_target=600, tool_names=names)
    logged = read_csv(tmp_path / "logged" / "ed1.csv", ResultRow)
    assert logged == read_csv(tmp_path / "reparsed" / "ed1.csv", ResultRow)  # parser agrees
    assert "as logged" in (tmp_path / "logged" / "ed1.md").read_text()
    assert "re-parsed" in (tmp_path / "reparsed" / "ed1.md").read_text()


def test_write_ed1_refuses_candidates_without_names(tmp_path):
    write_synthetic_runs(tmp_path / "runs", DEFAULT_CONDITIONS, seed=1)
    with pytest.raises(ValueError, match="no name"):
        write_ed1(tmp_path / "runs", tmp_path / "ed1", seed=1, tool_names={"x": "x"})
