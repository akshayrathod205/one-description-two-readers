"""Tests for odtr.analysis.scoring on the static fixture runs (tests/fixtures/runs/).

Expected values were counted by hand from the fixture records. Every fixture run has the
same 6 dev queries; q03 is an error record and q06 a parse failure in every run.
"""

from __future__ import annotations

import statistics

import pytest

from odtr.analysis.scoring import (
    accuracy,
    accuracy_by_category,
    block_of,
    correctness_by_query,
    hit_accuracy,
    hits_by_query,
    load_runs,
    mean_latency_s,
    mean_reciprocal_rank,
    mean_tokens,
    pilot_scores,
    recall_at_k,
    reparse,
    retrieval_hit,
    wall_clock_s,
)
from odtr.analysis.synthetic import SyntheticCondition, make_records, synthetic_queries
from odtr.contracts import RunSummary, read_json


@pytest.fixture
def runs(fixture_runs_dir):
    """{condition_id: (manifest, records, run_dir)} for the five fixture runs."""
    return {
        m.condition_id: (m, records, fixture_runs_dir / m.run_id)
        for m, records in load_runs(fixture_runs_dir)
    }


@pytest.mark.parametrize(
    ("condition_id", "block"),
    [
        ("unified/dfull/bm25", "unified"),
        ("oracle/d0_pad", "oracle"),
        ("split/d0+dcon/qwen3-emb", "split"),
    ],
)
def test_block_of(condition_id, block):
    assert block_of(condition_id) == block


def test_block_of_rejects_unknown_prefix():
    with pytest.raises(ValueError):
        block_of("mystery/d0")


def test_accuracy_counts_errors_and_parse_failures_as_wrong(runs):
    _, records, _ = runs["unified/d0/overlap"]
    assert accuracy(records) == pytest.approx(2 / 6)  # q05 and q09 correct; n stays 6


def test_retrieval_hit_is_none_for_oracle_records(runs):
    _, records, _ = runs["oracle/d0"]
    assert all(retrieval_hit(r) is None for r in records)


def test_error_record_still_has_a_retrieval_hit(runs):
    _, records, _ = runs["unified/d0/overlap"]
    q03 = next(r for r in records if r.query_id == "q03")
    assert q03.error is not None
    assert retrieval_hit(q03) is True  # gold at rank 4; retrieval happened before the call


def test_recall_at_k(runs):
    _, records, _ = runs["unified/d0/overlap"]
    assert recall_at_k(records) == pytest.approx(5 / 6)  # only q10 misses
    _, oracle, _ = runs["oracle/d0"]
    assert recall_at_k(oracle) is None


def test_mean_reciprocal_rank(runs):
    _, records, _ = runs["unified/d0/overlap"]
    # gold ranks: q05 1, q06 1, q10 miss, q09 1, q02 3, q03 4
    assert mean_reciprocal_rank(records) == pytest.approx((1 + 1 + 0 + 1 + 1 / 3 + 1 / 4) / 6)


def test_hit_accuracy(runs):
    _, records, _ = runs["unified/d0/overlap"]
    assert hit_accuracy(records) == pytest.approx(2 / 5)  # 5 hits, of which q05, q09 correct
    # Acc_ret = Recall@10 * A_hit, the identity the decomposition relies on.
    assert accuracy(records) == pytest.approx(recall_at_k(records) * hit_accuracy(records))


def test_means_skip_error_records(runs):
    _, records, _ = runs["oracle/d0"]
    returned = [r for r in records if r.error is None]
    assert len(returned) == 5
    assert mean_latency_s(records) == pytest.approx(statistics.mean(r.latency_s for r in returned))
    expected_prompt = statistics.mean(r.prompt_tokens for r in returned)
    assert mean_tokens(records, "prompt_tokens") == pytest.approx(expected_prompt)


def test_wall_clock_matches_the_run_summary(runs):
    _, records, run_dir = runs["oracle/d0"]
    summary = read_json(run_dir / "summary.json", RunSummary)
    assert wall_clock_s(records) == pytest.approx(summary.wall_clock_s)


