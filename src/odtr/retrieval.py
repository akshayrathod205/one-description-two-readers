"""Retrieval stage (PLAN.md Phase 4): retrievers, the S-4 cache, and retrieval metrics.

Retrievers are named in the `retrieval.retrievers` section of configs/base.yaml:
- `bm25`: Pyserini's LuceneSearcher with default parameters, one Lucene index per index view.
- `dense`: a sentence-transformers embedder pinned in configs/models.yaml (Rule 6), with
  L2-normalized embeddings in a FAISS inner-product index. Query instructions follow DEC-4.
- `overlap`: a toy word-overlap retriever for the fixtures only. It is never reported.

Every retriever writes `data/cache/{retriever}/{index_view}.parquet` (S-4): the top `top_n`
tools per ToolRet query. Indexes and embeddings live under `data/indexes/` and are reused only
while the view file they came from is unchanged (`source.json` records its hash).

Metrics (Recall@k, MRR, nDCG@k, binary relevance) are pure Python so they run in CI. Pyserini,
sentence-transformers, FAISS, and numpy are imported inside functions (`odtr[retrieval]`).
"""

from __future__ import annotations

import itertools
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.config import VIEW_IDS, ConfigError, data_path, load_base, load_models
from odtr.contracts import (
    CacheRow,
    QueryRow,
    SplitRow,
    ToolEqRow,
    ViewRow,
    read_jsonl,
    read_parquet,
    write_parquet,
)
from odtr.manifest import sha256_file

app = typer.Typer(
    help="Retrievers, retrieval cache (S-4), and retrieval metrics.", no_args_is_help=True
)

FIXTURE_RETRIEVER = "overlap"
# Padding is a prompt-side control, so d0_pad is not indexed (PLAN.md Phase 4).
INDEX_VIEWS = tuple(v for v in VIEW_IDS if v != "d0_pad")
GOLD_MODES = ("toolret", "gq")
_TOKEN = re.compile(r"[a-z0-9]+")

Ranking = dict[str, list[str]]  # query_id -> tool IDs, best first
EncodeFn = Callable[[list[str], bool], Any]  # (texts, is_query) -> 2-D float array


# --- Metrics (binary relevance) -----------------------------------------------------------


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """Share of relevant tools in the top k. For one relevant tool this is the hit rate."""
    if not relevant:
        raise ValueError("relevant set is empty")
    return len(relevant & set(ranked[:k])) / len(relevant)


def hit_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """1 if any relevant tool is in the top k."""
    return float(bool(relevant & set(ranked[:k])))


def reciprocal_rank(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """1 / rank of the first relevant tool within the top k, else 0."""
    for i, tool_id in enumerate(ranked[:k], start=1):
        if tool_id in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    """nDCG@k with gain 1 for relevant tools and discount 1 / log2(rank + 1)."""
    if not relevant:
        raise ValueError("relevant set is empty")
    dcg = sum(1.0 / math.log2(i + 1) for i, t in enumerate(ranked[:k], start=1) if t in relevant)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(relevant), k) + 1))
    return dcg / ideal


def gold_sets(queries: Iterable[QueryRow], tooleq: Iterable[ToolEqRow], mode: str) -> dict:
    """Relevant tools per query. `toolret`: ToolRet labels only (the replication gate).
    `gq`: G(q) = labels + ToolEQ equivalents (PLAN.md §2), used for the study's metrics."""
    if mode not in GOLD_MODES:
        raise ValueError(f"gold mode must be one of {GOLD_MODES}")
    equivalents = {r.query_id: set(r.equivalent_tool_ids) for r in tooleq} if mode == "gq" else {}
    return {q.query_id: set(q.gold_tool_ids) | equivalents.get(q.query_id, set()) for q in queries}


def per_query_metrics(
    rankings: Ranking, gold: dict[str, set[str]], k: int
) -> dict[str, dict[str, float]]:
    """Metrics for every query in `gold`. A query missing from the cache is an error."""
    missing = sorted(set(gold) - set(rankings))
    if missing:
        raise ValueError(f"{len(missing)} queries have no ranking, e.g. {missing[:5]}")
    out = {}
    for qid, relevant in gold.items():
        ranked = rankings[qid]
        out[qid] = {
            f"recall@{k}": recall_at_k(ranked, relevant, k),
            f"hit@{k}": hit_at_k(ranked, relevant, k),
            f"mrr@{k}": reciprocal_rank(ranked, relevant, k),
            f"ndcg@{k}": ndcg_at_k(ranked, relevant, k),
        }
    return out


