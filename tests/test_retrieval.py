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
    assert set(result["metrics"]) == {
        "all",
        "code",
        "customized",
        "web",
        "macro_categories",
        "tasks/code",
        "tasks/customized",
        "tasks/web",
        "macro_tasks",
    }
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


# --- E-B1: Tool-REX's aggregation, bm25s, per-query instructions (docs/replication.md) -------


def test_query_task_from_toolret_ids():
    from odtr.retrieval import query_task

    assert query_task("toolbench_sam_query_121") == "toolbench_sam"
    assert query_task("craft_Vqa_query_52") == "craft_Vqa"
    assert query_task("q01") == "q01"  # fixtures: each query is its own task


def test_summarize_macro_tasks_is_mean_of_task_means_per_category():
    # web: task A has 3 queries (hits 1, 1, 0), task B has 1 query (hit 0).
    # Micro web recall = 2/4 = 0.5; per-task = mean(2/3, 0) = 1/3.
    # code: one task, one query, hit 1. macro_tasks = mean(1/3, 1) = 2/3.
    rankings = {q: ["a"] for q in ("A_query_1", "A_query_2", "A_query_3", "B_query_1", "C_query_1")}
    gold = {
        "A_query_1": {"a"},
        "A_query_2": {"a"},
        "A_query_3": {"z"},
        "B_query_1": {"z"},
        "C_query_1": {"a"},
    }
    cats = {q: "web" for q in gold} | {"C_query_1": "code"}
    s = summarize(per_query_metrics(rankings, gold, 10), cats)
    assert s["web"]["recall@10"] == pytest.approx(0.5)
    assert s["tasks/web"]["recall@10"] == pytest.approx(1 / 3)
    assert s["tasks/web"]["n_tasks"] == 2 and s["tasks/code"]["n_tasks"] == 1
    assert s["macro_tasks"]["recall@10"] == pytest.approx((1 / 3 + 1) / 2)
    assert s["macro_tasks"]["n_tasks"] == 3 and s["macro_tasks"]["n"] == 5


def test_bm25s_ranks_like_tool_rex_and_drops_stopwords():
    pytest.importorskip("bm25s")
    from odtr.retrieval import bm25s_rank

    settings = {"k1": 1.5, "b": 0.75, "method": "lucene", "stopwords": "en"}
    queries = [
        QueryRow(query_id="q1", text="the weather forecast", category="web", gold_tool_ids=["t1"]),
        QueryRow(query_id="q2", text="the and of", category="web", gold_tool_ids=["t2"]),
    ]
    res = bm25s_rank(queries, _docs(), 4, settings)
    assert res["q1"][0][0] == "t1" and res["q1"][0][1] > 0
    assert sorted(t for t, _ in res["q1"]) == ["t1", "t2", "t3", "t4"]  # full top_n
    scores = [s for _, s in res["q1"]]
    assert scores == sorted(scores, reverse=True)
    assert all(s == 0 for _, s in res["q2"])  # only stopwords: no match, no crash
    rows = to_cache_rows(res)
    assert validate_cache(rows, top_n=4, tool_ids={d.tool_id for d in _docs()}) == 2


def test_toolret_instruction_templates():
    from odtr.retrieval import with_toolret_instructions

    q = [QueryRow(query_id="q1", text="find a hotel", category="web", gold_tool_ids=["t1"])]
    inst = {"q1": "Retrieve booking tools"}
    dense = with_toolret_instructions(q, inst, "Instruct: {instruction}\nQuery:{query}")
    assert dense[0].text == "Instruct: Retrieve booking tools\nQuery:find a hotel"
    assert with_toolret_instructions(q, inst, "{instruction} {query}")[0].text == (
        "Retrieve booking tools find a hotel"
    )
    assert q[0].text == "find a hotel"  # input untouched
    with pytest.raises(ValueError, match="no ToolRet instruction"):
        with_toolret_instructions(q, {}, "{instruction} {query}")


