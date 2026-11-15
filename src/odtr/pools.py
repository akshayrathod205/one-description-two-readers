"""STUB (WS-0 bootstrap). Owner: WS-B. Replace with the real pool builder (PLAN.md Phase 5),
reading the DEC-3 retriever's cache.

What the stub does already follows Phase 5: top-k retrieved pools per (retriever, index view);
oracle pools from the `d0` ranking with gold injection at rank k; one seeded shuffle per query;
validation; and a write-once oracle manifest (Rule 2).
"""

from __future__ import annotations

import hashlib
import random
from collections import defaultdict
from pathlib import Path
from typing import Annotated

import typer

from odtr.config import data_path, load_base
from odtr.contracts import (
    CacheRow,
    PoolRow,
    RankedTool,
    SplitRow,
    read_jsonl,
    read_parquet,
    validate_pools,
    write_jsonl,
)
from odtr.manifest import MANIFEST_NAME, write_manifest

app = typer.Typer(help="Candidate pools (S-5). STUB.", no_args_is_help=True)

POOL_SPLITS = ("dev", "test")  # api_subset runs read the test pools


def shuffle_seed(global_seed: int, query_id: str) -> int:
    return int(hashlib.sha256(f"{global_seed}:{query_id}".encode()).hexdigest()[:16], 16)


def _ranking(cache: list[CacheRow]) -> dict[str, list[CacheRow]]:
    by_query: dict[str, list[CacheRow]] = defaultdict(list)
    for row in cache:
        by_query[row.query_id].append(row)
    return {q: sorted(rows, key=lambda r: r.rank) for q, rows in by_query.items()}


def build_pool(
    q: SplitRow,
    ranking: list[CacheRow],
    k: int,
    global_seed: int,
    pool_type: str,
    retriever: str,
    index_view: str,
) -> PoolRow:
    top = ranking[:k]
    if len(top) < k:
        raise ValueError(f"{q.query_id}: only {len(top)} retrieved tools, need {k}")
    retrieved = [RankedTool(tool_id=r.tool_id, score=r.score, rank=r.rank) for r in top]
    candidates = [r.tool_id for r in top]
    injected = None
    if pool_type == "oracle":
        injected = not set(candidates) & set(q.gold_ids)
        if injected:
            candidates[-1] = q.labeled_tool_id
    seed = shuffle_seed(global_seed, q.query_id)
    random.Random(seed).shuffle(candidates)
    return PoolRow(
        query_id=q.query_id,
        split=q.split,
        pool_type=pool_type,
        source_retriever=retriever,
        source_index_view=index_view,
        candidates=candidates,
        retrieved_list=retrieved,
        gold_ids=q.gold_ids,
        gold_injected=injected,
        shuffle_seed=seed,
    )


def _build_all(
    splits: dict[str, list[SplitRow]],
    ranking: dict[str, list[CacheRow]],
    out_dir: Path,
    k: int,
    seed: int,
    pool_type: str,
    retriever: str,
    index_view: str,
) -> dict[str, int]:
    counts = {}
    for split, queries in splits.items():
        rows = [
            build_pool(q, ranking[q.query_id], k, seed, pool_type, retriever, index_view)
            for q in queries
        ]
        validate_pools(rows, k)
        counts[split] = write_jsonl(out_dir / f"{split}.jsonl", rows)
    return counts


@app.command("build")
def build(
    oracle_retriever: Annotated[
        str, typer.Option(help="DEC-3 retriever whose d0 ranking builds the oracle pools.")
    ] = "overlap",
) -> None:
    """Write retrieved pools for every cached (retriever, index view), then freeze oracle pools."""
    base = load_base()
    k, seed = base["k"], base["global_seed"]
    splits = {s: read_jsonl(data_path("splits") / f"{s}.jsonl", SplitRow) for s in POOL_SPLITS}
    pools_dir = data_path("pools")
    oracle_dir = pools_dir / "oracle"
    if (oracle_dir / MANIFEST_NAME).exists():
        raise FileExistsError(f"{oracle_dir} is frozen; oracle pools are never rebuilt (Rule 2)")

    cache_dir = data_path("cache")
    for cache_file in sorted(cache_dir.glob("*/*.parquet")):
        retriever, index_view = cache_file.parent.name, cache_file.stem
        ranking = _ranking(read_parquet(cache_file, CacheRow))
        out = pools_dir / "retrieved" / retriever / index_view
        counts = _build_all(splits, ranking, out, k, seed, "retrieved", retriever, index_view)
        typer.echo(f"retrieved pools {retriever}/{index_view}: {counts}")

    ranking = _ranking(read_parquet(cache_dir / oracle_retriever / "d0.parquet", CacheRow))
    counts = _build_all(splits, ranking, oracle_dir, k, seed, "oracle", oracle_retriever, "d0")
    injected = {
        s: sum(p.gold_injected for p in read_jsonl(oracle_dir / f"{s}.jsonl", PoolRow))
        for s in POOL_SPLITS
    }
    digest = write_manifest(oracle_dir)
    typer.echo(f"oracle pools {counts}, gold injected {injected}, frozen sha256:{digest}")