def summarize(per_query: dict[str, dict[str, float]], categories: dict[str, str]) -> dict:
    """Means over queries per category and overall (`all`, micro average), plus
    `macro_categories`: the unweighted mean of the category means, which is how Tool-REX's
    "Avg." column is built (docs/replication.md)."""
    groups: dict[str, list[str]] = defaultdict(list)
    for qid in per_query:
        groups["all"].append(qid)
        groups[categories[qid]].append(qid)
    out = {}
    cats = sorted(g for g in groups if g != "all")
    for group in ["all", *cats]:
        qids = groups[group]
        metrics = per_query[qids[0]].keys()
        out[group] = {"n": len(qids)} | {
            m: statistics.fmean(per_query[q][m] for q in qids) for m in metrics
        }
    out["macro_categories"] = {"n": len(groups["all"])} | {
        m: statistics.fmean(out[c][m] for c in cats) for m in out["all"] if m != "n"
    }
    return out


# --- Cache (S-4) --------------------------------------------------------------------------


def to_cache_rows(results: dict[str, list[tuple[str, float]]]) -> list[CacheRow]:
    """{query_id: [(tool_id, score), ...] best first} -> S-4 rows with ranks 1..n."""
    return [
        CacheRow(query_id=qid, rank=rank, tool_id=tool_id, score=float(score))
        for qid, hits in results.items()
        for rank, (tool_id, score) in enumerate(hits, start=1)
    ]


def validate_cache(rows: Sequence[CacheRow], top_n: int, tool_ids: set[str] | None = None) -> int:
    """Per query: ranks 1..n with n = min(top_n, catalog), distinct tools, non-increasing
    scores, and (if given) every tool in the catalog. Returns the number of queries."""
    by_query: dict[str, list[CacheRow]] = defaultdict(list)
    for r in rows:
        by_query[r.query_id].append(r)
    expected = top_n if tool_ids is None else min(top_n, len(tool_ids))
    for qid, hits in by_query.items():
        hits.sort(key=lambda r: r.rank)
        if [r.rank for r in hits] != list(range(1, len(hits) + 1)):
            raise ValueError(f"{qid}: ranks are not 1..n")
        if len(hits) != expected:
            raise ValueError(f"{qid}: {len(hits)} cached tools, expected {expected}")
        if len({r.tool_id for r in hits}) != len(hits):
            raise ValueError(f"{qid}: duplicate tools in the ranking")
        if any(a.score < b.score for a, b in itertools.pairwise(hits)):
            raise ValueError(f"{qid}: scores increase with rank")
        if tool_ids is not None and (unknown := {r.tool_id for r in hits} - tool_ids):
            raise ValueError(f"{qid}: tools not in the catalog: {sorted(unknown)[:5]}")
    return len(by_query)


def load_rankings(path: Path) -> Ranking:
    by_query: dict[str, list[CacheRow]] = defaultdict(list)
    for r in read_parquet(path, CacheRow):
        by_query[r.query_id].append(r)
    return {
        q: [r.tool_id for r in sorted(rows, key=lambda r: r.rank)] for q, rows in by_query.items()
    }


# --- Retrievers ---------------------------------------------------------------------------


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def overlap_rank(
    queries: list[QueryRow], docs: list[ViewRow], top_n: int
) -> dict[str, list[tuple[str, float]]]:
    """Fixture-only: score = number of shared lowercase word tokens; ties by tool ID."""
    doc_tokens = [(d.tool_id, _tokens(d.text)) for d in docs]
    results = {}
    for q in queries:
        qt = _tokens(q.text)
        scored = sorted(
            ((tool_id, float(len(qt & toks))) for tool_id, toks in doc_tokens),
            key=lambda s: (-s[1], s[0]),
        )
        results[q.query_id] = scored[:top_n]
    return results