def test_load_toolret_instructions_reads_raw_query_files(fixture_data_root):
    import pyarrow as pa
    import pyarrow.parquet as pq

    from odtr.retrieval import load_toolret_instructions

    with pytest.raises(FileNotFoundError, match="raw ToolRet"):
        load_toolret_instructions(load_base())
    task = fixture_data_root / "raw" / "toolret" / "queries" / "apibank"
    task.mkdir(parents=True)
    table = pa.table({"id": ["q01", "q02"], "query": ["a", "b"], "instruction": [" Do X ", None]})
    pq.write_table(table, task / "queries-00000-of-00001.parquet")
    assert load_toolret_instructions(load_base()) == {"q01": "Do X", "q02": ""}


def test_toolret_instruction_only_on_replication_only_retrievers():
    base = load_base()
    retrievers = base["retrieval"]["retrievers"]
    retrievers["qwen3-emb"]["toolret_instruction"] = "{instruction} {query}"
    with pytest.raises(ConfigError, match="replication_only"):
        retriever_settings("qwen3-emb", base)
    retrievers["qwen3-emb-inst"]["query_instruction"] = "Instruct: x\nQuery:"
    with pytest.raises(ConfigError, match="query_instruction"):
        retriever_settings("qwen3-emb-inst", base)


def test_committed_retriever_settings():
    """DEC-4 is set for every dense retriever; the E-B1 retrievers are replication-only and
    match Tool-REX's settings (docs/replication.md §3)."""
    from odtr.retrieval import is_replication_only

    base = load_base()
    qwen3 = retriever_settings("qwen3-emb", base)
    tool_embed = retriever_settings("tool-embed", base)
    assert tool_embed["query_instruction"] == qwen3["query_instruction"]
    assert tool_embed["max_seq_length"] == qwen3["max_seq_length"] == 8192
    for name in ("bm25", "qwen3-emb", "tool-embed"):
        assert not is_replication_only(name, base)
    for name in ("bm25s", "bm25s-inst", "qwen3-emb-inst", "tool-embed-inst"):
        assert is_replication_only(name, base)
    bm25s = retriever_settings("bm25s", base)
    assert (bm25s["k1"], bm25s["b"], bm25s["method"]) == (1.5, 0.75, "lucene")
    assert "toolret_instruction" not in bm25s
    inst = retriever_settings("qwen3-emb-inst", base)
    assert inst["toolret_instruction"] == "Instruct: {instruction}\nQuery:{query}"
    assert inst["doc_embeddings_from"] == "qwen3-emb"
    tool_inst = retriever_settings("tool-embed-inst", base)
    assert tool_inst["toolret_instruction"] == inst["toolret_instruction"]
    assert tool_inst["doc_embeddings_from"] == "tool-embed"
    assert tool_inst["embedder"] == tool_embed["embedder"]


def test_query_variant_reuses_document_embeddings(fixture_data_root, monkeypatch):
    """`doc_embeddings_from`: the instruction variant encodes only the queries, with the
    template applied, and ranks against the other retriever's document embeddings."""
    pytest.importorskip("faiss")
    from odtr import retrieval

    calls = []

    def fake_encoder(settings, model):
        def encode(texts, is_query):
            calls.append(("query" if is_query else "doc", texts[0]))
            return [[t.lower().count(w) * 2.0 + 0.1 for w in VOCAB] for t in texts]

        return encode

    monkeypatch.setattr(retrieval, "sentence_transformer_encoder", fake_encoder)
    queries = read_parquet(fixture_data_root / "processed" / "queries.parquet", QueryRow)
    monkeypatch.setattr(
        retrieval,
        "load_toolret_instructions",
        lambda base: {q.query_id: "weather" for q in queries},
    )
    docs = read_parquet(fixture_data_root / "views" / "d0.parquet", ViewRow)
    base = load_base()
    base["retrieval"]["top_n"] = 5
    retrieval.retrieve("qwen3-emb", "d0", queries, docs, base)
    assert (fixture_data_root / "indexes" / "qwen3-emb" / "d0" / "doc_embeddings.npy").is_file()
    calls.clear()
    retrieval.retrieve("qwen3-emb-inst", "d0", queries, docs, base)
    assert [kind for kind, _ in calls] == ["query"]  # documents were not re-encoded
    assert calls[0][1].startswith("Instruct: weather\nQuery:")
    assert not (
        fixture_data_root / "indexes" / "qwen3-emb-inst" / "d0" / "doc_embeddings.npy"
    ).exists()

    base["retrieval"]["retrievers"]["qwen3-emb-inst"]["max_seq_length"] = 512
    with pytest.raises(ConfigError, match="same max_seq_length"):
        retrieval.retrieve("qwen3-emb-inst", "d0", queries, docs, base)


