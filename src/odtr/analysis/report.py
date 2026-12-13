"""Tables, the run registry, and the files `make analyze` writes (S-7; PLAN.md Phases 8-9).
Owner: WS-D.

`make analyze RUNS=<dir> OUT=<dir>` (the `analyze` command) writes, from the logs alone:
- `run_registry.csv` (every run) and `scores.csv` (complete runs only);
- per-run tables (`write_pilot_outputs`): `pilot_scores.csv`, one markdown table per block,
  and the 20-record metric-check sheet a person fills in (written once, never overwritten);
- the study tables for H1-H3 (`write_study_tables`, computed in `tables.py`): a `.csv` and a
  `.md` per table.
The time and cost estimate (`estimate_hours`, `estimate_cost_usd`) takes measured numbers
and the day's prices as arguments.
"""

from __future__ import annotations

import csv
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.analysis.scoring import (
    BLOCKS,
    block_of,
    load_complete_runs,
    load_runs,
    pilot_scores,
    reparse,
    score_run,
)
from odtr.analysis.tables import Study, index_runs, study_tables
from odtr.config import REPO_ROOT, ConfigError, data_path, load_base
from odtr.contracts import (
    RegistryRow,
    ResultRow,
    RunManifest,
    RunRecord,
    write_csv,
)

app = typer.Typer(help="Tables, figures, and the run registry (S-7).", no_args_is_help=True)

# Columns of every pilot table, in order (PLAN.md Phase 9). "accuracy" is Acc_orc in the
# oracle table and Acc_ret elsewhere; "recall_at_10" is empty in the oracle table.
PILOT_COLUMNS = (
    "selector",
    "condition_id",
    "n_records",
    "n_errors",
    "n_parse_failures",
    "accuracy",
    "recall_at_10",
    "mean_prompt_tokens",
    "mean_latency_s",
    "wall_clock_s",
)
# Pilot columns that hold counts, shown as integers ("30", not "30.000").
COUNT_COLUMNS = ("n_records", "n_errors", "n_parse_failures")
ACCURACY_METRICS = ("acc_orc", "acc_ret")

# Number of records a person checks by hand (FP3 item 5: "at least 20").
METRIC_CHECK_SIZE = 20
# The metric-check sheet. The person reads the gold tools and the raw output, fills in
# human_correct and notes, and only then looks at the code's columns after them.
SHEET_COLUMNS = (
    "run_id",
    "condition_id",
    "selector",
    "query_id",
    "gold_ids",
    "gold_names",
    "raw_output",
    "human_correct",
    "notes",
    "parsed_name",
    "parsed_tool_id",
    "parse_failure",
    "correct",
)

# --- Run registry and scores (working) --------------------------------------------------------


def build_registry(runs_dir: Path) -> list[RegistryRow]:
    """One registry row per run directory, whatever its status (TEAM.md §5)."""
    return [
        RegistryRow(
            run_id=m.run_id,
            owner=m.owner,
            condition_id=m.condition_id,
            trial_id=m.trial_id,
            selector=m.selector,
            split=m.config["run"]["split"],
            config_hash=m.config_hash,
            status=m.status,
            n_records=len(records),
        )
        for m, records in load_runs(runs_dir)
    ]


@app.command("analyze")
def analyze(
    runs: Annotated[Path, typer.Option(help="Runs directory.")] = REPO_ROOT / "runs",
    out: Annotated[Path, typer.Option(help="Results directory.")] = REPO_ROOT / "results",
) -> None:
    """Regenerate every table from logs alone: the registry, scores, per-run tables, the
    metric-check sheet (once), and the study tables."""
    seed = load_base()["global_seed"]
    registry = build_registry(runs)
    scores: list[ResultRow] = [
        row for m, records in load_complete_runs(runs) for row in score_run(m, records)
    ]
    write_csv(out / "run_registry.csv", registry, RegistryRow)
    write_csv(out / "scores.csv", scores, ResultRow)
    pilot = write_pilot_outputs(runs, out, seed=seed, tool_names=load_tool_names())
    study = write_study_tables(runs, out, seed=seed)
    complete = sum(r.status == "complete" for r in registry)
    typer.echo(f"registry: {len(registry)} runs ({complete} complete); scores: {len(scores)} rows")
    typer.echo(f"per-run outputs: {', '.join(p.name for p in pilot)}")
    typer.echo(f"study tables: {', '.join(p.stem for p in study if p.suffix == '.csv')}")


