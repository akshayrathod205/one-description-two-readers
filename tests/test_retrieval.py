"""WS-B retrieval: metrics on hand-computed examples, the S-4 cache, and the retrievers."""

import json
import math
import os
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from odtr.cli import app
from odtr.config import ConfigError, load_base
from odtr.contracts import CacheRow, QueryRow, ToolEqRow, ViewRow, read_parquet
from odtr.retrieval import (
    dense_rank,
    gold_sets,
    hit_at_k,
    ndcg_at_k,
    per_query_metrics,
    recall_at_k,
    reciprocal_rank,
    retriever_settings,
    summarize,
    to_cache_rows,
    validate_cache,
)

RANKED = ["a", "b", "c", "d", "e"]
L3, L6 = math.log2(3), math.log2(6)


# --- Metrics, computed by hand ------------------------------------------------------------


@pytest.mark.parametrize(
    ("relevant", "k", "recall", "rr", "ndcg"),
    [
        ({"a"}, 10, 1.0, 1.0, 1.0),
        ({"c"}, 10, 1.0, 1 / 3, 1 / 2),  # DCG 1/log2(4) = 0.5, IDCG 1
        ({"b", "e"}, 10, 1.0, 1 / 2, (1 / L3 + 1 / L6) / (1 + 1 / L3)),  # 0.624051
        ({"b", "z"}, 3, 0.5, 1 / 2, (1 / L3) / (1 + 1 / L3)),  # 0.386853
        ({"c"}, 2, 0.0, 0.0, 0.0),  # gold just below the cutoff
        ({"z"}, 10, 0.0, 0.0, 0.0),  # gold never retrieved
    ],
)
def test_metrics_hand_computed(relevant, k, recall, rr, ndcg):
    assert recall_at_k(RANKED, relevant, k) == pytest.approx(recall)
    assert reciprocal_rank(RANKED, relevant, k) == pytest.approx(rr)
    assert ndcg_at_k(RANKED, relevant, k) == pytest.approx(ndcg)
    assert hit_at_k(RANKED, relevant, k) == float(recall > 0)


def test_ndcg_hand_computed_values():
    assert ndcg_at_k(RANKED, {"b", "e"}, 10) == pytest.approx(0.624051, abs=1e-6)
    assert ndcg_at_k(RANKED, {"b", "z"}, 3) == pytest.approx(0.386853, abs=1e-6)


def test_empty_relevant_set_is_an_error():
    with pytest.raises(ValueError):
        recall_at_k(RANKED, set(), 10)


def test_gold_sets_modes():
    queries = [QueryRow(query_id="q1", text="x", category="web", gold_tool_ids=["t1"])]
    tooleq = [ToolEqRow(query_id="q1", equivalent_tool_ids=["t2"])]
    assert gold_sets(queries, tooleq, "toolret") == {"q1": {"t1"}}
    assert gold_sets(queries, tooleq, "gq") == {"q1": {"t1", "t2"}}
    with pytest.raises(ValueError):
        gold_sets(queries, tooleq, "other")


def test_equivalents_make_recall_differ_from_hit():
    # G(q) = {labeled, equivalent}: one of two in the top k -> recall 0.5, hit 1.
    pq = per_query_metrics({"q1": RANKED}, {"q1": {"a", "z"}}, 10)["q1"]
    assert pq["recall@10"] == 0.5 and pq["hit@10"] == 1.0


def test_summarize_is_a_micro_average_per_category():
    per_query = per_query_metrics(
        {"q1": RANKED, "q2": RANKED, "q3": RANKED}, {"q1": {"a"}, "q2": {"c"}, "q3": {"z"}}, 10
    )
    s = summarize(per_query, {"q1": "web", "q2": "web", "q3": "code"})
    assert s["all"]["n"] == 3
    assert s["all"]["mrr@10"] == pytest.approx((1 + 1 / 3 + 0) / 3)
    assert s["web"]["mrr@10"] == pytest.approx((1 + 1 / 3) / 2)
    assert s["code"]["recall@10"] == 0.0
    # Tool-REX's "Avg.": unweighted mean of the category means.
    assert s["macro_categories"]["mrr@10"] == pytest.approx(((1 + 1 / 3) / 2 + 0) / 2)


def test_missing_ranking_is_an_error():
    with pytest.raises(ValueError, match="no ranking"):
        per_query_metrics({}, {"q1": {"a"}}, 10)


# --- Cache validation ---------------------------------------------------------------------


def test_validate_cache_accepts_a_good_ranking():
    rows = to_cache_rows({"q1": [("a", 3.0), ("b", 2.0), ("c", 2.0)]})
    assert [r.rank for r in rows] == [1, 2, 3]
    assert validate_cache(rows, top_n=3, tool_ids={"a", "b", "c", "d"}) == 1


