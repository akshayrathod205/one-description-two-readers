"""Seam contracts: every static fixture validates, and the validators reject bad rows."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import FIXTURES
from pydantic import ValidationError

from odtr.contracts import (
    SEAMS,
    ErrorInfo,
    PoolRow,
    RankedTool,
    RunRecord,
    RunSummary,
    SplitRow,
    ViewRow,
    check_tree,
    read_jsonl,
    validate_pools,
    write_json,
    write_jsonl,
)
from odtr.manifest import verify_manifest, write_manifest

T0 = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)


def test_every_seam_has_a_static_fixture(fixture_data_root):
    counts = check_tree(
        {"data": fixture_data_root, "runs": FIXTURES / "runs", "results": FIXTURES / "results"}
    )
    covered = set()
    for seam in SEAMS:
        root = {"data": fixture_data_root, "runs": FIXTURES / "runs"}.get(
            seam.root, FIXTURES / "results"
        )
        if list(root.glob(seam.pattern)):
            covered.add((seam.id, seam.pattern))
    assert covered == {(s.id, s.pattern) for s in SEAMS}
    assert all(n > 0 for n in counts.values())


def test_fixture_manifests_verify(fixture_data_root):
    verify_manifest(fixture_data_root / "splits")
    verify_manifest(fixture_data_root / "pools" / "oracle")


def test_fixture_logs_include_an_error_record(fixture_runs_dir):
    records = [
        r for p in fixture_runs_dir.glob("*/records.jsonl") for r in read_jsonl(p, RunRecord)
    ]
    errors = [r for r in records if r.error is not None]
    assert errors and all(not r.correct for r in errors)
    assert any(r.parse_failure for r in records)
    assert any(r.correct for r in records)


def test_fixture_pools_include_gold_injection():
    pools = read_jsonl(FIXTURES / "pools" / "oracle" / "dev.jsonl", PoolRow)
    assert any(p.gold_injected for p in pools)
    assert validate_pools(pools, k=10) == len(pools)


# --- Row validators ----------------------------------------------------------------------


def test_split_row_requires_labeled_tool_in_gold():
    with pytest.raises(ValidationError):
        SplitRow(
            query_id="q",
            split="dev",
            category="web",
            text="x",
            labeled_tool_id="t1",
            gold_ids=["t2"],
            tooleq_covered=False,
        )


def test_view_row_checks_word_count():
    with pytest.raises(ValidationError):
        ViewRow(tool_id="t", name="n", text="two words", n_words=3)


def _ranked(ids):
    return [RankedTool(tool_id=t, score=1.0, rank=i) for i, t in enumerate(ids, start=1)]


def test_oracle_pool_must_contain_gold():
    with pytest.raises(ValidationError, match="gold"):
        PoolRow(
            query_id="q",
            split="dev",
            pool_type="oracle",
            source_retriever="r",
            source_index_view="d0",
            candidates=["a", "b"],
            retrieved_list=_ranked(["a", "b"]),
            gold_ids=["z"],
            gold_injected=False,
            shuffle_seed=0,
        )


def test_injected_oracle_pool_replaces_rank_k():
    ok = {
        "query_id": "q",
        "split": "dev",
        "pool_type": "oracle",
        "source_retriever": "r",
        "source_index_view": "d0",
        "candidates": ["z", "a"],
        "retrieved_list": _ranked(["a", "b"]),
        "gold_ids": ["z"],
        "gold_injected": True,
        "shuffle_seed": 0,
    }
    PoolRow(**ok)
    with pytest.raises(ValidationError):
        PoolRow(**{**ok, "candidates": ["z", "b"]})  # replaced rank 1 instead of rank k


def test_validate_pools_checks_k():
    pool = PoolRow(
        query_id="q",
        split="dev",
        pool_type="retrieved",
        source_retriever="r",
        source_index_view="d0",
        candidates=["a", "b"],
        retrieved_list=_ranked(["a", "b"]),
        gold_ids=["a"],
        gold_injected=None,
        shuffle_seed=0,
    )
    with pytest.raises(ValueError, match="expected 10"):
        validate_pools([pool], k=10)


def record(**overrides) -> dict:
    base = {
        "run_id": "r",
        "condition_id": "oracle/d0",
        "git_commit": "abc",
        "config_hash": "h",
        "timestamp": T0,
        "started_at": T0,
        "finished_at": T0 + timedelta(seconds=1),
        "query_id": "q1",
        "category": "web",
        "split": "dev",
        "selector": "mock",
        "selector_revision": "mock",
        "retriever": None,
        "index_view": None,
        "prompt_view": "d0",
        "pool_type": "oracle",
        "candidates": ["a", "b"],
        "retrieved_list": None,
        "gold_ids": ["a"],
        "gold_ranks": None,
        "gold_injected": False,
        "raw_output": "a",
        "parsed_name": "a_name",
        "parsed_tool_id": "a",
        "parse_failure": False,
        "correct": True,
        "prompt_tokens": 10,
        "completion_tokens": 1,
        "latency_s": 0.1,
    }
    return {**base, **overrides}


def test_valid_record_and_defaults():
    r = RunRecord(**record())
    assert r.trial_id == 0 and r.error is None


ERR = ErrorInfo(type="TimeoutError", message="timed out")


def test_error_record_is_valid_and_incorrect():
    r = RunRecord(
        **record(
            error=ERR,
            raw_output=None,
            parsed_name=None,
            parsed_tool_id=None,
            correct=False,
            prompt_tokens=None,
            completion_tokens=None,
            latency_s=None,
        )
    )
    assert not r.correct


@pytest.mark.parametrize(
    "bad",
    [
        record(error=ERR, raw_output=None, parsed_name=None, parsed_tool_id=None),  # correct=True
        record(correct=False),  # parsed a gold tool but marked incorrect
        record(parsed_tool_id="c"),  # not a candidate
        record(parsed_tool_id=None, parsed_name=None, correct=False),  # parse_failure not set
        record(condition_id="unified/d0/bm25"),  # does not match the fields
        record(retriever="bm25"),  # oracle with retriever
        record(gold_injected=None),  # oracle without gold_injected
        record(prompt_tokens=None),  # tokens required on success
        record(finished_at=T0 - timedelta(seconds=1)),
        record(trial_id=-1),
        record(candidates=["a", "a"]),
    ],
)
def test_invalid_records_rejected(bad):
    with pytest.raises(ValidationError):
        RunRecord(**bad)


def test_retrieved_record_checks_gold_ranks():
    fields = {
        "condition_id": "unified/d0/bm25",
        "retriever": "bm25",
        "index_view": "d0",
        "pool_type": "retrieved",
        "retrieved_list": _ranked(["b", "a"]),
        "gold_injected": None,
    }
    RunRecord(**record(**fields, gold_ranks=[2]))
    with pytest.raises(ValidationError, match="gold_ranks"):
        RunRecord(**record(**fields, gold_ranks=[1]))


def test_summary_counts_failures_and_tokens():
    ok = RunRecord(**record())
    failed = RunRecord(
        **record(
            query_id="q2",
            error=ERR,
            raw_output=None,
            parsed_name=None,
            parsed_tool_id=None,
            correct=False,
            prompt_tokens=None,
            completion_tokens=None,
            latency_s=None,
            started_at=T0 + timedelta(seconds=1),
            finished_at=T0 + timedelta(seconds=5),
        )
    )
    unparsed = RunRecord(
        **record(
            query_id="q3", parsed_name=None, parsed_tool_id=None, parse_failure=True, correct=False
        )
    )
    s = RunSummary.from_records([ok, failed, unparsed], backend="vllm 0.0 bf16")
    assert (s.n_records, s.n_failures, s.n_parse_failures) == (3, 1, 1)
    assert (s.prompt_tokens, s.completion_tokens, s.total_tokens) == (20, 2, 22)
    assert s.wall_clock_s == 5.0


def test_summary_rejects_mixed_runs():
    with pytest.raises(ValueError, match="more than one run"):
        RunSummary.from_records(
            [RunRecord(**record()), RunRecord(**record(run_id="other"))], backend="b"
        )


def test_error_record_cannot_carry_a_finish_reason():
    from odtr.contracts import ErrorInfo

    with pytest.raises(ValueError, match="finish_reason"):
        RunRecord(
            **record(
                raw_output=None,
                parsed_name=None,
                parsed_tool_id=None,
                parse_failure=False,
                correct=False,
                prompt_tokens=None,
                completion_tokens=None,
                latency_s=None,
                error=ErrorInfo(type="Timeout", message="x"),
                finish_reason="stop",
            )
        )


def test_written_files_use_lf_on_every_platform(tmp_path):
    """Seam files and manifests are hashed, so they must be byte-identical on Windows and macOS."""
    row = SplitRow(
        query_id="q1",
        split="dev",
        category="web",
        text="find the weather",
        labeled_tool_id="t1",
        gold_ids=["t1"],
        tooleq_covered=False,
    )
    write_jsonl(tmp_path / "rows.jsonl", [row, row])
    write_json(tmp_path / "row.json", row)
    write_manifest(tmp_path)
    for f in tmp_path.iterdir():
        assert b"\r" not in f.read_bytes(), f.name