# --- Pilot tables -----------------------------------------------------------------------------


def pilot_table(rows: Sequence[ResultRow], block: str) -> list[dict[str, Any]]:
    """Turn the long `pilot` rows (from `scoring.pilot_scores`) of one block into a wide
    table: one dict per (selector, condition_id), with the keys in PILOT_COLUMNS.

    - Keep only rows whose condition is in `block` (`scoring.block_of`).
    - Metric "acc_orc" or "acc_ret" goes in the "accuracy" column.
    - A metric missing for a run (e.g. recall_at_10 on the oracle pool) is None.
    - Sort by selector, then condition_id.
    """
    table: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if row.selector is None or row.condition_id is None:
            continue
        if block_of(row.condition_id) != block:
            continue
        column = "accuracy" if row.metric in ACCURACY_METRICS else row.metric
        if column not in PILOT_COLUMNS:
            continue  # e.g. mean_completion_tokens: in pilot_scores.csv, not in the table
        line = table.setdefault((row.selector, row.condition_id), dict.fromkeys(PILOT_COLUMNS))
        line["selector"], line["condition_id"] = row.selector, row.condition_id
        line[column] = int(row.value) if column in COUNT_COLUMNS else row.value
    return [table[key] for key in sorted(table)]


def markdown_table(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> str:
    """A GitHub-flavoured markdown table, for `docs/pilot.md` and the FP3 report.

    Header "| a | b |", then "|---|---|", then one line per row. Floats are written with 3
    decimals, None as "-", anything else with str(). The text ends with a newline.
    """
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for row in rows:
        lines.append("| " + " | ".join(_cell(row.get(c)) for c in columns) + " |")
    return "\n".join(lines) + "\n"


def _cell(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


# --- Metric check: records a person checks by hand --------------------------------------------


def metric_check_sample(
    runs: Sequence[tuple[RunManifest, list[RunRecord]]], seed: int, n: int = METRIC_CHECK_SIZE
) -> list[RunRecord]:
    """`n` records drawn across all runs with random.Random(seed) (PLAN.md Phase 9).

    Sort all records by (run_id, query_id) before sampling, so the sample does not depend on
    file order; then draw without replacement. Raise ValueError if there are fewer than `n`.
    """
    records = sorted((r for _, run in runs for r in run), key=lambda r: (r.run_id, r.query_id))
    if len(records) < n:
        raise ValueError(f"the metric check needs {n} records; the runs have {len(records)}")
    return random.Random(seed).sample(records, n)


def load_tool_names() -> dict[str, str] | None:
    """tool_id -> name from the description views (S-3) in the data root, so the sheet can show
    the gold tools' names.

    Names are the same in every view (Rule 8), so every view file found is read and merged:
    `d0` covers the whole catalog, and the pilot's generated views (copied in by
    `make pilot-inputs`) cover every tool in the pilot pools. Only the two name columns are
    read, so this stays fast on the full catalog.

    Return None when `ODTR_DATA_ROOT` is not set or holds no views: the names only help the
    person filling in the sheet, and `analyze` must still run on logs alone.
    """
    import pyarrow.parquet as pq

    try:
        views_dir = data_path("views")
    except ConfigError:  # ODTR_DATA_ROOT is not set
        return None
    names: dict[str, str] = {}
    for path in sorted(views_dir.glob("*.parquet")):
        table = pq.read_table(path, columns=["tool_id", "name"])
        names.update(zip(table["tool_id"].to_pylist(), table["name"].to_pylist(), strict=True))
    return names or None


def write_metric_check_sheet(
    path: Path, records: Sequence[RunRecord], tool_names: dict[str, str] | None = None
) -> int:
    """Write the sampled records as a CSV sheet that a person fills in. Return the row count.

    Filled in by the code (columns in SHEET_COLUMNS order): run_id, condition_id, selector,
    query_id, gold_ids, gold_names (from `tool_names`, the `d0` view's tool_id -> name, if
    given), raw_output (empty when the call raised), parsed_name, parsed_tool_id,
    parse_failure, and correct ("True" or "False").
    Left empty for the person: human_correct ("yes" or "no", judged from raw_output alone:
    did the model name a gold tool?) and notes.

    Raise FileExistsError if the file exists: it may already hold a person's answers.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    names = tool_names or {}
    # Mode "x" refuses to open an existing file, so a filled-in sheet is never overwritten.
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        for r in records:
            writer.writerow(
                {
                    "run_id": r.run_id,
                    "condition_id": r.condition_id,
                    "selector": r.selector,
                    "query_id": r.query_id,
                    "gold_ids": "; ".join(r.gold_ids),
                    "gold_names": "; ".join(names[g] for g in r.gold_ids if g in names),
                    "raw_output": r.raw_output,  # None (call raised) is written as ""
                    "human_correct": "",
                    "notes": "",
                    "parsed_name": r.parsed_name,
                    "parsed_tool_id": r.parsed_tool_id,
                    "parse_failure": r.parse_failure,
                    "correct": r.correct,
                }
            )
    return len(records)


def metric_check_agreement(path: Path) -> tuple[int, int]:
    """Read a filled-in sheet and return (agreements, rows checked).

    A row agrees when human_correct is "yes" and correct is "True", or human_correct is "no"
    and correct is "False". Rows with an empty human_correct are not counted. Report
    agreement as agreements / rows checked, and list the disagreeing rows in `docs/pilot.md`.

    Case is ignored, because a spreadsheet may save "True" as "TRUE". Any answer other than
    yes or no raises ValueError.
    """
    # utf-8-sig also reads a sheet saved by a spreadsheet that adds a byte-order mark.
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    agreements = checked = 0
    for row in rows:
        answer = row["human_correct"].strip().lower()
        if not answer:
            continue  # not checked yet
        if answer not in ("yes", "no"):
            raise ValueError(f"human_correct must be yes or no, not {row['human_correct']!r}")
        checked += 1
        code_says_correct = row["correct"].strip().lower() == "true"
        agreements += (answer == "yes") == code_says_correct
    return agreements, checked


# --- FP4 estimate -----------------------------------------------------------------------------


def estimate_hours(n_calls: int, seconds_per_call: float) -> float:
    """Wall-clock hours for `n_calls` selector calls:

        hours = n_calls * seconds_per_call / 3600

    `seconds_per_call` is the pilot's wall-clock time per call (`wall_clock_s / n_records`
    in the pilot table), measured at the concurrency the full runs will use. Do not use mean
    `latency_s` instead: the runner times each call while others are in flight, so on a
    backend that queues requests the latency includes waiting time.
    """
    return n_calls * seconds_per_call / 3600


def estimate_cost_usd(
    n_calls: int,
    mean_prompt_tokens: float,
    mean_completion_tokens: float,
    usd_per_million_input: float,
    usd_per_million_output: float,
) -> float:
    """API cost of `n_calls` calls at the pilot's mean token counts:

        cost = n_calls * (mean_prompt_tokens * usd_per_million_input
                          + mean_completion_tokens * usd_per_million_output) / 1_000_000

    Prices are arguments, never constants in code (Rule 9): take them from the provider's
    price page on the day, and cite the page and date in the report.
    """
    input_usd = mean_prompt_tokens * usd_per_million_input / 1_000_000
    output_usd = mean_completion_tokens * usd_per_million_output / 1_000_000
    return n_calls * (input_usd + output_usd)


# --- Everything the pilot needs, in one call --------------------------------------------------


def write_pilot_outputs(
    runs_dir: Path, out_dir: Path, seed: int, tool_names: dict[str, str] | None = None
) -> list[Path]:
    """What `make analyze RUNS=results/pilot/runs OUT=results/pilot` adds for FP3:

    - `pilot_scores.csv`: `scoring.pilot_scores` for every complete run (S-7 columns);
    - `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`: `pilot_table` for each
      block, as `markdown_table` text to paste into `docs/pilot.md`;
    - `metric_check.csv`: the sheet from `metric_check_sample`, with gold names from
      `tool_names` if given. Written only if it does not exist yet (it may hold a person's
      answers) and the runs have at least METRIC_CHECK_SIZE records.

    Read only complete runs (`load_complete_runs`). Return the paths written.
    """
    runs = load_complete_runs(runs_dir)
    rows = [row for manifest, records in runs for row in pilot_scores(manifest, records)]
    out_dir = Path(out_dir)

    scores_path = out_dir / "pilot_scores.csv"
    write_csv(scores_path, rows, ResultRow)  # also creates out_dir
    paths = [scores_path]
    for block in BLOCKS:
        table_path = out_dir / f"pilot_{block}.md"
        text = markdown_table(pilot_table(rows, block), PILOT_COLUMNS)
        table_path.write_text(text, encoding="utf-8", newline="\n")
        paths.append(table_path)

    sheet = out_dir / "metric_check.csv"
    n_records = sum(len(records) for _, records in runs)
    if not sheet.exists() and n_records >= METRIC_CHECK_SIZE:
        write_metric_check_sheet(sheet, metric_check_sample(runs, seed), tool_names)
        paths.append(sheet)
    return paths


# --- Study tables (FP4) ----------------------------------------------------------------------


# Study tables whose values are counts, shown as whole numbers.
COUNT_TABLES = ("fixed_broken",)


def study_table_markdown(rows: Sequence[ResultRow]) -> str:
    """One study table as markdown: a line per (selector, condition_id), a column per metric
    (in first-seen order).

    A paired cell reads "value [ci_low, ci_high] p=p_value"; counts are whole numbers. The n
    column holds the line's n, or "-" when its metrics have different n, which each cell then
    states as "(n=...)".
    """
    metrics = list(dict.fromkeys(r.metric for r in rows))
    lines: dict[tuple[str, str], list[ResultRow]] = {}
    for r in rows:
        lines.setdefault((r.selector or "", r.condition_id or ""), []).append(r)
    body = []
    for (selector, condition_id), line_rows in sorted(lines.items()):
        ns = {r.n for r in line_rows}
        shared_n = ns.pop() if len(ns) == 1 else None
        cells = {r.metric: _result_cell(r, show_n=shared_n is None) for r in line_rows}
        body.append(
            {"selector": selector or None, "condition_id": condition_id or None, "n": shared_n}
            | cells
        )
    return markdown_table(body, ["selector", "condition_id", "n", *metrics])


def _result_cell(row: ResultRow, show_n: bool) -> str:
    text = str(int(row.value)) if row.table in COUNT_TABLES else f"{row.value:.3f}"
    if row.ci_low is not None and row.ci_high is not None:
        text += f" [{row.ci_low:.3f}, {row.ci_high:.3f}]"
    if row.p_value is not None:
        text += f" p={row.p_value:.3g}"
    if show_n:
        text += f" (n={row.n})"
    return text


def write_study_tables(runs_dir: Path, out_dir: Path, seed: int) -> list[Path]:
    """The FP4 study tables (`tables.study_tables`, from complete runs only), each written as
    `<table>.csv` (S-7 columns) and `<table>.md`. A table with no rows is still written, with
    its header only. Return the paths written."""
    out_dir = Path(out_dir)
    paths = []
    for name, rows in study_tables(load_complete_runs(runs_dir), seed).items():
        csv_path, md_path = out_dir / f"{name}.csv", out_dir / f"{name}.md"
        write_csv(csv_path, rows, ResultRow)  # also creates out_dir
        md_path.write_text(study_table_markdown(rows), encoding="utf-8", newline="\n")
        paths += [csv_path, md_path]
    return paths


# --- E-D1: the statistics dry run --------------------------------------------------------------

# Test queries per open selector (PLAN.md §2): the size E-D1 asks about.
ED1_TARGET_N = 600


def write_ed1(
    runs_dir: Path,
    out_dir: Path,
    seed: int,
    n_target: int = ED1_TARGET_N,
    tool_names: dict[str, str] | None = None,
) -> list[Path]:
    """E-D1 (`workstreams/WS-D_analysis_split.md`): from paired real dev runs, how small a
    difference in Acc_orc can the test split detect?

    Writes `ed1.csv` (S-7 columns, table "ed1") and `ed1.md` with, for each oracle view
    against d0 and each selector: the observed difference on the dev queries (with its CI and
    McNemar p), the share of queries that flip, and the smallest difference detectable with
    80% power at `n_target` queries (exact, and the normal approximation). Return the paths.

    With `tool_names` (tool_id -> name), every record is first re-scored with the current
    parser (`scoring.reparse`), for runs logged before a parser fix. Raise ValueError if a
    candidate has no name. `ed1.md` starts with a line saying which was done.
    """
    runs = load_complete_runs(runs_dir)
    if tool_names is not None:
        missing = {t for _, recs in runs for r in recs for t in r.candidates} - tool_names.keys()
        if missing:
            raise ValueError(
                f"{len(missing)} candidate tools have no name; the dev pools need the full "
                "catalog's names (the d0 view in $ODTR_DATA_ROOT/views)"
            )
        runs = [(m, reparse(recs, tool_names)) for m, recs in runs]
    study = Study(index_runs(runs), seed)
    rows = [r for r in study.view_effects() if r.metric == "delta_acc_orc"]
    rows += study.sensitivity(n_target)
    rows = [r.model_copy(update={"table": "ed1"}) for r in rows]
    out_dir = Path(out_dir)
    csv_path, md_path = out_dir / "ed1.csv", out_dir / "ed1.md"
    write_csv(csv_path, rows, ResultRow)
    note = (
        "Outcomes re-parsed with the current parser (DEC-9)."
        if tool_names is not None
        else "Outcomes as logged (not re-parsed)."
    )
    md_path.write_text(f"{note}\n\n{study_table_markdown(rows)}", encoding="utf-8", newline="\n")
    return [csv_path, md_path]


@app.command("ed1")
def ed1_cmd(
    runs: Annotated[Path, typer.Option(help="Paired dev runs (oracle d0 and other views).")],
    out: Annotated[Path, typer.Option(help="Output directory.")],
    n: Annotated[int, typer.Option(min=1, help="Queries to detect a difference on.")] = (
        ED1_TARGET_N
    ),
    reparse_outputs: Annotated[
        bool,
        typer.Option(
            "--reparse/--as-logged",
            help="Re-score with the current parser (needs tool names in $ODTR_DATA_ROOT/views).",
        ),
    ] = True,
) -> None:
    """E-D1: the smallest detectable difference in Acc_orc at n queries, from dev runs.

    By default the outputs are re-parsed with the current parser, since WS-C's E-C1 r1 runs
    predate the DEC-9 return-type fix."""
    names = None
    if reparse_outputs:
        names = load_tool_names()
        if names is None:
            raise typer.BadParameter(
                "re-parsing needs tool names: set ODTR_DATA_ROOT to a data root whose views/ "
                "holds the d0 view, or pass --as-logged"
            )
    paths = write_ed1(runs, out, seed=load_base()["global_seed"], n_target=n, tool_names=names)
    typer.echo(f"E-D1 written: {', '.join(p.name for p in paths)}")
