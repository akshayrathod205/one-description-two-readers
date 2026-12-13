"""Synthetic run logs with known answers (`workstreams/WS-D_analysis_split.md`). Owner: WS-D.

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
4. Oracle pools only: the last `n_injected` queries in shuffled order have
   `gold_injected=True` (the gold tool was added because the dense `d0` ranking missed it).
   They come after the correct block, like the hard injected queries of the real pilot.

Counts rather than rates, so there is no rounding. Latency and token counts are the
constants below, so their means are known too.

Every condition walks the same shuffled order, so outcomes overlap in a known way. For
example, two oracle runs with no errors or parse failures and 17 and 20 correct answers have
nested correct sets: 3 queries fixed and none broken. That makes paired statistics exactly
predictable in tests. Synthetic logs are for known-answer tests only, never for estimating
power: real views change only a few queries, which no rule here imitates.

Try it: `odtr synthetic generate --out <dir>`, then `make analyze RUNS=<dir> OUT=<dir2>`.
Tests: `tests/test_synthetic.py`.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

import typer

from odtr.config import make_condition_id
from odtr.contracts import (
    ErrorInfo,
    RankedTool,
    RunManifest,
    RunRecord,
    RunSummary,
    Split,
    SplitRow,
    write_json,
    write_jsonl,
)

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
# What the synthetic selector "says" when its output cannot be parsed: it names no candidate.
UNPARSEABLE_OUTPUT = "I am not sure which tool fits."

Outcome = Literal["error", "parse_failure", "correct", "wrong"]


@dataclass(frozen=True)
class SyntheticCondition:
    """One condition of a synthetic run, with its outcome counts.

    `check(n_queries)` must reject impossible counts:
    - n_errors + n_parse_failures + n_correct <= n_queries;
    - retrieved pools: n_hits is set, n_correct <= n_hits <= n_queries, and n_injected = 0;
    - oracle pools: index_view, retriever, and n_hits are None, and n_injected <= n_queries.
    """

    pool_type: Literal["retrieved", "oracle"]
    prompt_view: str
    index_view: str | None = None
    retriever: str | None = None
    n_hits: int | None = None  # retrieved pools: queries whose gold tool is in the top 10
    n_correct: int = 0
    n_errors: int = 0
    n_parse_failures: int = 0
    n_injected: int = 0  # oracle pools: queries whose gold tool was injected (step 4)

    @property
    def condition_id(self) -> str:
        return make_condition_id(self.pool_type, self.index_view, self.prompt_view, self.retriever)

    def check(self, n_queries: int) -> None:
        """Raise ValueError if these counts cannot happen on `n_queries` queries."""
        name = self.condition_id
        if self.n_errors + self.n_parse_failures + self.n_correct > n_queries:
            raise ValueError(f"{name}: errors + parse failures + correct > {n_queries} queries")
        if self.pool_type == "oracle":
            if (self.index_view, self.retriever, self.n_hits) != (None, None, None):
                raise ValueError(f"{name}: an oracle pool has no index_view, retriever, or n_hits")
            if self.n_injected > n_queries:
                raise ValueError(f"{name}: n_injected > {n_queries} queries")
            return
        if self.n_injected:
            raise ValueError(f"{name}: only oracle pools have injected gold tools")
        if self.n_hits is None:
            raise ValueError(f"{name}: a retrieved pool needs n_hits")
        if not self.n_correct <= self.n_hits <= n_queries:
            raise ValueError(f"{name}: need n_correct <= n_hits <= {n_queries}")


# A small made-up grid for `odtr synthetic generate` and the study-table tests (30 queries).
# It has every kind of comparison the tables make: oracle views against d0 (and the d0_pad
# length control), unified views against d0 on two retrievers, and a split cell of the 2x3
# grid with both unified cells on its retriever. The unified dfull runs raise Recall@10 but
# lower Acc_ret: the pattern RQ1 looks for.
DEFAULT_CONDITIONS: tuple[SyntheticCondition, ...] = (
    SyntheticCondition(
        "retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
        n_hits=18, n_correct=12, n_errors=1,
    ),
    SyntheticCondition(
        "retrieved", prompt_view="dfull", index_view="dfull", retriever="bm25",
        n_hits=22, n_correct=11,
    ),
    SyntheticCondition(
        "oracle", prompt_view="d0", n_correct=20, n_parse_failures=1, n_injected=8,
    ),
    SyntheticCondition("oracle", prompt_view="dfull", n_correct=17),
    SyntheticCondition("oracle", prompt_view="d0_pad", n_correct=19),
    SyntheticCondition(
        "retrieved", prompt_view="d0", index_view="d0", retriever="qwen3-emb",
        n_hits=19, n_correct=13,
    ),
    SyntheticCondition(
        "retrieved", prompt_view="dfull", index_view="dfull", retriever="qwen3-emb",
        n_hits=21, n_correct=12,
    ),
    SyntheticCondition(
        "retrieved", prompt_view="dfull", index_view="d0", retriever="qwen3-emb",
        n_hits=20, n_correct=15,
    ),
)  # fmt: skip


def synthetic_queries(n_per_category: int, split: Split = SYNTHETIC_SPLIT) -> list[SplitRow]:
    """`n_per_category` fake queries in each of CATEGORIES, as rows of `split`.

    IDs are "syn_<category>_<i>" (i zero-padded to 3 digits, whatever the split), the labeled
    tool is "<query_id>_gold", and the gold set is that tool alone (no ToolEQ). Sorted by
    query ID. Since IDs do not depend on the split, the `api_subset` queries (fewer per
    category) are test queries, as in the real data.
    """
    queries = []
    for category in CATEGORIES:
        for i in range(n_per_category):
            query_id = f"syn_{category}_{i:03d}"
            gold = f"{query_id}_gold"
            queries.append(
                SplitRow(
                    query_id=query_id,
                    split=split,
                    category=category,
                    text=f"Synthetic {category} query {i}",
                    labeled_tool_id=gold,
                    gold_ids=[gold],
                    tooleq_covered=False,
                )
            )
    return sorted(queries, key=lambda q: q.query_id)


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
      set `gold_injected` (step 4) and leave both null;
    - error records have `error` set and no output, tokens, latency, or finish_reason;
    - a parse failure has a raw output that names no candidate and `parsed_tool_id=None`.
    Call `condition.check(len(queries))` first. Records come out in query-ID order.
    """
    if not queries:
        raise ValueError("a synthetic run needs at least one query")
    condition.check(len(queries))
    queries = sorted(queries, key=lambda q: q.query_id)
    outcomes, hits, injected = _assign_outcomes(condition, [q.query_id for q in queries], seed)
    run_id = _run_id(queries[0].split, condition.condition_id, selector)
    return [
        _make_record(
            condition,
            query,
            outcome=outcomes[query.query_id],
            hit=query.query_id in hits,
            injected=query.query_id in injected,
            run_id=run_id,
            selector=selector,
            started_at=START_TIME + timedelta(seconds=i),
        )
        for i, query in enumerate(queries)
    ]


