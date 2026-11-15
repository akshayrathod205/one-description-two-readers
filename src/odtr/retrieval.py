"""STUB (WS-0 bootstrap). Owner: WS-B. Replace with BM25 (Pyserini), the two dense embedders
(FAISS inner product), and Recall@10 / MRR / nDCG@10 (PLAN.md Phase 4).

What the stub does: a toy word-overlap retriever named `overlap` (fixtures only, never
reported), writing the S-4 cache for every index view. Import heavy libraries inside functions
so the CLI and CI keep working without them.
"""

from __future__ import annotations

import re

import typer

from odtr.config import VIEW_IDS, data_path
from odtr.contracts import CacheRow, QueryRow, ViewRow, read_parquet, write_parquet

app = typer.Typer(help="Retrieval cache (S-4). STUB.", no_args_is_help=True)

STUB_RETRIEVER = "overlap"
TOP_N = 100
# Padding is a prompt-side control, so d0_pad is not indexed (PLAN.md Phase 4).
INDEX_VIEWS = tuple(v for v in VIEW_IDS if v != "d0_pad")
_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def overlap_rank(
    queries: list[QueryRow], docs: list[ViewRow], top_n: int = TOP_N
) -> list[CacheRow]:
    doc_tokens = [(d.tool_id, _tokens(d.text)) for d in docs]
    rows: list[CacheRow] = []
    for q in queries:
        qt = _tokens(q.text)
        scored = sorted(
            ((float(len(qt & toks)), tool_id) for tool_id, toks in doc_tokens),
            key=lambda s: (-s[0], s[1]),
        )
        for rank, (score, tool_id) in enumerate(scored[:top_n], start=1):
            rows.append(CacheRow(query_id=q.query_id, rank=rank, tool_id=tool_id, score=score))
    return rows


@app.command("build")
def build() -> None:
    """Write data/cache/overlap/{index_view}.parquet for every index view."""
    queries = read_parquet(data_path("processed") / "queries.parquet", QueryRow)
    out = data_path("cache") / STUB_RETRIEVER
    for view_id in INDEX_VIEWS:
        docs = read_parquet(data_path("views") / f"{view_id}.parquet", ViewRow)
        write_parquet(out / f"{view_id}.parquet", overlap_rank(queries, docs))
    typer.echo(f"cache: {STUB_RETRIEVER} x {len(INDEX_VIEWS)} views x {len(queries)} queries")
