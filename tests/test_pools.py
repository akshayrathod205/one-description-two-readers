"""WS-B pools: oracle construction, freeze (Rule 2), retrieved pools after the freeze, validation."""

import json
import shutil

import pytest
from typer.testing import CliRunner

from odtr.cli import app
from odtr.config import ConfigError, load_base
from odtr.contracts import CacheRow, PoolRow, SplitRow, read_jsonl, write_jsonl
from odtr.manifest import MANIFEST_NAME, ManifestError
from odtr.pools import (
    FrozenError,
    build_pool,
    build_pools,
    injection_rates,
    shuffle_seed,
    validate_all,
    write_oracle,
)

K = 3


def _split_row(qid, gold, category="web"):
    return SplitRow(
        query_id=qid,
        split="dev",
        category=category,
        text="x",
        labeled_tool_id=gold[0],
        gold_ids=gold,
        tooleq_covered=len(gold) > 1,
    )


def _ranking(*tool_ids):
    return [
        CacheRow(query_id="q", rank=i, tool_id=t, score=10.0 - i)
        for i, t in enumerate(tool_ids, start=1)
    ]


def test_oracle_injects_labeled_gold_at_rank_k():
    q = _split_row("q1", ["g1", "g2"])
    pool = build_pool(q, _ranking("a", "b", "c", "d"), K, 1, "oracle", "r", "d0")
    assert pool.gold_injected is True
    assert set(pool.candidates) == {"a", "b", "g1"}  # rank 3 ("c") replaced by the labeled tool
    assert [t.tool_id for t in pool.retrieved_list] == ["a", "b", "c"]


def test_oracle_keeps_pool_when_an_equivalent_is_retrieved():
    q = _split_row("q1", ["g1", "g2"])
    pool = build_pool(q, _ranking("a", "g2", "c"), K, 1, "oracle", "r", "d0")
    assert pool.gold_injected is False
    assert set(pool.candidates) == {"a", "g2", "c"}


def test_retrieved_pool_never_injects():
    q = _split_row("q1", ["g1"])
    pool = build_pool(q, _ranking("a", "b", "c"), K, 1, "retrieved", "r", "dfull")
    assert pool.gold_injected is None and "g1" not in pool.candidates


def test_shuffle_is_seeded_per_query():
    q = _split_row("q1", ["g1"])
    r = _ranking(*"abcdefghij")
    p1 = build_pool(q, r, 10, 6983, "retrieved", "r", "d0")
    p2 = build_pool(q, r, 10, 6983, "retrieved", "r", "d0")
    p3 = build_pool(q, r, 10, 1, "retrieved", "r", "d0")
    assert p1.candidates == p2.candidates
    assert p1.shuffle_seed == shuffle_seed(6983, "q1") != p3.shuffle_seed
    assert p1.candidates != list("abcdefghij") or p3.candidates != list("abcdefghij")


def test_short_ranking_and_missing_query_are_errors():
    q = _split_row("q1", ["g1"])
    with pytest.raises(ValueError, match="need 3"):
        build_pool(q, _ranking("a", "b"), K, 1, "oracle", "r", "d0")
    with pytest.raises(ValueError, match="no cached ranking"):
        build_pools([q], {}, K, 1, "oracle", "r", "d0")


def test_injection_rates_per_category():
    qs = [_split_row("q1", ["g"], "web"), _split_row("q2", ["g"], "code")]
    pools = [
        build_pool(qs[0], _ranking("a", "b", "c"), K, 1, "oracle", "r", "d0"),
        build_pool(qs[1], _ranking("g", "b", "c"), K, 1, "oracle", "r", "d0"),
    ]
    rates = injection_rates(pools, {"q1": "web", "q2": "code"})
    assert list(rates) == ["all", "code", "web"]
    assert rates["all"] == {"n": 2, "injected": 1, "rate": 0.5}
    assert rates["web"]["rate"] == 1.0 and rates["code"]["rate"] == 0.0


# --- On the fixture data root --------------------------------------------------------------


def _invoke(args):
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output + repr(result.exception)
    return result.output


@pytest.fixture
def unfrozen(fixture_data_root):
    shutil.rmtree(fixture_data_root / "pools")
    return fixture_data_root


