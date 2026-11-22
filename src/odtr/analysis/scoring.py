"""Scoring: per-run metrics computed from run records (PLAN.md Phase 7). Owner: WS-D.

Every number comes from the records on disk (Rule 7), never from the runner's memory.
Two conventions hold for every metric in this module:

- A record whose call raised (`error` set) or whose output could not be parsed
  (`parse_failure`) stays in the denominator and counts as incorrect (Rule 5). The runner
  already writes `correct=False` for both, so accuracy is a plain mean of `correct`.
- Until ToolEQ is released (`docs/data_audit.md` Q4), each gold set G(q) holds only the
  labeled tool. Recall@10 is then the hit rate: was the labeled tool in the top 10?

Status:
- Working (used by `make analyze` and the fixture pipeline): `load_runs`,
  `load_complete_runs`, `score_run`.
- Skeleton (raise NotImplementedError): everything below "Per-run metrics". Their expected
  behaviour is pinned down by the tests in `tests/test_scoring.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from odtr.contracts import ResultRow, RunManifest, RunRecord, read_json, read_jsonl

# The three blocks of the run matrix (PLAN.md Phase 9). A condition ID starts with one of them.
BLOCKS = ("unified", "oracle", "split")

# --- Loading runs (working) -----------------------------------------------------------------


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
    """The `scores` table rows for one run: accuracy, parse-failure rate, failure rate, and
    mean prompt tokens."""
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


# --- Per-run metrics (skeleton) -------------------------------------------------------------


def block_of(condition_id: str) -> str:
    """The block a condition belongs to: the part of the condition ID before the first "/".

    Condition IDs come from `odtr.config.make_condition_id`:
        "unified/dfull/bm25"        -> "unified"
        "oracle/d0_pad"             -> "oracle"
        "split/d0+dcon/qwen3-emb"   -> "split"
    Raise ValueError if the prefix is not one of BLOCKS.
    """
    raise NotImplementedError("TODO: split on '/' and check the prefix is in BLOCKS")


def accuracy(records: Sequence[RunRecord]) -> float:
    """Acc_orc (oracle pool) or Acc_ret (retrieved pool) of one run.

        accuracy = (number of records with correct == True) / (number of records)

    Error and parse-failure records are already `correct=False`, so they lower accuracy
    without any special case. Raise ValueError on an empty run.
    """
    raise NotImplementedError("TODO: mean of r.correct over all records")


def retrieval_hit(record: RunRecord) -> bool | None:
    """Was a gold tool in the retrieved top k for this record's query?

    `record.gold_ranks[i]` is the rank of `record.gold_ids[i]` in `retrieved_list`, or None
    when that tool was not retrieved. A hit means at least one rank is not None.

    Return None for oracle records: they have no retrieval step (`gold_ranks` is null).
    Retrieval happens before the selector call, so an error record still has a hit or miss.
    """
    raise NotImplementedError("TODO: None for oracle; else any(rank is not None)")


def recall_at_k(records: Sequence[RunRecord]) -> float | None:
    """Recall@10 on this run's queries: the share of records where `retrieval_hit` is True.

    With one gold tool per query this is the hit rate (PLAN.md §2). Return None for an
    oracle run.
    """
    raise NotImplementedError("TODO: mean of retrieval_hit over records; None for oracle")


def mean_reciprocal_rank(records: Sequence[RunRecord]) -> float | None:
    """MRR@10 on this run's queries, read from `gold_ranks`.

    For each record: 1 / (best rank among its gold tools), or 0 when no gold tool was
    retrieved. MRR is the mean over records. Return None for an oracle run.
    Used by the trend analysis (`stats.spearman`), after FP3.
    """
    raise NotImplementedError("TODO: mean of 1/min(rank), 0 for a miss; None for oracle")


def hit_accuracy(records: Sequence[RunRecord]) -> float | None:
    """A_hit: accuracy over only the records whose gold tool was retrieved.

        A_hit = (records that are correct) / (records with retrieval_hit == True)

    With one gold tool per query, a query can only be correct if its gold tool was in the
    pool, so Acc_ret = Recall@10 * A_hit exactly. This is the input to the decomposition in
    `stats.decompose`. Return None for an oracle run or when no record is a hit.
    """
    raise NotImplementedError("TODO: accuracy restricted to records with a retrieval hit")


def mean_latency_s(records: Sequence[RunRecord]) -> float | None:
    """Mean `latency_s` over the records whose call returned. Error records have no latency
    and are left out. Return None if every call raised."""
    raise NotImplementedError("TODO: mean of latency_s, skipping None")


def mean_tokens(
    records: Sequence[RunRecord], field: Literal["prompt_tokens", "completion_tokens"]
) -> float | None:
    """Mean prompt or completion tokens over the records whose call returned. Token counts
    come from the backend's `usage`, so they use each model's own tokenizer (PLAN.md §2).
    Return None if every call raised."""
    raise NotImplementedError("TODO: mean of getattr(r, field), skipping None")


def wall_clock_s(records: Sequence[RunRecord]) -> float:
    """Elapsed time of the run in seconds: from the earliest `started_at` to the latest
    `finished_at`. Same definition as `RunSummary.wall_clock_s`, recomputed from records."""
    raise NotImplementedError("TODO: (max finished_at - min started_at).total_seconds()")


def accuracy_by_category(records: Sequence[RunRecord]) -> dict[str, float]:
    """`accuracy` for each category (web, code, customized) that appears in the records,
    keyed by category name. FP3 asks for performance across task categories."""
    raise NotImplementedError("TODO: group records by r.category, then call accuracy()")


def correctness_by_query(records: Sequence[RunRecord]) -> dict[str, bool]:
    """{query_id: correct} for one run: the input to every paired test in `stats.py`.

    Raise ValueError if a query_id appears twice (a run with several trials would need
    (query_id, trial_id) keys; the pilot and the study use one trial).
    """
    raise NotImplementedError("TODO: build the dict, refusing duplicate query IDs")


def hits_by_query(records: Sequence[RunRecord]) -> dict[str, bool]:
    """{query_id: retrieval_hit} for one retrieved-pool run: the input to the fixed/broken
    counts at the retrieval stage (`stats.fixed_broken`). Raise ValueError for an oracle run
    or a duplicate query_id."""
    raise NotImplementedError("TODO: like correctness_by_query, with retrieval_hit")


def pilot_scores(manifest: RunManifest, records: Sequence[RunRecord]) -> list[ResultRow]:
    """Every pilot number for one run (PLAN.md Phase 9), as S-7 rows with table="pilot".

    One ResultRow per metric, with `selector` and `condition_id` from the manifest and
    `n = len(records)`:
        n_records, n_errors, n_parse_failures,
        acc_orc or acc_ret (by pool type),
        recall_at_10 (retrieved runs only: leave the row out for oracle runs),
        mean_prompt_tokens, mean_completion_tokens, mean_latency_s, wall_clock_s.
    Build it from the functions above. A metric whose value is None is left out.
    """
    raise NotImplementedError("TODO: collect the metrics above into ResultRow objects")
