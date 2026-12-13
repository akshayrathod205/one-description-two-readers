"""Scoring: per-run metrics computed from run records (PLAN.md Phase 7). Owner: WS-D.

Every number comes from the records on disk (Rule 7), never from the runner's memory.
Two conventions hold for every metric in this module:

- A record whose call raised (`error` set) or whose output could not be parsed
  (`parse_failure`) stays in the denominator and counts as incorrect (Rule 5). The runner
  already writes `correct=False` for both, so accuracy is a plain mean of `correct`.
- Until ToolEQ is released (`docs/data_audit.md` Q4), each gold set G(q) holds only the
  labeled tool. Recall@10 is then the hit rate: was the labeled tool in the top 10?

Uses:
- `load_runs`, `load_complete_runs`, `score_run`: `make analyze` (the `scores` table).
- The per-run metrics: the FP3 pilot tables (`pilot_scores`) and, after FP3, the paired
  statistics in `stats.py` (`correctness_by_query`, `hits_by_query`, `hit_accuracy`).
Tests: `tests/test_scoring.py` (fixture runs) and `tests/test_synthetic.py` (known answers).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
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


# --- Per-run metrics ------------------------------------------------------------------------


def _mean(values: Sequence[float]) -> float | None:
    """Plain mean, or None when there is nothing to average."""
    return sum(values) / len(values) if values else None


def block_of(condition_id: str) -> str:
    """The block a condition belongs to: the part of the condition ID before the first "/".

    Condition IDs come from `odtr.config.make_condition_id`:
        "unified/dfull/bm25"        -> "unified"
        "oracle/d0_pad"             -> "oracle"
        "split/d0+dcon/qwen3-emb"   -> "split"
    Raise ValueError if the prefix is not one of BLOCKS.
    """
    block = condition_id.split("/", 1)[0]
    if block not in BLOCKS:
        raise ValueError(f"condition {condition_id!r} is in no block of {BLOCKS}")
    return block


def accuracy(records: Sequence[RunRecord]) -> float:
    """Acc_orc (oracle pool) or Acc_ret (retrieved pool) of one run.

        accuracy = (number of records with correct == True) / (number of records)

    Error and parse-failure records are already `correct=False`, so they lower accuracy
    without any special case. Raise ValueError on an empty run.
    """
    if not records:
        raise ValueError("accuracy of a run with no records")
    return sum(r.correct for r in records) / len(records)


def retrieval_hit(record: RunRecord) -> bool | None:
    """Was a gold tool in the retrieved top k for this record's query?

    `record.gold_ranks[i]` is the rank of `record.gold_ids[i]` in `retrieved_list`, or None
    when that tool was not retrieved. A hit means at least one rank is not None.

    Return None for oracle records: they have no retrieval step (`gold_ranks` is null).
    Retrieval happens before the selector call, so an error record still has a hit or miss.
    """
    if record.gold_ranks is None:  # oracle pool: no retrieval step
        return None
    return any(rank is not None for rank in record.gold_ranks)


def recall_at_k(records: Sequence[RunRecord]) -> float | None:
    """Recall@10 on this run's queries: the share of records where `retrieval_hit` is True.

    With one gold tool per query this is the hit rate (PLAN.md §2). Return None for an
    oracle run.
    """
    hits = [hit for hit in map(retrieval_hit, records) if hit is not None]
    return _mean(hits)


def mean_reciprocal_rank(records: Sequence[RunRecord]) -> float | None:
    """MRR@10 on this run's queries, read from `gold_ranks`.

    For each record: 1 / (best rank among its gold tools), or 0 when no gold tool was
    retrieved. MRR is the mean over records. Return None for an oracle run.
    Used by the trend analysis (`stats.spearman`), after FP3.
    """
    reciprocal_ranks = []
    for r in records:
        if r.gold_ranks is None:  # oracle record
            continue
        found = [rank for rank in r.gold_ranks if rank is not None]
        reciprocal_ranks.append(1 / min(found) if found else 0.0)
    return _mean(reciprocal_ranks)


def hit_accuracy(records: Sequence[RunRecord]) -> float | None:
    """A_hit: accuracy over only the records whose gold tool was retrieved.

        A_hit = (records that are correct) / (records with retrieval_hit == True)

    With one gold tool per query, a query can only be correct if its gold tool was in the
    pool, so Acc_ret = Recall@10 * A_hit exactly. This is the input to the decomposition in
    `stats.decompose`. Return None for an oracle run or when no record is a hit.
    """
    hits = [r for r in records if retrieval_hit(r)]
    return _mean([r.correct for r in hits])


def mean_latency_s(records: Sequence[RunRecord]) -> float | None:
    """Mean `latency_s` over the records whose call returned. Error records have no latency
    and are left out. Return None if every call raised."""
    return _mean([r.latency_s for r in records if r.latency_s is not None])


def mean_tokens(
    records: Sequence[RunRecord], field: Literal["prompt_tokens", "completion_tokens"]
) -> float | None:
    """Mean prompt or completion tokens over the records whose call returned. Token counts
    come from the backend's `usage`, so they use each model's own tokenizer (PLAN.md §2).
    Return None if every call raised."""
    counts = [getattr(r, field) for r in records]
    return _mean([c for c in counts if c is not None])


def wall_clock_s(records: Sequence[RunRecord]) -> float:
    """Elapsed time of the run in seconds: from the earliest `started_at` to the latest
    `finished_at`. Same definition as `RunSummary.wall_clock_s`, recomputed from records."""
    if not records:
        raise ValueError("wall-clock time of a run with no records")
    start = min(r.started_at for r in records)
    end = max(r.finished_at for r in records)
    return (end - start).total_seconds()


def accuracy_by_category(records: Sequence[RunRecord]) -> dict[str, float]:
    """`accuracy` for each category (web, code, customized) that appears in the records,
    keyed by category name. FP3 asks for performance across task categories."""
    by_category: dict[str, list[RunRecord]] = defaultdict(list)
    for r in records:
        by_category[r.category].append(r)
    return {category: accuracy(group) for category, group in sorted(by_category.items())}


def correctness_by_query(records: Sequence[RunRecord]) -> dict[str, bool]:
    """{query_id: correct} for one run: the input to every paired test in `stats.py`.

    Raise ValueError if a query_id appears twice (a run with several trials would need
    (query_id, trial_id) keys; the pilot and the study use one trial).
    """
    return _by_query(records, lambda r: r.correct)


def hits_by_query(records: Sequence[RunRecord]) -> dict[str, bool]:
    """{query_id: retrieval_hit} for one retrieved-pool run: the input to the fixed/broken
    counts at the retrieval stage (`stats.fixed_broken`). Raise ValueError for an oracle run
    or a duplicate query_id."""
    if any(r.gold_ranks is None for r in records):
        raise ValueError("hits_by_query needs a retrieved-pool run; oracle pools have no retrieval")
    return _by_query(records, lambda r: bool(retrieval_hit(r)))


def _by_query(records: Sequence[RunRecord], value: Callable[[RunRecord], bool]) -> dict[str, bool]:
    """{query_id: value(record)}, refusing a query_id that appears twice."""
    out: dict[str, bool] = {}
    for r in records:
        if r.query_id in out:
            raise ValueError(f"query {r.query_id!r} appears twice in one run")
        out[r.query_id] = value(r)
    return out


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
    if not records:
        return []
    acc_metric = "acc_orc" if records[0].pool_type == "oracle" else "acc_ret"
    values: dict[str, float | None] = {
        "n_records": len(records),
        "n_errors": sum(r.error is not None for r in records),
        "n_parse_failures": sum(r.parse_failure for r in records),
        acc_metric: accuracy(records),
        "recall_at_10": recall_at_k(records),
        "mean_prompt_tokens": mean_tokens(records, "prompt_tokens"),
        "mean_completion_tokens": mean_tokens(records, "completion_tokens"),
        "mean_latency_s": mean_latency_s(records),
        "wall_clock_s": wall_clock_s(records),
    }
    return [
        ResultRow(
            table="pilot",
            selector=manifest.selector,
            condition_id=manifest.condition_id,
            metric=metric,
            value=value,
            n=len(records),
        )
        for metric, value in values.items()
        if value is not None
    ]


# --- Re-parsing runs logged before a parser fix --------------------------------------------------


def reparse(records: Sequence[RunRecord], tool_names: dict[str, str]) -> list[RunRecord]:
    """Re-score records with the current output parser (DEC-9, `selection.parse_output`).

    For runs logged before a parser fix, such as WS-C's E-C1 r1 runs used by E-D1. Each
    record's candidate names are rebuilt as its cards showed them (`selection.disambiguate`
    adds "[k]" to shared names, in pool order), its raw output is parsed again, and
    parsed_name, parsed_tool_id, parse_failure and correct are recomputed. Error records are
    returned unchanged. The run files are never rewritten (Rule 7): this is for analysis only,
    and the report says which runs were re-parsed.

    `tool_names` is tool_id -> name (`report.load_tool_names`). Raise KeyError if a candidate
    has no name.
    """
    from odtr.contracts import ViewRow
    from odtr.selection import disambiguate, parse_output

    out = []
    for r in records:
        if r.error is not None or r.raw_output is None:
            out.append(r)
            continue
        # disambiguate works on cards; only the tool IDs and names matter here.
        names = [tool_names[t] for t in r.candidates]
        cards = [
            ViewRow(tool_id=t, name=name, text=name, n_words=len(name.split()))
            for t, name in zip(r.candidates, names, strict=True)
        ]
        candidates = [(c.tool_id, c.name) for c in disambiguate(cards)]
        name, tool_id = parse_output(r.raw_output, candidates)
        out.append(
            r.model_copy(
                update={
                    "parsed_name": name,
                    "parsed_tool_id": tool_id,
                    "parse_failure": tool_id is None,
                    "correct": tool_id in r.gold_ids,
                }
            )
        )
    return out