def test_accuracy_by_category(runs):
    _, records, _ = runs["oracle/d0"]
    assert accuracy_by_category(records) == {
        "code": pytest.approx(0.5),
        "customized": pytest.approx(0.5),
        "web": pytest.approx(0.0),
    }


def test_correctness_by_query(runs):
    _, records, _ = runs["oracle/d0"]
    assert correctness_by_query(records) == {
        "q02": False,
        "q03": False,
        "q05": True,
        "q06": False,
        "q09": True,
        "q10": False,
    }


def test_correctness_by_query_rejects_duplicates(runs):
    _, records, _ = runs["oracle/d0"]
    with pytest.raises(ValueError):
        correctness_by_query([*records, records[0]])


def test_hits_by_query(runs):
    _, records, _ = runs["unified/d0/overlap"]
    hits = hits_by_query(records)
    assert hits["q10"] is False and sum(hits.values()) == 5
    _, oracle, _ = runs["oracle/d0"]
    with pytest.raises(ValueError):
        hits_by_query(oracle)


def test_pilot_scores_metrics(runs):
    manifest, records, _ = runs["unified/d0/overlap"]
    rows = {r.metric: r for r in pilot_scores(manifest, records)}
    assert {r.table for r in rows.values()} == {"pilot"}
    assert rows["n_records"].value == 6
    assert rows["n_errors"].value == 1
    assert rows["n_parse_failures"].value == 1
    assert rows["acc_ret"].value == pytest.approx(2 / 6)
    assert rows["recall_at_10"].value == pytest.approx(5 / 6)

    oracle_manifest, oracle, _ = runs["oracle/d0"]
    oracle_metrics = {r.metric for r in pilot_scores(oracle_manifest, oracle)}
    assert "acc_orc" in oracle_metrics and "recall_at_10" not in oracle_metrics


# --- Re-parsing runs logged before a parser fix --------------------------------------------------

ORACLE = SyntheticCondition("oracle", prompt_view="d0", n_correct=3, n_parse_failures=2)


def synthetic_oracle():
    """6 records; synthetic tool names equal their IDs, so `names` below is the identity."""
    records = make_records(ORACLE, synthetic_queries(2), seed=1)
    names = {t: t for r in records for t in r.candidates}
    return records, names


def test_reparse_changes_nothing_when_the_parser_agrees():
    records, names = synthetic_oracle()
    assert reparse(records, names) == records  # no answer that already parsed changes


def test_reparse_turns_a_failure_into_an_answer():
    records, names = synthetic_oracle()
    i = next(i for i, r in enumerate(records) if r.parse_failure)
    gold = records[i].gold_ids[0]
    # The model answered the bare name of a candidate whose full name has a signature and a
    # return type: the current parser (DEC-9) matches it, the old one did not.
    records[i] = records[i].model_copy(update={"raw_output": "solve"})
    names[gold] = "solve(x: int) -> int"
    fixed = reparse(records, names)[i]
    assert (fixed.parse_failure, fixed.parsed_tool_id, fixed.correct) == (False, gold, True)
    assert fixed.parsed_name == "solve(x: int) -> int"


def test_reparse_uses_the_card_suffixes_for_shared_names():
    records, names = synthetic_oracle()
    i = next(i for i, r in enumerate(records) if r.parse_failure)
    first, second = records[i].candidates[:2]  # pool order
    names[first] = names[second] = "lookup"
    bare = reparse([records[i].model_copy(update={"raw_output": "lookup"})], names)[0]
    assert bare.parse_failure  # a bare shared name chooses nothing
    suffixed = reparse([records[i].model_copy(update={"raw_output": "lookup [2]"})], names)[0]
    assert suffixed.parsed_tool_id == second


def test_reparse_needs_every_candidate_name():
    records, names = synthetic_oracle()
    del names[records[0].candidates[0]]
    with pytest.raises(KeyError):
        reparse(records, names)