def test_build_freezes_oracle_and_matches_static_fixture(unfrozen):
    from conftest import FIXTURES

    _invoke(["pools", "build"])
    oracle = unfrozen / "pools" / "oracle"
    assert (oracle / MANIFEST_NAME).is_file()
    for split in ("dev", "test"):
        built = read_jsonl(oracle / f"{split}.jsonl", PoolRow)
        static = read_jsonl(FIXTURES / "pools" / "oracle" / f"{split}.jsonl", PoolRow)
        assert built == static
    assert "pool files valid" in _invoke(["pools", "validate"])
    assert "| dev | all |" in _invoke(["pools", "report"])


def test_build_oracle_refuses_when_frozen(fixture_data_root):
    with pytest.raises(FrozenError, match="Rule 2"):
        write_oracle(load_base(), "overlap")
    result = CliRunner().invoke(app, ["pools", "build-oracle"])
    assert result.exit_code != 0 and "Rule 2" in str(result.exception)


def test_build_retrieved_works_after_freeze(fixture_data_root):
    oracle = fixture_data_root / "pools" / "oracle"
    before = {p.name: p.read_bytes() for p in oracle.iterdir()}
    shutil.rmtree(fixture_data_root / "pools" / "retrieved")
    _invoke(["pools", "build-retrieved", "--view", "dfull"])
    assert (fixture_data_root / "pools" / "retrieved" / "overlap" / "dfull" / "dev.jsonl").exists()
    assert not (fixture_data_root / "pools" / "retrieved" / "overlap" / "d0").exists()
    assert {p.name: p.read_bytes() for p in oracle.iterdir()} == before


def test_dec3_retriever_is_never_replaced_on_real_data(unfrozen):
    from odtr.pools import _oracle_retriever

    # Real data (a non-fixture cache exists) but no cache for the DEC-3 retriever: refuse.
    shutil.copytree(unfrozen / "cache" / "overlap", unfrozen / "cache" / "bm25")
    base = load_base()
    assert base["retrieval"]["oracle_retriever"] == "qwen3-emb"
    with pytest.raises(FileNotFoundError, match="DEC-3 retriever 'qwen3-emb'"):
        _oracle_retriever(None, base)
    base["retrieval"]["oracle_retriever"] = None
    with pytest.raises(ConfigError, match="DEC-3"):
        _oracle_retriever(None, base)
    # Once the DEC-3 cache exists it is used; an explicit option always wins.
    shutil.copytree(unfrozen / "cache" / "overlap", unfrozen / "cache" / "qwen3-emb")
    assert _oracle_retriever(None, load_base()) == "qwen3-emb"
    _invoke(["pools", "build-oracle", "--oracle-retriever", "bm25"])
    rows = read_jsonl(unfrozen / "pools" / "oracle" / "dev.jsonl", PoolRow)
    assert {r.source_retriever for r in rows} == {"bm25"}


def test_dev_only_build(unfrozen):
    _invoke(["pools", "build", "--split", "dev"])
    pools = unfrozen / "pools"
    assert (pools / "oracle" / "dev.jsonl").is_file()
    assert not (pools / "oracle" / "test.jsonl").exists()
    assert not list(pools.glob("retrieved/*/*/test.jsonl"))
    assert "pool files valid" in _invoke(["pools", "validate"])
    assert "| dev | all |" in _invoke(["pools", "report"])


def test_unknown_split_refused(unfrozen):
    result = CliRunner().invoke(app, ["pools", "build", "--split", "api_subset"])
    assert result.exit_code != 0


# --- FP3 pilot -------------------------------------------------------------------------------


def _write_pilot(root, ids):
    (root / "splits" / "pilot.jsonl").write_text(
        "".join(json.dumps({"query_id": q, "split": "pilot"}) + "\n" for q in ids)
    )


def test_pilot_tools_cover_every_pool_and_injected_gold(fixture_data_root, tmp_path):
    _write_pilot(fixture_data_root, ["q10"])  # q10 is gold-injected in the oracle dev pool
    out = tmp_path / "pilot_tools.json"
    _invoke(["pools", "pilot-tools", "--out", out])
    result = json.loads(out.read_text())
    expected = {"t20"}  # q10's labeled gold tool
    for path in fixture_data_root.glob("pools/**/dev.jsonl"):
        expected |= {
            t for r in read_jsonl(path, PoolRow) if r.query_id == "q10" for t in r.candidates
        }
    assert set(result["tool_ids"]) == expected and "t20" in result["tool_ids"]
    assert result["n_pilot_queries"] == 1 and result["oracle_included"] is True
    assert result["pilot_source"] == "splits/pilot.jsonl"
    assert result["tool_ids"] == sorted(result["tool_ids"])