@pytest.mark.parametrize(
    ("hits", "match"),
    [
        ([("a", 1.0), ("b", 2.0)], "scores increase"),
        ([("a", 2.0), ("a", 1.0)], "duplicate"),
        ([("a", 2.0)], "expected 2"),
        ([("a", 2.0), ("x", 1.0)], "not in the catalog"),
    ],
)
def test_validate_cache_rejects(hits, match):
    with pytest.raises(ValueError, match=match):
        validate_cache(to_cache_rows({"q1": hits}), top_n=2, tool_ids={"a", "b", "c"})


def test_validate_cache_rejects_rank_gaps():
    rows = [
        CacheRow(query_id="q1", rank=1, tool_id="a", score=1.0),
        CacheRow(query_id="q1", rank=3, tool_id="b", score=0.5),
    ]
    with pytest.raises(ValueError, match="1..n"):
        validate_cache(rows, top_n=2)


# --- Dense retrieval with a fake encoder (FAISS only, no model download) -------------------

VOCAB = ["weather", "news", "code", "translate"]


def _fake_encoder(calls):
    def encode(texts, is_query):
        calls.append(("query" if is_query else "doc", len(texts)))
        # Unnormalized bag of words, +0.1 so no vector is zero.
        return [[t.lower().count(w) * 2.0 + 0.1 for w in VOCAB] for t in texts]

    return encode


def _docs():
    texts = {
        "t1": "weather forecast weather",
        "t2": "news headlines",
        "t3": "run code",
        "t4": "translate text",
    }
    return [
        ViewRow(tool_id=k, name=f"n_{k}", text=v, n_words=len(v.split())) for k, v in texts.items()
    ]


def test_dense_rank_orders_by_cosine_and_caches_doc_embeddings(tmp_path):
    pytest.importorskip("faiss")
    queries = [
        QueryRow(query_id="q1", text="weather tomorrow", category="web", gold_tool_ids=["t1"]),
        QueryRow(query_id="q2", text="translate this", category="customized", gold_tool_ids=["t4"]),
    ]
    calls = []
    cache = tmp_path / "doc_embeddings.npy"
    res = dense_rank(queries, _docs(), 3, _fake_encoder(calls), cache)
    assert res["q1"][0][0] == "t1"
    assert res["q2"][0][0] == "t4"
    assert all(len(v) == 3 for v in res.values())
    assert all(s <= 1.0 + 1e-6 for v in res.values() for _, s in v)  # cosine after L2 norm
    scores = [s for _, s in res["q1"]]
    assert scores == sorted(scores, reverse=True)
    assert cache.is_file() and ("doc", 4) in calls

    calls.clear()
    again = dense_rank(queries, _docs(), 3, _fake_encoder(calls), cache)
    assert calls == [("query", 2)]  # documents were not re-embedded
    assert again == res


def test_dense_rank_rejects_cache_of_wrong_size(tmp_path):
    pytest.importorskip("faiss")
    np = pytest.importorskip("numpy")
    cache = tmp_path / "doc_embeddings.npy"
    np.save(cache, np.ones((2, 4), dtype="float32"))
    q = [QueryRow(query_id="q1", text="news", category="web", gold_tool_ids=["t2"])]
    with pytest.raises(ValueError, match="embeddings for 4 tools"):
        dense_rank(q, _docs(), 3, _fake_encoder([]), cache)


_DENSE_NO_JAVA_PROBE = """
import sys
import numpy as np
import odtr.cli, odtr.pools
from odtr.config import load_base
from odtr.contracts import QueryRow, ViewRow
from odtr.retrieval import dense_rank, retriever_settings
assert retriever_settings("qwen3-emb", load_base())["type"] == "dense"
docs = [ViewRow(tool_id=t, name=t, text=t, n_words=1) for t in ("t1", "t2")]
q = [QueryRow(query_id="q1", text="x", category="web", gold_tool_ids=["t1"])]
enc = lambda texts, is_query: np.eye(2, dtype="float32")[: len(texts)]
dense_rank(q, docs, 2, enc, __import__("pathlib").Path(sys.argv[1]) / "e.npy")
print(sorted(m for m in sys.modules if m.startswith(("pyserini", "jnius", "jpype", "scyjava"))))
"""


