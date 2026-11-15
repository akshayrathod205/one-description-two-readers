"""STUB (WS-0 bootstrap). Owner: WS-D. Extend to every table and figure in PLAN.md Phase 8.

What the stub does: writes the run registry (from runs/*/manifest.json, all statuses) and a
scores table (complete runs only) to the results directory, in S-7 format.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from odtr.analysis.scoring import load_complete_runs, load_runs, score_run
from odtr.config import REPO_ROOT
from odtr.contracts import RegistryRow, ResultRow, write_csv

app = typer.Typer(help="Tables, figures, and the run registry (S-7). STUB.", no_args_is_help=True)


def build_registry(runs_dir: Path) -> list[RegistryRow]:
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
    complete = sum(r.status == "complete" for r in registry)
    typer.echo(f"registry: {len(registry)} runs ({complete} complete); scores: {len(scores)} rows")