def _assign_outcomes(
    condition: SyntheticCondition, query_ids: Sequence[str], seed: int
) -> tuple[dict[str, Outcome], set[str], set[str]]:
    """Steps 1-4 of the module docstring. Returns {query_id: outcome}, the query IDs whose
    gold tool was retrieved (retrieved pools), and those whose gold tool was injected
    (oracle pools). Each set is empty for the other pool type."""
    order = list(query_ids)
    random.Random(seed).shuffle(order)

    plan: list[Outcome] = []
    plan += ["error"] * condition.n_errors
    plan += ["parse_failure"] * condition.n_parse_failures
    plan += ["correct"] * condition.n_correct
    plan += ["wrong"] * (len(order) - len(plan))
    outcomes = dict(zip(order, plan, strict=True))

    if condition.pool_type == "oracle":
        injected = order[len(order) - condition.n_injected :]
        return outcomes, set(), set(injected)
    correct = [q for q in order if outcomes[q] == "correct"]
    others = [q for q in order if outcomes[q] != "correct"]
    n_other_hits = condition.n_hits - condition.n_correct  # n_hits is set: see check()
    return outcomes, set(correct + others[:n_other_hits]), set()


def _run_id(split: str, condition_id: str, selector: str) -> str:
    """Same format as the runner's run IDs (`selection.make_run_id`), trial 0."""
    return f"{split}__{condition_id.replace('/', '__')}__{selector}__t0"