def bm25_rank(
    queries: list[QueryRow], docs: list[ViewRow], top_n: int, index_dir: Path, threads: int = 4
) -> dict[str, list[tuple[str, float]]]:
    """Pyserini BM25 with default parameters over a Lucene index of `docs` (needs a JDK)."""
    from pyserini.search.lucene import LuceneSearcher

    if not (index_dir / "index").is_dir():
        partial = index_dir / "index.partial"
        shutil.rmtree(partial, ignore_errors=True)
        _build_lucene_index(docs, partial, threads)
        partial.rename(index_dir / "index")  # only a finished index is ever reused
    searcher = LuceneSearcher(str(index_dir / "index"))
    by_id = sorted(d.tool_id for d in docs)
    out: dict[str, list[tuple[str, float]]] = {}
    # Each hit carries its stored document, so 7,960 queries x 100 hits at once exhaust the
    # default JVM heap. Search in chunks and keep only (tool_id, score).
    for start in range(0, len(queries), BM25_CHUNK):
        chunk = queries[start : start + BM25_CHUNK]
        hits = searcher.batch_search(
            [q.text for q in chunk], [q.query_id for q in chunk], k=top_n, threads=threads
        )
        for q in chunk:
            ranking = [(h.docid, h.score) for h in hits[q.query_id]]
            out[q.query_id] = fill_zero_scores(ranking, by_id, top_n)
        del hits
    searcher.close()
    return out


BM25_CHUNK = 500


def fill_zero_scores(
    ranking: list[tuple[str, float]], tool_ids_sorted: list[str], top_n: int
) -> list[tuple[str, float]]:
    """Lucene returns only tools sharing a term with the query; every other tool's BM25 score
    is exactly 0. When fewer than `top_n` come back (16 of 7,960 queries on `d0`, one with no
    match at all), the rest of the ranking is those tools at score 0, in `tool_id` order: a
    fixed tie-break that does not depend on the gold labels."""
    if len(ranking) >= top_n:
        return ranking
    seen = {t for t, _ in ranking}
    filler = (t for t in tool_ids_sorted if t not in seen)
    return ranking + [(t, 0.0) for t in itertools.islice(filler, top_n - len(ranking))]


def _build_lucene_index(docs: list[ViewRow], out: Path, threads: int) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with (Path(tmp) / "docs.jsonl").open("w", encoding="utf-8") as f:
            for d in docs:
                f.write(json.dumps({"id": d.tool_id, "contents": d.text}, ensure_ascii=False))
                f.write("\n")
        cmd = [
            sys.executable, "-m", "pyserini.index.lucene",
            "--collection", "JsonCollection",
            "--input", tmp,
            "--index", str(out),
            "--generator", "DefaultLuceneDocumentGenerator",
            "--threads", str(threads),
            "--storePositions", "--storeDocvectors", "--storeRaw",
        ]  # fmt: skip
        subprocess.run(cmd, check=True)


def dense_rank(
    queries: list[QueryRow],
    docs: list[ViewRow],
    top_n: int,
    encode: EncodeFn,
    doc_cache: Path | None = None,
) -> dict[str, list[tuple[str, float]]]:
    """Exact search: L2-normalized embeddings in a FAISS IndexFlatIP (cosine similarity).
    Document embeddings are saved to / loaded from `doc_cache` (.npy) when given."""
    import faiss
    import numpy as np

    if doc_cache is not None and doc_cache.is_file():
        doc_emb = np.load(doc_cache)
    else:
        doc_emb = _normalize(np.asarray(encode([d.text for d in docs], False), dtype="float32"))
        if doc_cache is not None:
            doc_cache.parent.mkdir(parents=True, exist_ok=True)
            np.save(doc_cache, doc_emb)
    if doc_emb.shape[0] != len(docs):
        raise ValueError(f"{doc_cache}: {doc_emb.shape[0]} embeddings for {len(docs)} tools")
    query_emb = _normalize(np.asarray(encode([q.text for q in queries], True), dtype="float32"))
    index = faiss.IndexFlatIP(doc_emb.shape[1])
    index.add(doc_emb)
    scores, ids = index.search(query_emb, min(top_n, len(docs)))
    return {
        q.query_id: [(docs[j].tool_id, float(s)) for s, j in zip(scores[i], ids[i], strict=True)]
        for i, q in enumerate(queries)
    }