# --- E-B2: bootstrap CIs and per-view deltas ------------------------------------------------


def test_bootstrap_ci_is_seeded_and_brackets_the_mean():
    pytest.importorskip("numpy")
    from odtr.retrieval import bootstrap_ci

    vals = [1.0] * 30 + [0.0] * 70
    lo, hi = bootstrap_ci(vals, seed=6983, resamples=2000)
    assert lo < 0.3 < hi and 0.15 < lo and hi < 0.45
    assert bootstrap_ci(vals, seed=6983, resamples=2000) == (lo, hi)  # deterministic
    assert bootstrap_ci([0.5] * 10, seed=1, resamples=100) == (0.5, 0.5)  # no spread
    with pytest.raises(ValueError):
        bootstrap_ci([], seed=1)


def test_compare_views_deltas_and_fixed_broken():
    pytest.importorskip("numpy")
    from odtr.retrieval import compare_views

    gold = {"q1": {"a"}, "q2": {"b"}, "q3": {"z"}}
    base = per_query_metrics({"q1": ["a"], "q2": ["x"], "q3": ["x"]}, gold, 10)  # 1 hit
    view = per_query_metrics({"q1": ["x"], "q2": ["b"], "q3": ["z"]}, gold, 10)  # 2 hits
    same = per_query_metrics({"q1": ["a"], "q2": ["x"], "q3": ["x"]}, gold, 10)
    out = compare_views(
        {"d0": base, "dfull": view, "d0_tags": same}, "d0", ["recall@10"], seed=1, resamples=500
    )
    assert out["d0"]["metrics"]["recall@10"]["mean"] == pytest.approx(1 / 3)
    assert out["d0"]["delta"] == {} and "fixed" not in out["d0"]
    d = out["dfull"]["delta"]["recall@10"]
    assert d["delta"] == pytest.approx(1 / 3)
    assert d["ci"][0] <= d["delta"] <= d["ci"][1]
    assert (out["dfull"]["fixed"], out["dfull"]["broken"]) == (2, 1)  # q2, q3 fixed; q1 broken
    assert out["d0_tags"]["delta"]["recall@10"] == {"delta": 0.0, "ci": [0.0, 0.0]}
    with pytest.raises(ValueError, match="same queries"):
        compare_views({"d0": base, "x": {"q1": base["q1"]}}, "d0", ["recall@10"], 1, 10)
    with pytest.raises(ValueError, match="baseline"):
        compare_views({"x": base}, "d0", ["recall@10"], 1, 10)


def test_cli_compare(fixture_data_root, tmp_path):
    pytest.importorskip("numpy")
    out = tmp_path / "compare.json"
    text = _invoke(
        ["retrieval", "compare", "--retriever", "overlap", "--resamples", "200", "--out", out]
    )
    assert "| `dfull` |" in text and "baseline" in text
    result = json.loads(out.read_text())
    assert result["n_queries"] == 10 and result["seed"] == load_base()["global_seed"]
    views = result["retrievers"]["overlap"]
    assert set(views) == {"d0", "dfull"}
    assert set(views["dfull"]["delta"]) == {"recall@10", "ndcg@10", "mrr@10"}

    excluded = json.loads(
        _invoke(
            ["retrieval", "compare", "--retriever", "overlap", "--view", "dfull",
             "--exclude-split", "dev", "--resamples", "50", "--out", out]
        )
        and out.read_text()
    )  # fmt: skip
    assert excluded["n_queries"] == 4 and excluded["excluded_splits"] == ["dev"]
    assert set(excluded["retrievers"]["overlap"]) == {"d0", "dfull"}  # baseline added
