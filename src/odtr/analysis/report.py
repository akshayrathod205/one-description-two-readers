"""Tables, the run registry, and the FP3 pilot outputs (S-7; PLAN.md Phases 8 and 9).
Owner: WS-D.

Status:
- Working (used by `make analyze` and the fixture pipeline): `build_registry` and the
  `analyze` command, which write `run_registry.csv` (all runs) and `scores.csv` (complete
  runs only).
- Skeleton (raise NotImplementedError), for the FP3 pilot (PLAN.md Phase 9): the per-block
  pilot tables, the 20-record metric-check sheet, and the FP4 time and cost estimate.
  `tests/test_report.py` pins down their behaviour. Once they work, `analyze` calls
  `write_pilot_outputs` (see the TODO there), so that
  `make analyze RUNS=results/pilot/runs OUT=results/pilot` writes everything.
- Later (after FP3): the H1-H3 tables, fixed/broken, decomposition, and trend tables, built
  on `odtr.analysis.stats`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.analysis.scoring import load_complete_runs, load_runs, score_run
from odtr.config import REPO_ROOT
from odtr.contracts import RegistryRow, ResultRow, RunManifest, RunRecord, write_csv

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
# Number of records a person checks by hand (FP3 item 5: "at least 20").
METRIC_CHECK_SIZE = 20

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
    """Regenerate the registry and the scores table from logs alone."""
    registry = build_registry(runs)
    scores: list[ResultRow] = [
        row for m, records in load_complete_runs(runs) for row in score_run(m, records)
    ]
    write_csv(out / "run_registry.csv", registry, RegistryRow)
    write_csv(out / "scores.csv", scores, ResultRow)
    # TODO (FP3): once the skeleton below is implemented, also call
    #   write_pilot_outputs(runs, out, seed=load_base()["global_seed"])
    # It is not called yet, so the fixture pipeline keeps passing.
    complete = sum(r.status == "complete" for r in registry)
    typer.echo(f"registry: {len(registry)} runs ({complete} complete); scores: {len(scores)} rows")


# --- Pilot tables (skeleton) ------------------------------------------------------------------


def pilot_table(rows: Sequence[ResultRow], block: str) -> list[dict[str, Any]]:
    """Turn the long `pilot` rows (from `scoring.pilot_scores`) of one block into a wide
    table: one dict per (selector, condition_id), with the keys in PILOT_COLUMNS.

    - Keep only rows whose condition is in `block` (`scoring.block_of`).
    - Metric "acc_orc" or "acc_ret" goes in the "accuracy" column.
    - A metric missing for a run (e.g. recall_at_10 on the oracle pool) is None.
    - Sort by selector, then condition_id.
    """
    raise NotImplementedError("TODO: group rows by (selector, condition_id), pivot metrics")


def markdown_table(rows: Sequence[dict[str, Any]], columns: Sequence[str]) -> str:
    """A GitHub-flavoured markdown table, for `docs/pilot.md` and the FP3 report.

    Header "| a | b |", then "|---|---|", then one line per row. Floats are written with 3
    decimals, None as "-", anything else with str(). The text ends with a newline.
    """
    raise NotImplementedError("TODO: join header, separator, and formatted rows")


# --- Metric check: records a person checks by hand (skeleton) ---------------------------------


def metric_check_sample(
    runs: Sequence[tuple[RunManifest, list[RunRecord]]], seed: int, n: int = METRIC_CHECK_SIZE
) -> list[RunRecord]:
    """`n` records drawn across all runs with random.Random(seed) (PLAN.md Phase 9).

    Sort all records by (run_id, query_id) before sampling, so the sample does not depend on
    file order; then draw without replacement. Raise ValueError if there are fewer than `n`.
    """
    raise NotImplementedError("TODO: sort all records, then rng.sample(records, n)")


def write_metric_check_sheet(
    path: Path, records: Sequence[RunRecord], tool_names: dict[str, str] | None = None
) -> int:
    """Write the sampled records as a CSV sheet that a person fills in. Return the row count.

    Filled in by the code: run_id, condition_id, selector, query_id, raw_output,
    parsed_name, parsed_tool_id, gold_ids, gold_names (from `tool_names`, the `d0` view's
    tool_id -> name, if given), parse_failure, and correct ("True" or "False").
    Left empty for the person: human_correct ("yes" or "no", judged from raw_output alone:
    did the model name a gold tool?) and notes.

    Raise FileExistsError if the file exists: it may already hold a person's answers.
    """
    raise NotImplementedError("TODO: csv.DictWriter with the columns above; never overwrite")


def metric_check_agreement(path: Path) -> tuple[int, int]:
    """Read a filled-in sheet and return (agreements, rows checked).

    A row agrees when human_correct is "yes" and correct is "True", or human_correct is "no"
    and correct is "False". Rows with an empty human_correct are not counted. Report agreement as agreements / rows checked, and
    list the disagreeing rows in `docs/pilot.md`.
    """
    raise NotImplementedError("TODO: compare human_correct with correct, row by row")


# --- FP4 estimate (skeleton) ------------------------------------------------------------------


def estimate_hours(n_calls: int, mean_latency_s: float, concurrency: int = 1) -> float:
    """Wall-clock hours for `n_calls` selector calls:

        hours = n_calls * mean_latency_s / concurrency / 3600

    Assumes the backend really serves `concurrency` calls in parallel at the pilot's
    latency. Say so in the report.
    """
    raise NotImplementedError("TODO: the formula above")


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
    raise NotImplementedError("TODO: the formula above")


# --- Everything the pilot needs, in one call (skeleton) ---------------------------------------


def write_pilot_outputs(runs_dir: Path, out_dir: Path, seed: int) -> list[Path]:
    """What `make analyze RUNS=results/pilot/runs OUT=results/pilot` adds for FP3:

    - `pilot_scores.csv`: `scoring.pilot_scores` for every complete run (S-7 columns);
    - `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`: `pilot_table` for each
      block, as `markdown_table` text to paste into `docs/pilot.md`;
    - `metric_check.csv`: the sheet from `metric_check_sample`, written only if it does not
      exist yet.

    Read only complete runs (`load_complete_runs`). Return the paths written.
    """
    raise NotImplementedError("TODO: call the functions above and write their outputs")