def test_pilot_tools_rejects_non_dev_queries(fixture_data_root):
    from odtr.pools import pilot_query_ids

    test_qid = read_jsonl(fixture_data_root / "splits" / "test.jsonl", SplitRow)[0].query_id
    _write_pilot(fixture_data_root, [test_qid])
    with pytest.raises(ValueError, match="subset of dev"):
        pilot_query_ids(load_base())


def test_pilot_ids_fall_back_to_select_pilot_until_the_file_exists(fixture_data_root, monkeypatch):
    from odtr import pools

    monkeypatch.setattr(pools, "PILOT_PER_CATEGORY", 1)  # the fixture has 2 dev queries each
    ids, source = pools.pilot_query_ids(load_base())
    assert ids == ["q05", "q10", "q02"]  # first dev query of each category, dev's order
    assert source.startswith("odtr.data.select_pilot")
    _write_pilot(fixture_data_root, ["q10"])
    assert pools.pilot_query_ids(load_base()) == (["q10"], "splits/pilot.jsonl")


def test_export_copies_dev_pools_and_frozen_oracle(unfrozen, tmp_path):
    _invoke(["pools", "build", "--split", "dev"])
    dest = tmp_path / "results" / "pilot" / "data" / "pools"
    _invoke(["pools", "export", "--dest", dest])
    assert (dest / "oracle" / MANIFEST_NAME).is_file()
    assert {p.name for p in dest.glob("retrieved/*/*/*.jsonl")} == {"dev.jsonl"}
    assert "pool files valid" in _invoke(["pools", "validate", "--pools-dir", dest])
    _invoke(["pools", "export", "--dest", dest])  # same freeze again: fine


def test_export_retrieved_pools_before_the_oracle_exists(unfrozen, tmp_path):
    _invoke(["pools", "build-retrieved", "--split", "dev"])
    dest = tmp_path / "pools"
    out = _invoke(["pools", "export", "--dest", dest])
    assert "retrieved pools only" in out
    assert not (dest / "oracle").exists()
    assert {p.name for p in dest.glob("retrieved/*/*/*.jsonl")} == {"dev.jsonl"}
    _invoke(["pools", "build-oracle", "--split", "dev"])  # later: the oracle joins the export
    _invoke(["pools", "export", "--dest", dest])
    assert (dest / "oracle" / MANIFEST_NAME).is_file()


def test_export_never_overwrites_a_different_freeze(unfrozen, tmp_path):
    _invoke(["pools", "build", "--split", "dev"])
    dest = tmp_path / "pools"
    _invoke(["pools", "export", "--dest", dest])
    m = json.loads((dest / "oracle" / MANIFEST_NAME).read_text())
    m["digest"] = "0" * 64
    (dest / "oracle" / MANIFEST_NAME).write_text(json.dumps(m))
    with pytest.raises(FrozenError, match="different frozen oracle"):
        from odtr.pools import export_pools

        export_pools(load_base(), dest, ["dev"])


def test_validate_detects_pool_that_disagrees_with_cache(fixture_data_root):
    path = fixture_data_root / "pools" / "retrieved" / "overlap" / "d0" / "dev.jsonl"
    rows = read_jsonl(path, PoolRow)
    first = rows[0]
    swapped = list(reversed(first.retrieved_list))
    rows[0] = first.model_copy(
        update={
            "retrieved_list": [t.model_copy(update={"rank": i + 1}) for i, t in enumerate(swapped)]
        }
    )
    write_jsonl(path, rows)
    with pytest.raises(ValueError, match="does not match"):
        validate_all(load_base())


def test_validate_detects_tampered_oracle(fixture_data_root):
    path = fixture_data_root / "pools" / "oracle" / "dev.jsonl"
    path.write_text("".join(reversed(path.read_text().splitlines(keepends=True))))
    with pytest.raises(ManifestError):
        validate_all(load_base())
