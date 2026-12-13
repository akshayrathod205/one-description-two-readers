"""Tests for odtr.analysis.synthetic: synthetic runs are valid S-6 runs with known answers."""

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

SEED = 1
RETRIEVED = SyntheticCondition(
    "retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
    n_hits=20, n_correct=12, n_errors=1, n_parse_failures=2,
)  # fmt: skip
ORACLE = SyntheticCondition("oracle", prompt_view="dfull", n_correct=17)


def test_condition_id():
    assert RETRIEVED.condition_id == "unified/d0/bm25"
    assert ORACLE.condition_id == "oracle/dfull"


def test_synthetic_queries():
    queries = synthetic_queries(n_per_category=10)
    assert len(queries) == 30
    assert {q.category for q in queries} == {"web", "code", "customized"}
    assert all(q.split == "pilot" and q.gold_ids == [q.labeled_tool_id] for q in queries)


def test_synthetic_queries_for_the_test_split_and_api_subset():
    test = synthetic_queries(n_per_category=200, split="test")
    subset = synthetic_queries(n_per_category=5, split="api_subset")
    assert len(test) == 600 and all(q.split == "test" for q in test)
    assert len({q.query_id for q in test}) == 600
    # As in the real data, the API subset's queries are test queries.
    assert {q.query_id for q in subset} <= {q.query_id for q in test}


def test_injected_gold_goes_to_the_last_queries_in_shuffled_order():
    oracle = SyntheticCondition(
        "oracle", prompt_view="d0", n_correct=20, n_parse_failures=1, n_injected=8
    )
    records = make_records(oracle, synthetic_queries(10), seed=SEED)
    injected = [r for r in records if r.gold_injected]
    retrieved = [r for r in records if not r.gold_injected]
    assert len(injected) == 8
    assert scoring.accuracy(injected) == 0  # the injected queries come after the correct ones
    assert scoring.accuracy(retrieved) == pytest.approx(20 / 22)


@pytest.mark.parametrize(
    "condition",
    [
        SyntheticCondition("oracle", prompt_view="d0", n_correct=31),  # more than 30 queries
        SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                           n_hits=5, n_correct=6),  # correct needs a hit
        SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                           n_correct=1),  # n_hits missing
        SyntheticCondition("retrieved", prompt_view="d0", index_view="d0", retriever="bm25",
                           n_hits=5, n_injected=1),  # injection is for oracle pools only
        SyntheticCondition("oracle", prompt_view="d0", n_injected=31),  # more than 30 queries
    ],
)  # fmt: skip
def test_impossible_counts_are_rejected(condition):
    with pytest.raises(ValueError):
        condition.check(n_queries=30)


def test_records_have_the_requested_counts():
    records = make_records(RETRIEVED, synthetic_queries(10), seed=SEED)
    assert len(records) == 30
    assert sum(r.correct for r in records) == 12
    assert sum(r.error is not None for r in records) == 1
    assert sum(r.parse_failure for r in records) == 2
    assert sum(scoring.retrieval_hit(r) for r in records) == 20


def test_scoring_recovers_the_known_answers():
    records = make_records(RETRIEVED, synthetic_queries(10), seed=SEED)
    assert scoring.accuracy(records) == pytest.approx(12 / 30)
    assert scoring.recall_at_k(records) == pytest.approx(20 / 30)
    assert scoring.mean_latency_s(records) == pytest.approx(LATENCY_S)


def test_same_seed_same_records():
    queries = synthetic_queries(10)
    assert make_records(ORACLE, queries, seed=SEED) == make_records(ORACLE, queries, seed=SEED)


def test_written_run_passes_the_contract_check(tmp_path):
    records = make_records(ORACLE, synthetic_queries(10), seed=SEED)
    run_dir = write_run(tmp_path, make_manifest(ORACLE, records, seed=SEED), records)
    assert (run_dir / "summary.json").is_file()
    counts = check_tree({"runs": tmp_path})
    assert counts[f"runs/{run_dir.name}/records.jsonl"] == 30


def test_write_run_refuses_to_overwrite(tmp_path):
    records = make_records(ORACLE, synthetic_queries(10), seed=SEED)
    manifest = make_manifest(ORACLE, records, seed=SEED)
    write_run(tmp_path, manifest, records)
    with pytest.raises(FileExistsError):
        write_run(tmp_path, manifest, records)


def test_default_grid_loads_as_complete_runs(tmp_path):
    paths = write_synthetic_runs(tmp_path, DEFAULT_CONDITIONS, seed=SEED)
    assert len(paths) == len(DEFAULT_CONDITIONS)
    assert len(scoring.load_complete_runs(tmp_path)) == len(DEFAULT_CONDITIONS)


def test_runs_on_the_test_split(tmp_path):
    write_synthetic_runs(tmp_path, [ORACLE], seed=SEED, n_per_category=6, split="test")
    [(manifest, records)] = scoring.load_complete_runs(tmp_path)
    assert manifest.config["run"]["split"] == "test" and manifest.run_id.startswith("test__")
    assert len(records) == 18 and all(r.split == "test" for r in records)
