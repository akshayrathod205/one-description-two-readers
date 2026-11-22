"""Tests for odtr.analysis.synthetic: synthetic runs are valid S-6 runs with known answers.

Tests marked `todo` cover skeleton functions: they are expected to fail with
NotImplementedError. When you implement a function, delete `@todo` from its tests.
"""

from __future__ import annotations

import pytest

from odtr.analysis import scoring
from odtr.analysis.synthetic import (
    DEFAULT_CONDITIONS,
    LATENCY_S,
    SyntheticCondition,
    make_manifest,
    make_records,
    synthetic_queries,
    write_run,
    write_synthetic_runs,
)
from odtr.contracts import check_tree

todo = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="skeleton")

SEED = 1
RETRIEVED = SyntheticCondition(
    "retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
    n_hits=20, n_correct=12, n_errors=1, n_parse_failures=2,
)  # fmt: skip
ORACLE = SyntheticCondition("oracle", prompt_view="dfull", n_correct=17)


def test_condition_id():
    assert RETRIEVED.condition_id == "unified/d0/bm25"
    assert ORACLE.condition_id == "oracle/dfull"


@todo
def test_synthetic_queries():
    queries = synthetic_queries(n_per_category=10)
    assert len(queries) == 30
    assert {q.category for q in queries} == {"web", "code", "customized"}
    assert all(q.split == "pilot" and q.gold_ids == [q.labeled_tool_id] for q in queries)


@todo
@pytest.mark.parametrize(
    "condition",
    [
        SyntheticCondition("oracle", prompt_view="d0", n_correct=31),  # more than 30 queries
        SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                           n_hits=5, n_correct=6),  # correct needs a hit
        SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                           n_correct=1),  # n_hits missing
    ],
)  # fmt: skip
def test_impossible_counts_are_rejected(condition):
    with pytest.raises(ValueError):
        condition.check(n_queries=30)


@todo
def test_records_have_the_requested_counts():
    records = make_records(RETRIEVED, synthetic_queries(10), seed=SEED)
    assert len(records) == 30
    assert sum(r.correct for r in records) == 12
    assert sum(r.error is not None for r in records) == 1
    assert sum(r.parse_failure for r in records) == 2
    assert sum(scoring.retrieval_hit(r) for r in records) == 20


@todo
def test_scoring_recovers_the_known_answers():
    records = make_records(RETRIEVED, synthetic_queries(10), seed=SEED)
    assert scoring.accuracy(records) == pytest.approx(12 / 30)
    assert scoring.recall_at_k(records) == pytest.approx(20 / 30)
    assert scoring.mean_latency_s(records) == pytest.approx(LATENCY_S)


@todo
def test_same_seed_same_records():
    queries = synthetic_queries(10)
    assert make_records(ORACLE, queries, seed=SEED) == make_records(ORACLE, queries, seed=SEED)


@todo
def test_written_run_passes_the_contract_check(tmp_path):
    records = make_records(ORACLE, synthetic_queries(10), seed=SEED)
    run_dir = write_run(tmp_path, make_manifest(ORACLE, records, seed=SEED), records)
    assert (run_dir / "summary.json").is_file()
    counts = check_tree({"runs": tmp_path})
    assert counts[f"runs/{run_dir.name}/records.jsonl"] == 30


@todo
def test_write_run_refuses_to_overwrite(tmp_path):
    records = make_records(ORACLE, synthetic_queries(10), seed=SEED)
    manifest = make_manifest(ORACLE, records, seed=SEED)
    write_run(tmp_path, manifest, records)
    with pytest.raises(FileExistsError):
        write_run(tmp_path, manifest, records)


@todo
def test_default_grid_loads_as_complete_runs(tmp_path):
    paths = write_synthetic_runs(tmp_path, DEFAULT_CONDITIONS, seed=SEED)
    assert len(paths) == len(DEFAULT_CONDITIONS)
    assert len(scoring.load_complete_runs(tmp_path)) == len(DEFAULT_CONDITIONS)
