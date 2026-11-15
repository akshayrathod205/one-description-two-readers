"""STUB (WS-0 bootstrap). Owner: WS-A. Replace with the real ToolRet / Tool-REX / ToolEQ loaders
(PLAN.md Phase 1) and seeded stratified splits (Phase 2).

What the stub does: reads S-1 rows from JSONL (the fixtures in `tests/fixtures/processed/`),
writes them as S-1 parquet, and writes S-2 splits with a write-once manifest. The real version
must keep the output contracts in `odtr.contracts`.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from pathlib import Path
from typing import Annotated

import typer

from odtr.config import data_path, load_base
from odtr.contracts import (
    QueryRow,
    SplitRow,
    ToolEqRow,
    ToolRexRow,
    ToolRow,
    read_jsonl,
    write_jsonl,
    write_parquet,
)
from odtr.manifest import MANIFEST_NAME, write_manifest

app = typer.Typer(help="Processed data (S-1) and splits (S-2). STUB.", no_args_is_help=True)


def _seeded_order(seed: int, query_id: str) -> str:
    return hashlib.sha256(f"{seed}:{query_id}".encode()).hexdigest()


def make_splits(
    queries: list[QueryRow],
    tooleq: list[ToolEqRow],
    seed: int,
    dev_per_category: int,
    test_per_category: int,
    api_per_category: int,
) -> dict[str, list[SplitRow]]:
    """Single-tool queries only, stratified by category, dev and test disjoint, api_subset
    drawn from test. Order within a category is a seeded hash of the query ID."""
    equivalents = {r.query_id: r.equivalent_tool_ids for r in tooleq}
    by_cat: dict[str, list[QueryRow]] = defaultdict(list)
    for q in queries:
        if len(q.gold_tool_ids) == 1:
            by_cat[q.category].append(q)
    splits: dict[str, list[SplitRow]] = {"dev": [], "test": [], "api_subset": []}
    for cat in sorted(by_cat):
        pool = sorted(by_cat[cat], key=lambda q: _seeded_order(seed, q.query_id))
        need = dev_per_category + test_per_category
        if len(pool) < need:
            raise ValueError(f"category {cat}: {len(pool)} single-tool queries, need {need}")
        dev = pool[:dev_per_category]
        test = pool[dev_per_category:need]
        for name, chosen in (("dev", dev), ("test", test), ("api_subset", test[:api_per_category])):
            for q in chosen:
                labeled = q.gold_tool_ids[0]
                gold = [labeled] + [t for t in equivalents.get(q.query_id, []) if t != labeled]
                splits[name].append(
                    SplitRow(
                        query_id=q.query_id,
                        split=name,
                        category=q.category,
                        text=q.text,
                        labeled_tool_id=labeled,
                        gold_ids=gold,
                        tooleq_covered=q.query_id in equivalents,
                    )
                )
    return splits


@app.command("build")
def build(
    source: Annotated[Path, typer.Option(help="Directory with S-1 rows as JSONL (stub input).")],
    dev_per_category: Annotated[int, typer.Option()] = 100,
    test_per_category: Annotated[int, typer.Option()] = 200,
    api_per_category: Annotated[int, typer.Option()] = 67,
) -> None:
    """Write data/processed/*.parquet and data/splits/*.jsonl."""
    tools = read_jsonl(source / "tools.jsonl", ToolRow)
    toolrex = read_jsonl(source / "toolrex.jsonl", ToolRexRow)
    queries = read_jsonl(source / "queries.jsonl", QueryRow)
    tooleq = read_jsonl(source / "tooleq.jsonl", ToolEqRow)

    tool_ids = {t.tool_id for t in tools}
    unknown = {g for q in queries for g in q.gold_tool_ids} - tool_ids
    unknown |= {t for r in tooleq for t in r.equivalent_tool_ids} - tool_ids
    if unknown:
        raise ValueError(f"gold or equivalent tool IDs not in the catalog: {sorted(unknown)}")

    splits_dir = data_path("splits")
    if (splits_dir / MANIFEST_NAME).exists():
        raise FileExistsError(f"{splits_dir} is already built; delete it by hand to rebuild")

    processed = data_path("processed")
    for name, rows in (
        ("tools", tools),
        ("toolrex", toolrex),
        ("queries", queries),
        ("tooleq", tooleq),
    ):
        write_parquet(processed / f"{name}.parquet", rows)

    seed = load_base()["global_seed"]
    splits = make_splits(
        queries, tooleq, seed, dev_per_category, test_per_category, api_per_category
    )
    for name, rows in splits.items():
        write_jsonl(splits_dir / f"{name}.jsonl", rows)
    digest = write_manifest(splits_dir)
    counts = {k: len(v) for k, v in splits.items()}
    typer.echo(f"processed: {len(tools)} tools, {len(queries)} queries; splits {counts}")
    typer.echo(f"splits manifest sha256:{digest}")