def test_dense_path_never_loads_java(tmp_path):
    """The Qwen3 step runs on machines without a JDK (NCSA Delta): nothing on the dense path
    may import Pyserini or a Java bridge. Checked in a fresh process with JAVA_HOME unset."""
    pytest.importorskip("faiss")
    env = {k: v for k, v in os.environ.items() if k != "JAVA_HOME"}
    out = subprocess.run(
        [sys.executable, "-c", _DENSE_NO_JAVA_PROBE, str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout
    assert out.strip().splitlines()[-1] == "[]"


# --- Config guards (DEC-4) ----------------------------------------------------------------


def test_dense_retriever_refuses_without_dec4():
    base = load_base()
    base["retrieval"]["retrievers"]["qwen3-emb"]["query_instruction"] = None
    with pytest.raises(ConfigError, match="DEC-4"):
        retriever_settings("qwen3-emb", base)


def test_empty_instruction_means_none_and_is_allowed():
    base = load_base()
    base["retrieval"]["retrievers"]["qwen3-emb"]["query_instruction"] = ""
    assert retriever_settings("qwen3-emb", base)["query_instruction"] == ""


def test_unknown_retriever_refused():
    with pytest.raises(ConfigError, match="unknown retriever"):
        retriever_settings("nope", load_base())


# --- BM25 (only where Pyserini and a JDK 21 are available) --------------------------------


def _pyserini_works() -> bool:
    """Checked in a subprocess: on macOS the JVM and FAISS cannot share a process (whichever
    starts second crashes it), so BM25 and dense retrieval always run separately."""
    probe = "from pyserini.search.lucene import LuceneSearcher"
    return (
        subprocess.run([sys.executable, "-c", probe], check=False, capture_output=True).returncode
        == 0
    )


_BM25_PROBE = """
import json, sys
from pathlib import Path
from odtr.contracts import QueryRow, ViewRow
from odtr.retrieval import bm25_rank
docs = [ViewRow(tool_id=k, name="n_" + k, text=v, n_words=len(v.split()))
        for k, v in json.loads(sys.argv[2]).items()]
q = [QueryRow(query_id="q1", text="weather forecast", category="web", gold_tool_ids=["t1"])]
print(json.dumps(bm25_rank(q, docs, 4, Path(sys.argv[1]))["q1"]))
"""


@pytest.mark.skipif(not _pyserini_works(), reason="needs odtr[retrieval] and a JDK 21")
def test_bm25_ranks_the_matching_tool_first_and_fills_zero_scores(tmp_path):
    texts = json.dumps({d.tool_id: d.text for d in _docs()})
    out = subprocess.run(
        [sys.executable, "-c", _BM25_PROBE, str(tmp_path), texts],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    ranking = json.loads(out.strip().splitlines()[-1])
    assert ranking[0][0] == "t1" and ranking[0][1] > 0
    assert [t for t, _ in ranking[1:]] == ["t2", "t3", "t4"]  # no term match: score 0, by id
    assert all(score == 0 for _, score in ranking[1:])
    assert (tmp_path / "index").is_dir()


# --- CLI on the fixture data root ---------------------------------------------------------


def _invoke(args):
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output + repr(result.exception)
    return result.output


def test_cli_build_writes_valid_cache_for_requested_views(fixture_data_root):
    _invoke(["retrieval", "build", "--view", "d0", "--view", "d0_tags"])
    path = fixture_data_root / "cache" / "overlap" / "d0_tags.parquet"
    rows = read_parquet(path, CacheRow)
    tool_ids = {
        d.tool_id for d in read_parquet(fixture_data_root / "views" / "d0.parquet", ViewRow)
    }
    assert validate_cache(rows, top_n=100, tool_ids=tool_ids) == 10  # every fixture query
    assert sum(r.query_id == "q01" for r in rows) == len(tool_ids)  # catalog (20) < top_n


def test_cli_build_refuses_d0_pad(fixture_data_root):
    result = CliRunner().invoke(app, ["retrieval", "build", "--view", "d0_pad"])
    assert result.exit_code != 0


def test_cli_evaluate(fixture_data_root, tmp_path):
    out = tmp_path / "eval.json"
    _invoke(["retrieval", "evaluate", "--retriever", "overlap", "--gold", "toolret", "--out", out])
    result = json.loads(out.read_text())
    assert result["metrics"]["all"]["n"] == 10
    assert set(result["metrics"]) == {"all", "code", "customized", "web", "macro_categories"}
    assert 0 <= result["metrics"]["all"]["ndcg@10"] <= 1

    excluded = json.loads(
        _invoke(["retrieval", "evaluate", "--retriever", "overlap", "--exclude-split", "dev"])
    )
    assert excluded["metrics"]["all"]["n"] == 10 - 6  # 2 dev queries per category


# --- Long-document batching and BM25 zero-score tail ---------------------------------------


def test_token_budget_batches_cap_padded_tokens_and_cover_every_text():
    from odtr.retrieval import token_budget_batches

    lengths = [10, 500, 30, 500, 20, 1000]
    batches = token_budget_batches(lengths, max_batch=3, max_tokens=1000)
    assert sorted(i for b in batches for i in b) == list(range(6))
    for b in batches:
        assert len(b) <= 3
        assert len(b) == 1 or len(b) * max(lengths[i] for i in b) <= 1000
    assert batches[0] == [5]  # longest first, alone
    assert batches[1] == [1, 3]


def test_fill_zero_scores_completes_short_bm25_rankings():
    from odtr.retrieval import fill_zero_scores

    ranking = [("t3", 2.5)]
    full = fill_zero_scores(ranking, ["t1", "t2", "t3", "t4"], 3)
    assert full == [("t3", 2.5), ("t1", 0.0), ("t2", 0.0)]
    assert fill_zero_scores([], ["t1", "t2"], 5) == [("t1", 0.0), ("t2", 0.0)]
    assert fill_zero_scores(ranking, ["t1", "t3"], 1) == ranking