def _normalize(x: Any) -> Any:
    import numpy as np

    norms = np.linalg.norm(x, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("zero-norm embedding")
    return (x / norms).astype("float32")


def sentence_transformer_encoder(settings: dict[str, Any], model: dict[str, Any]) -> EncodeFn:
    """Encoder for a pinned embedder. Documents get no instruction; queries get the DEC-4 one."""
    # macOS workarounds found 2026-11-15 (faiss-cpu 1.16.0, torch 2.15.0, transformers 5.23.0):
    # importing torch before FAISS segfaults, and so does passing `dtype` to the loader once
    # FAISS is loaded. So FAISS is imported first and the weights are cast after loading
    # (the stored bf16 -> fp32 cast is exact).
    import faiss  # noqa: F401
    import torch
    from sentence_transformers import SentenceTransformer

    dtypes = {"fp32": torch.float32, "fp16": torch.float16, "bf16": torch.bfloat16}
    if model["precision"] not in dtypes:
        raise ConfigError(f"embedder precision must be one of {sorted(dtypes)}")
    st = SentenceTransformer(model["model_id"], revision=model["revision"])
    st = st.to(dtypes[model["precision"]])
    if settings.get("max_seq_length"):
        st.max_seq_length = int(settings["max_seq_length"])
    instruction = settings["query_instruction"]
    batch_size = int(settings.get("batch_size", 32))
    max_tokens = int(settings.get("max_batch_tokens") or 0)
    # In the job log, so a run that silently fell back to CPU is caught at once.
    print(f"encoder: {model['model_id']} on {st.device}, {model['precision']}", flush=True)

    def encode(texts: list[str], is_query: bool) -> Any:
        import numpy as np

        prompt = instruction if is_query and instruction else None
        if not max_tokens:
            batches = [list(range(len(texts)))]
        else:
            ids = st.tokenizer(
                [(prompt or "") + t for t in texts], add_special_tokens=True, truncation=False
            )["input_ids"]
            lengths = [min(len(x), st.max_seq_length) for x in ids]
            batches = token_budget_batches(lengths, batch_size, max_tokens)
        out: list[Any] = [None] * len(texts)
        start, done, total = time.monotonic(), 0, len(texts)
        for n, batch in enumerate(batches, 1):
            emb = st.encode(
                [texts[i] for i in batch],
                prompt=prompt,
                batch_size=batch_size,
                normalize_embeddings=True,
                show_progress_bar=not max_tokens and total > 1000,
            )
            for i, e in zip(batch, emb, strict=True):
                out[i] = e
            done += len(batch)
            if total > 1000 and (n % 50 == 0 or done == total):
                rate = done / (time.monotonic() - start)
                print(
                    f"  encoded {done}/{total} ({rate:.1f}/s, ~{(total - done) / rate / 60:.0f} min left)",
                    flush=True,
                )
        return np.stack(out)

    return encode


def token_budget_batches(lengths: list[int], max_batch: int, max_tokens: int) -> list[list[int]]:
    """Indices grouped longest first so each batch pads to at most `max_tokens` tokens
    (batch size x longest length) and holds at most `max_batch` texts. Batching changes only
    memory use and speed, not the embeddings (padding is masked)."""
    order = sorted(range(len(lengths)), key=lambda i: -lengths[i])
    batches: list[list[int]] = []
    current: list[int] = []
    for i in order:
        longest = lengths[current[0]] if current else lengths[i]
        if current and (len(current) >= max_batch or (len(current) + 1) * longest > max_tokens):
            batches.append(current)
            current = []
        current.append(i)
    if current:
        batches.append(current)
    return batches


def retriever_settings(name: str, base: dict[str, Any]) -> dict[str, Any]:
    if name == FIXTURE_RETRIEVER:
        return {"type": FIXTURE_RETRIEVER}
    configured = (base.get("retrieval") or {}).get("retrievers") or {}
    if name not in configured:
        raise ConfigError(f"unknown retriever {name!r}; configured: {sorted(configured)}")
    settings = dict(configured[name])
    if settings.get("type") == "dense" and settings.get("query_instruction") is None:
        raise ConfigError(
            f"retriever {name!r}: query_instruction is null; DEC-4 must be recorded in "
            "docs/decisions.md and set in configs/base.yaml first ('' means no instruction)"
        )
    return settings


def retrieve(
    name: str, view_id: str, queries: list[QueryRow], docs: list[ViewRow], base: dict
) -> dict[str, list[tuple[str, float]]]:
    """Rank `docs` for every query with retriever `name`, reusing indexes for unchanged views."""
    settings = retriever_settings(name, base)
    top_n = int(base["retrieval"]["top_n"])
    kind = settings["type"]
    if kind == FIXTURE_RETRIEVER:
        return overlap_rank(queries, docs, top_n)
    index_dir = data_path("indexes", base) / name / view_id
    source = {"view_sha256": sha256_file(data_path("views", base) / f"{view_id}.parquet")}
    if kind == "dense":
        model = load_models()["embedders"].get(settings["embedder"])
        if model is None:
            raise ConfigError(f"embedder {settings['embedder']!r} is not pinned in models.yaml")
        source |= {"model": model, "settings": settings}
    _reset_if_stale(index_dir, source)
    if kind == "bm25":
        return bm25_rank(queries, docs, top_n, index_dir)
    if kind == "dense":
        encoder = sentence_transformer_encoder(settings, model)
        return dense_rank(queries, docs, top_n, encoder, index_dir / "doc_embeddings.npy")
    raise ConfigError(f"retriever {name!r}: unknown type {kind!r}")


def _reset_if_stale(index_dir: Path, source: dict[str, Any]) -> None:
    """Delete an index built from a different view file or model settings."""
    marker = index_dir / "source.json"
    if marker.is_file() and json.loads(marker.read_text(encoding="utf-8")) == source:
        return
    if index_dir.exists():
        shutil.rmtree(index_dir)
    index_dir.mkdir(parents=True)
    marker.write_text(json.dumps(source, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# --- CLI ----------------------------------------------------------------------------------


@app.command("build")
def build(
    retriever: Annotated[
        list[str] | None, typer.Option(help="Retriever name (repeatable). Default: overlap.")
    ] = None,
    view: Annotated[
        list[str] | None, typer.Option(help="Index view (repeatable). Default: every built one.")
    ] = None,
) -> None:
    """Write data/cache/{retriever}/{index_view}.parquet: the top `top_n` tools per query."""
    base = load_base()
    retrievers = retriever or [FIXTURE_RETRIEVER]
    types = {retriever_settings(r, base)["type"] for r in retrievers}
    if {"bm25", "dense"} <= types:
        # Once Pyserini starts the JVM, FAISS searches in the same process segfault (macOS).
        raise typer.BadParameter("run BM25 and dense retrievers as separate commands")
    views_dir = data_path("views", base)
    if view:
        if bad := sorted(set(view) - set(INDEX_VIEWS)):
            raise typer.BadParameter(f"not index views: {bad}; d0_pad is never indexed")
        views = view
    else:
        views = [v for v in INDEX_VIEWS if (views_dir / f"{v}.parquet").is_file()]
        if skipped := [v for v in INDEX_VIEWS if v not in views]:
            typer.echo(f"skipping views not built yet: {skipped}")
    queries = read_parquet(data_path("processed", base) / "queries.parquet", QueryRow)
    top_n = int(base["retrieval"]["top_n"])
    for name in retrievers:
        if name == FIXTURE_RETRIEVER:
            typer.echo("note: `overlap` is a fixture-only retriever; never report it")
        for view_id in views:
            docs = read_parquet(views_dir / f"{view_id}.parquet", ViewRow)
            rows = to_cache_rows(retrieve(name, view_id, queries, docs, base))
            validate_cache(rows, top_n, {d.tool_id for d in docs})
            write_parquet(data_path("cache", base) / name / f"{view_id}.parquet", rows)
            typer.echo(f"cache {name}/{view_id}: {len(queries)} queries x top {top_n}")


@app.command("evaluate")
def evaluate(
    retriever: Annotated[str, typer.Option(help="Retriever name.")],
    view: Annotated[str, typer.Option(help="Index view.")] = "d0",
    gold: Annotated[
        str, typer.Option(help="`toolret` labels only (replication) or `gq` (labels + ToolEQ).")
    ] = "gq",
    exclude_split: Annotated[
        list[str] | None, typer.Option(help="Drop this split's queries (e.g. dev for d_errfb).")
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Also write the summary JSON here.")] = None,
) -> None:
    """Recall@k, hit@k, MRR@k, nDCG@k over every ToolRet query, overall and per category."""
    base = load_base()
    k = int(base["retrieval"]["metric_cutoff"])
    processed = data_path("processed", base)
    queries = read_parquet(processed / "queries.parquet", QueryRow)
    tooleq = read_parquet(processed / "tooleq.parquet", ToolEqRow) if gold == "gq" else []
    golds = gold_sets(queries, tooleq, gold)
    for split in exclude_split or []:
        for row in read_jsonl(data_path("splits", base) / f"{split}.jsonl", SplitRow):
            golds.pop(row.query_id, None)
    rankings = load_rankings(data_path("cache", base) / retriever / f"{view}.parquet")
    summary = summarize(
        per_query_metrics(rankings, golds, k), {q.query_id: q.category for q in queries}
    )
    result = {
        "retriever": retriever,
        "index_view": view,
        "gold": gold,
        "excluded_splits": sorted(exclude_split or []),
        "metrics": summary,
    }
    text = json.dumps(result, indent=2, sort_keys=True)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text + "\n", encoding="utf-8")
    typer.echo(text)