def _make_record(
    condition: SyntheticCondition,
    query: SplitRow,
    outcome: Outcome,
    hit: bool,
    injected: bool,
    run_id: str,
    selector: str,
    started_at: datetime,
) -> RunRecord:
    """One record. A synthetic tool's name is its tool ID."""
    gold = query.labeled_tool_id
    distractors = [f"{query.query_id}_c{j}" for j in range(POOL_SIZE)]
    gold_in_pool = condition.pool_type == "oracle" or hit
    pool = [gold, *distractors[: POOL_SIZE - 1]] if gold_in_pool else distractors

    # Retrieved pools keep their ranking (gold first on a hit); oracle pools have none.
    retrieved_list = gold_ranks = None
    if condition.pool_type == "retrieved":
        retrieved_list = [
            RankedTool(tool_id=tool_id, score=float(POOL_SIZE - i), rank=i + 1)
            for i, tool_id in enumerate(pool)
        ]
        rank_of = {t.tool_id: t.rank for t in retrieved_list}
        gold_ranks = [rank_of.get(g) for g in query.gold_ids]

    # What the selector answered. distractors[0] is in every pool and is never gold.
    answer = {"correct": gold, "wrong": distractors[0]}.get(outcome)
    returned = outcome != "error"
    if not returned:
        raw_output = None
    elif outcome == "parse_failure":
        raw_output = UNPARSEABLE_OUTPUT
    else:
        raw_output = answer

    finished_at = started_at + timedelta(seconds=LATENCY_S)
    return RunRecord(
        run_id=run_id,
        trial_id=0,
        condition_id=condition.condition_id,
        git_commit="synthetic",
        config_hash="synthetic",
        timestamp=finished_at,
        started_at=started_at,
        finished_at=finished_at,
        query_id=query.query_id,
        category=query.category,
        split=query.split,
        selector=selector,
        selector_revision="synthetic",
        retriever=condition.retriever,
        index_view=condition.index_view,
        prompt_view=condition.prompt_view,
        pool_type=condition.pool_type,
        candidates=pool,
        retrieved_list=retrieved_list,
        gold_ids=query.gold_ids,
        gold_ranks=gold_ranks,
        gold_injected=injected if condition.pool_type == "oracle" else None,
        raw_output=raw_output,
        parsed_name=answer,
        parsed_tool_id=answer,
        parse_failure=outcome == "parse_failure",
        correct=outcome == "correct",
        prompt_tokens=PROMPT_TOKENS if returned else None,
        completion_tokens=COMPLETION_TOKENS if returned else None,
        latency_s=LATENCY_S if returned else None,
        finish_reason="stop" if returned else None,
        error=None if returned else ErrorInfo(type="SyntheticError", message="synthetic failure"),
    )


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
    if not records:
        raise ValueError("a manifest needs at least one record")
    if {r.condition_id for r in records} != {condition.condition_id}:
        raise ValueError(f"the records are not all from {condition.condition_id}")
    run = {
        "index_view": condition.index_view,
        "pool_type": condition.pool_type,
        "prompt_view": condition.prompt_view,
        "retriever": condition.retriever,
        "selector": selector,
        "split": records[0].split,
    }
    return RunManifest(
        run_id=records[0].run_id,
        condition_id=condition.condition_id,
        trial_id=0,
        status="complete",
        owner="synthetic",
        git_commit="synthetic",
        config_hash="synthetic",
        config={"base": {}, "run": run},
        selector=selector,
        selector_revision=records[0].selector_revision,
        backend=SYNTHETIC_BACKEND,
        models={},
        data_hashes={},
        prompt_hashes={},
        git_dirty=False,
        seeds={"synthetic_seed": seed},
        hardware={"cpu": "synthetic"},
        n_expected=len(records),
        created_at=min(r.started_at for r in records),
        completed_at=max(r.finished_at for r in records),
    )


def write_run(runs_dir: Path, manifest: RunManifest, records: Sequence[RunRecord]) -> Path:
    """Write `runs_dir/<run_id>/` with records.jsonl, manifest.json, and summary.json
    (`RunSummary.from_records`), using the writers in `odtr.contracts`. Return the run
    directory. Raise FileExistsError if the run directory already exists."""
    run_dir = Path(runs_dir) / manifest.run_id
    if run_dir.exists():
        raise FileExistsError(f"{run_dir} already exists; synthetic runs are never overwritten")
    write_jsonl(run_dir / "records.jsonl", records)
    write_json(run_dir / "manifest.json", manifest)
    write_json(run_dir / "summary.json", RunSummary.from_records(records, manifest.backend))
    return run_dir


def write_synthetic_runs(
    runs_dir: Path,
    conditions: Sequence[SyntheticCondition],
    seed: int,
    n_per_category: int = 10,
    selectors: Sequence[str] = (SYNTHETIC_SELECTOR,),
    split: Split = SYNTHETIC_SPLIT,
) -> list[Path]:
    """One synthetic run per (selector, condition), all on the same queries of `split`.
    Return the run directories in the order written."""
    queries = synthetic_queries(n_per_category, split)
    paths = []
    for selector in selectors:
        for condition in conditions:
            records = make_records(condition, queries, seed, selector)
            manifest = make_manifest(condition, records, seed, selector)
            paths.append(write_run(runs_dir, manifest, records))
    return paths


# --- CLI: `odtr synthetic generate` ----------------------------------------------------------

app = typer.Typer(help="Synthetic run logs with known answers (tests only).", no_args_is_help=True)


@app.command("generate")
def generate_cmd(
    out: Annotated[Path, typer.Option(help="Runs directory to write into.")],
    n_per_category: Annotated[int, typer.Option(min=1, help="Queries per category.")] = 10,
    seed: Annotated[int | None, typer.Option(help="Default: global_seed in base.yaml.")] = None,
    split: Annotated[str, typer.Option(help="pilot, dev, test or api_subset.")] = SYNTHETIC_SPLIT,
) -> None:
    """Write DEFAULT_CONDITIONS as synthetic runs, e.g. to try `make analyze RUNS=<out>`."""
    from odtr.config import load_base

    seed = load_base()["global_seed"] if seed is None else seed
    paths = write_synthetic_runs(out, DEFAULT_CONDITIONS, seed, n_per_category, split=split)
    typer.echo(f"{len(paths)} synthetic runs written to {out}")
