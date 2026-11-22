"""Synthetic run logs with known answers (`workstreams/WS-D_analysis_split.md`). Owner: WS-D.

Status: skeleton. Every function raises NotImplementedError; `tests/test_synthetic.py` pins
down the expected behaviour.

Why: the analysis is built and tested before real pilot records exist (the fallback for
HO-9). A synthetic run is an ordinary S-6 run directory (`records.jsonl`, `manifest.json`,
`summary.json`) that passes `odtr contracts check`. The difference from a real run is that
the caller fixes every outcome, so every metric has a known value. For example, on 30
queries,

    SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                       n_hits=20, n_correct=12, n_errors=1, n_parse_failures=2)

gives exactly Acc_ret = 12/30 and Recall@10 = 20/30.

How outcomes are assigned (deterministic for a given seed):
1. Shuffle the query IDs with random.Random(seed).
2. Walk the shuffled list: the first `n_errors` queries get error records, the next
   `n_parse_failures` get unparseable outputs, the next `n_correct` name the gold tool, and
   the rest name a wrong candidate.
3. Retrieved pools only: the `n_correct` correct queries are always hits (a query can only
   be correct if its gold tool was retrieved); the remaining `n_hits - n_correct` hits go to
   the other queries in shuffled order. On a hit the gold tool is ranked first; on a miss it
   is not in the pool. Oracle pools always contain the gold tool.

Counts rather than rates, so there is no rounding. Latency and token counts are the
constants below, so their means are known too.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import typer

from odtr.config import make_condition_id
from odtr.contracts import RunManifest, RunRecord, SplitRow

SYNTHETIC_SELECTOR = "synthetic"
SYNTHETIC_BACKEND = "synthetic (no model; tests only)"
SYNTHETIC_SPLIT = "pilot"
POOL_SIZE = 10  # k in configs/base.yaml
CATEGORIES = ("web", "code", "customized")

# Fixed values on every record whose call returned, so their means are known in tests.
LATENCY_S = 1.0
PROMPT_TOKENS = 500
COMPLETION_TOKENS = 5
# Fixed start time, so the same seed writes byte-identical files. Record i starts at
# START_TIME + i seconds and finishes LATENCY_S later.
START_TIME = datetime(2026, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class SyntheticCondition:
    """One condition of a synthetic run, with its outcome counts.

    `check(n_queries)` must reject impossible counts:
    - n_errors + n_parse_failures + n_correct <= n_queries;
    - retrieved pools: n_hits is set and n_correct <= n_hits <= n_queries;
    - oracle pools: index_view, retriever, and n_hits are None.
    """

    pool_type: Literal["retrieved", "oracle"]
    prompt_view: str
    index_view: str | None = None
    retriever: str | None = None
    n_hits: int | None = None  # retrieved pools: queries whose gold tool is in the top 10
    n_correct: int = 0
    n_errors: int = 0
    n_parse_failures: int = 0

    @property
    def condition_id(self) -> str:
        return make_condition_id(self.pool_type, self.index_view, self.prompt_view, self.retriever)

    def check(self, n_queries: int) -> None:
        """Raise ValueError if these counts cannot happen on `n_queries` queries."""
        raise NotImplementedError("TODO: the three rules in the class docstring")


# A small made-up grid for `odtr synthetic generate` (30 queries). The unified dfull run
# raises Recall@10 but lowers Acc_ret: the pattern RQ1 looks for.
DEFAULT_CONDITIONS: tuple[SyntheticCondition, ...] = (
    SyntheticCondition(
        "retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
        n_hits=18, n_correct=12, n_errors=1,
    ),
    SyntheticCondition(
        "retrieved", prompt_view="dfull", index_view="dfull", retriever="bm25",
        n_hits=22, n_correct=11,
    ),
    SyntheticCondition("oracle", prompt_view="d0", n_correct=20, n_parse_failures=1),
    SyntheticCondition("oracle", prompt_view="dfull", n_correct=17),
    SyntheticCondition("oracle", prompt_view="d0_pad", n_correct=19),
    SyntheticCondition(
        "retrieved", prompt_view="dfull", index_view="d0", retriever="qwen3-emb",
        n_hits=20, n_correct=15,
    ),
)  # fmt: skip


def synthetic_queries(n_per_category: int) -> list[SplitRow]:
    """`n_per_category` fake queries in each of CATEGORIES, as `pilot` split rows.

    IDs are "syn_<category>_<i>" (i zero-padded to 2 digits), the labeled tool is
    "<query_id>_gold", and the gold set is that tool alone (no ToolEQ). Sorted by query ID.
    """
    raise NotImplementedError("TODO: build SplitRow objects as described above")


def make_records(
    condition: SyntheticCondition,
    queries: Sequence[SplitRow],
    seed: int,
    selector: str = SYNTHETIC_SELECTOR,
) -> list[RunRecord]:
    """One RunRecord per query, with outcomes assigned as in the module docstring.

    Each record must pass RunRecord's validation, so:
    - the pool is POOL_SIZE distinct tool IDs ("<query_id>_c0" ... plus the gold tool on a
      hit or an oracle pool);
    - retrieved records set `retrieved_list` (ranks 1..10) and `gold_ranks`; oracle records
      set `gold_injected=False` and leave both null;
    - error records have `error` set and no output, tokens, latency, or finish_reason;
    - a parse failure has a raw output that names no candidate and `parsed_tool_id=None`.
    Call `condition.check(len(queries))` first. Records come out in query-ID order.
    """
    raise NotImplementedError("TODO: shuffle, assign outcomes, build each RunRecord")


def make_manifest(
    condition: SyntheticCondition,
    records: Sequence[RunRecord],
    seed: int,
    selector: str = SYNTHETIC_SELECTOR,
) -> RunManifest:
    """A `status: complete` manifest for the records.

    Use the records' run_id, "synthetic" for owner, git_commit, and config_hash, and
    config = {"base": {}, "run": {...the six run keys...}} so `report.build_registry` can
    read the split. Timestamps come from the records, never from the clock.
    """
    raise NotImplementedError("TODO: fill every RunManifest field from the condition")


def write_run(runs_dir: Path, manifest: RunManifest, records: Sequence[RunRecord]) -> Path:
    """Write `runs_dir/<run_id>/` with records.jsonl, manifest.json, and summary.json
    (`RunSummary.from_records`), using the writers in `odtr.contracts`. Return the run
    directory. Raise FileExistsError if the run directory already exists."""
    raise NotImplementedError("TODO: write the three files with contracts.write_*")


def write_synthetic_runs(
    runs_dir: Path,
    conditions: Sequence[SyntheticCondition],
    seed: int,
    n_per_category: int = 10,
    selectors: Sequence[str] = (SYNTHETIC_SELECTOR,),
) -> list[Path]:
    """One synthetic run per (selector, condition), all on the same queries. Return the run
    directories in the order written."""
    raise NotImplementedError("TODO: loop over selectors and conditions, call write_run")


# --- CLI: `odtr synthetic generate` ----------------------------------------------------------

app = typer.Typer(help="Synthetic run logs with known answers (tests only).", no_args_is_help=True)


@app.command("generate")
def generate_cmd(
    out: Annotated[Path, typer.Option(help="Runs directory to write into.")],
    n_per_category: Annotated[int, typer.Option(min=1, help="Queries per category.")] = 10,
    seed: Annotated[int | None, typer.Option(help="Default: global_seed in base.yaml.")] = None,
) -> None:
    """Write DEFAULT_CONDITIONS as synthetic runs, e.g. to try `make analyze RUNS=<out>`."""
    from odtr.config import load_base

    seed = load_base()["global_seed"] if seed is None else seed
    paths = write_synthetic_runs(out, DEFAULT_CONDITIONS, seed, n_per_category)
    typer.echo(f"{len(paths)} synthetic runs written to {out}")
