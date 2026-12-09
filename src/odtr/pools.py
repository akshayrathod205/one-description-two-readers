"""Candidate pools (PLAN.md Phase 5, S-5).

- Retrieved pools C_k(q): the top k of `data/cache/{retriever}/{index_view}.parquet` for every
  dev and test query, written to `data/pools/retrieved/{retriever}/{index_view}/{split}.jsonl`.
  They are not frozen: a view indexed later (e.g. `d_errfb`) gets its pools with
  `odtr pools build-retrieved`, without touching the oracle pools.
- Oracle pools C~_k(q): the top k of the `d0` ranking of the DEC-3 retriever; when no tool in
  G(q) is there, the labeled gold tool replaces rank k (`gold_injected`). Written once to
  `data/pools/oracle/` and frozen with `MANIFEST.json` (Rule 2). No code path rebuilds them.
  A split not frozen yet may join later (FP4: `test` after the FP3 `dev`): its file is added
  with a new manifest that keeps every frozen file byte-identical and records the digest it
  extends (`extends`). The runner reads one directory, so both splits share it.
- Retrievers marked `replication_only` (E-B1, docs/replication.md) are never pooled.
- Every pool is shuffled once with a seed derived from (global_seed, query_id); the shown order
  is `candidates`, the ranking it came from is `retrieved_list`.

FP3 pilot (TEAM.md §3, DEC-13): build dev pools only (`--split dev`), send WS-A the pilot tool
list (`odtr pools pilot-tools`), and copy the dev pools into the repo (`odtr pools export`)
under `results/pilot/data/pools/`, where `make pilot-inputs` picks them up.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.config import REPO_ROOT, ConfigError, data_path, load_base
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
from odtr.manifest import (
    MANIFEST_NAME,
    combined_digest,
    hash_tree,
    read_manifest,
    verify_manifest,
    write_manifest,
)
from odtr.retrieval import is_replication_only

app = typer.Typer(help="Candidate pools (S-5): retrieved and frozen oracle.", no_args_is_help=True)

POOL_SPLITS = ("dev", "test")  # api_subset runs read the test pools, pilot runs the dev pools
FIXTURE_ORACLE_RETRIEVER = "overlap"
PILOT_DIR = REPO_ROOT / "results" / "pilot"
SplitOption = Annotated[
    list[str] | None, typer.Option("--split", help="dev or test (repeatable). Default: both.")
]


class FrozenError(FileExistsError):
    """The oracle pools are frozen (Rule 2)."""


def shuffle_seed(global_seed: int, query_id: str) -> int:
    return int(hashlib.sha256(f"{global_seed}:{query_id}".encode()).hexdigest()[:16], 16)


def rankings_from_cache(cache: list[CacheRow]) -> dict[str, list[CacheRow]]:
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


def build_pools(
    queries: list[SplitRow],
    ranking: dict[str, list[CacheRow]],
    k: int,
    seed: int,
    pool_type: str,
    retriever: str,
    index_view: str,
) -> list[PoolRow]:
    missing = [q.query_id for q in queries if q.query_id not in ranking]
    if missing:
        raise ValueError(f"{retriever}/{index_view}: no cached ranking for {missing[:5]}")
    rows = [
        build_pool(q, ranking[q.query_id], k, seed, pool_type, retriever, index_view)
        for q in queries
    ]
    validate_pools(rows, k)
    return rows


def injection_rates(pools: list[PoolRow], categories: dict[str, str]) -> dict[str, dict]:
    """Gold-injection count and rate per category and overall (reported in replication.md)."""
    total, injected = Counter(), Counter()
    for p in pools:
        for group in ("all", categories[p.query_id]):
            total[group] += 1
            injected[group] += bool(p.gold_injected)
    return {
        g: {"n": total[g], "injected": injected[g], "rate": injected[g] / total[g]}
        for g in sorted(total, key=lambda g: (g != "all", g))
    }


def _load_splits(
    base: dict[str, Any], splits: list[str] | None = None
) -> dict[str, list[SplitRow]]:
    names = splits or list(POOL_SPLITS)
    if bad := sorted(set(names) - set(POOL_SPLITS)):
        raise typer.BadParameter(f"pools exist only for {POOL_SPLITS}, not {bad}")
    return {s: read_jsonl(data_path("splits", base) / f"{s}.jsonl", SplitRow) for s in names}


def _oracle_retriever(option: str | None, base: dict[str, Any]) -> str:
    """The DEC-3 retriever: --oracle-retriever, else retrieval.oracle_retriever. On fixture
    data (only the `overlap` cache exists) it falls back to `overlap`, so the fixture pipeline
    runs; it never falls back on real data."""
    if option:
        if is_replication_only(option, base):
            raise ConfigError(f"{option!r} is for E-B1 only and never builds pools")
        return option
    name = (base.get("retrieval") or {}).get("oracle_retriever")
    if name and is_replication_only(name, base):
        raise ConfigError(f"retrieval.oracle_retriever {name!r} is for E-B1 only")
    cache = data_path("cache", base)
    if name and (cache / name / "d0.parquet").is_file():
        return name
    built = sorted(p.name for p in cache.iterdir()) if cache.is_dir() else []
    if built == [FIXTURE_ORACLE_RETRIEVER]:
        typer.echo(f"note: fixture data (only the `{FIXTURE_ORACLE_RETRIEVER}` cache); using it")
        return FIXTURE_ORACLE_RETRIEVER
    if name:
        raise FileNotFoundError(
            f"no d0 cache for the DEC-3 retriever {name!r}; run retrieval first"
        )
    raise ConfigError(
        "DEC-3 is unset: set retrieval.oracle_retriever in configs/base.yaml or pass "
        "--oracle-retriever"
    )


def write_retrieved(
    base: dict[str, Any],
    retrievers: list[str] | None,
    views: list[str] | None,
    splits: list[str] | None = None,
) -> None:
    k, seed = base["k"], base["global_seed"]
    split_rows = _load_splits(base, splits)
    pools_dir = data_path("pools", base)
    cache_files = sorted(data_path("cache", base).glob("*/*.parquet"))
    selected = [
        f
        for f in cache_files
        if (not retrievers or f.parent.name in retrievers) and (not views or f.stem in views)
    ]
    if skipped := sorted(
        {f.parent.name for f in selected if is_replication_only(f.parent.name, base)}
    ):
        typer.echo(f"note: not pooling E-B1-only retrievers {skipped}")
        selected = [f for f in selected if f.parent.name not in skipped]
    if not selected:
        raise FileNotFoundError("no retrieval cache matches the requested retrievers and views")
    for cache_file in selected:
        retriever, index_view = cache_file.parent.name, cache_file.stem
        ranking = rankings_from_cache(read_parquet(cache_file, CacheRow))
        out = pools_dir / "retrieved" / retriever / index_view
        counts = {}
        for split, queries in split_rows.items():
            rows = build_pools(queries, ranking, k, seed, "retrieved", retriever, index_view)
            counts[split] = write_jsonl(out / f"{split}.jsonl", rows)
        typer.echo(f"retrieved pools {retriever}/{index_view}: {counts}")


def write_oracle(base: dict[str, Any], retriever: str, splits: list[str] | None = None) -> str:
    """Build, validate, and freeze the oracle pools. A split that is already frozen is never
    rebuilt (Rule 2); a split that is not may join a frozen directory, from the same DEC-3
    retriever, under a new manifest that extends the old one (`extend_manifest`)."""
    oracle_dir = data_path("pools", base) / "oracle"
    names = splits or list(POOL_SPLITS)
    previous = None
    if (oracle_dir / MANIFEST_NAME).exists():
        verify_manifest(oracle_dir)
        previous = read_manifest(oracle_dir)
        frozen = sorted(f.removesuffix(".jsonl") for f in previous["files"])
        if again := sorted(set(names) & set(frozen)):
            raise FrozenError(
                f"{oracle_dir}: {again} already frozen; oracle pools are never rebuilt (Rule 2)"
            )
        sources = {
            r.source_retriever
            for split in frozen
            for r in read_jsonl(oracle_dir / f"{split}.jsonl", PoolRow)
        }
        if sources != {retriever}:
            raise FrozenError(
                f"frozen oracle pools come from {sorted(sources)}; a new split must use the "
                f"same DEC-3 retriever, not {retriever!r}"
            )
    k, seed = base["k"], base["global_seed"]
    split_rows = _load_splits(base, names)
    ranking = rankings_from_cache(
        read_parquet(data_path("cache", base) / retriever / "d0.parquet", CacheRow)
    )
    built = {
        split: build_pools(queries, ranking, k, seed, "oracle", retriever, "d0")
        for split, queries in split_rows.items()
    }
    for split, rows in built.items():  # write only after every split validates
        write_jsonl(oracle_dir / f"{split}.jsonl", rows)
    digest = (
        write_manifest(oracle_dir) if previous is None else extend_manifest(oracle_dir, previous)
    )
    categories = {q.query_id: q.category for qs in split_rows.values() for q in qs}
    for split, rows in built.items():
        rates = injection_rates(rows, categories)
        typer.echo(f"oracle {split}: {len(rows)} pools; gold injection {_fmt_rates(rates)}")
    typer.echo(f"oracle pools from {retriever}/d0 frozen, sha256:{digest}")
    return digest


def extend_manifest(directory: Path, previous: dict[str, Any]) -> str:
    """Rewrite `directory/MANIFEST.json` after a new split joined a frozen directory. Every file
    of `previous` must be byte-identical (so nothing frozen changed); the new manifest lists
    every file and records the manifests it extends, newest first. Same format otherwise, so
    `verify_manifest` and the runner read it unchanged. Returns the new digest."""
    files = hash_tree(directory, exclude=frozenset({MANIFEST_NAME}))
    if changed := sorted(f for f, h in previous["files"].items() if files.get(f) != h):
        raise FrozenError(f"{directory}: frozen files changed or missing: {changed} (Rule 2)")
    if not set(files) - set(previous["files"]):
        raise FrozenError(f"{directory}: no new file to add to the frozen manifest")
    digest = combined_digest(files)
    history = [
        {
            "digest": previous["digest"],
            "created_at": previous["created_at"],
            "files": sorted(previous["files"]),
        },
        *previous.get("extends", []),
    ]
    payload = {
        "algorithm": "sha256",
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "digest": digest,
        "extends": history,
        "files": files,
    }
    tmp = directory / f".{MANIFEST_NAME}.tmp"
    tmp.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    tmp.replace(directory / MANIFEST_NAME)
    return digest


def _extends(manifest: dict[str, Any], digest: str) -> bool:
    """True if `manifest` is, or extends, the freeze with `digest`."""
    return digest == manifest["digest"] or digest in {
        e["digest"] for e in manifest.get("extends", [])
    }


def _fmt_rates(rates: dict[str, dict]) -> str:
    return ", ".join(f"{g} {r['injected']}/{r['n']} ({r['rate']:.1%})" for g, r in rates.items())


def validate_all(base: dict[str, Any], pools_dir: Path | None = None) -> dict[str, int]:
    """Every pool file: schema, k distinct tools, one pool per split query, consistency with the
    cache it came from (when that cache is on this machine), and the oracle manifest.
    Returns {path relative to the pools directory: n pools}."""
    k = base["k"]
    pools_dir = data_path("pools", base) if pools_dir is None else Path(pools_dir)
    files = sorted(pools_dir.glob("retrieved/*/*/*.jsonl")) + sorted(
        pools_dir.glob("oracle/*.jsonl")
    )
    if not files:
        raise FileNotFoundError(f"no pool files under {pools_dir}")
    if (pools_dir / "oracle").is_dir():
        verify_manifest(pools_dir / "oracle")
    split_rows = _load_splits(base, sorted({p.stem for p in files}))
    counts: dict[str, int] = {}
    rankings: dict[Path, dict[str, list[CacheRow]]] = {}
    for path in files:
        rows = read_jsonl(path, PoolRow)
        validate_pools(rows, k)
        split = path.stem
        if {r.query_id for r in rows} != {q.query_id for q in split_rows[split]}:
            raise ValueError(f"{path}: pools do not cover exactly the {split} split")
        cache_file = (
            data_path("cache", base)
            / rows[0].source_retriever
            / f"{rows[0].source_index_view}.parquet"
        )
        if cache_file.is_file():
            if cache_file not in rankings:
                rankings[cache_file] = rankings_from_cache(read_parquet(cache_file, CacheRow))
            for r in rows:
                cached = [c.tool_id for c in rankings[cache_file][r.query_id][:k]]
                if [t.tool_id for t in r.retrieved_list] != cached:
                    raise ValueError(f"{path}: {r.query_id} does not match {cache_file}")
        counts[path.relative_to(pools_dir).as_posix()] = len(rows)
    return counts


# --- FP3 pilot -----------------------------------------------------------------------------


# PLAN.md §2: 10 dev queries per category (WS-A's `odtr data build --pilot-per-category`).
PILOT_PER_CATEGORY = 10


def pilot_query_ids(base: dict[str, Any]) -> tuple[list[str], str]:
    """Query IDs of the `pilot` split (S-2, from WS-A), checked to be dev queries, and where
    they came from. Only `query_id` is read, so this works before the contracts add `pilot`
    to `Split`. Until `pilot.jsonl` exists (it needs HO-0), the IDs come from WS-A's own
    `odtr.data.select_pilot` over dev, which is what `odtr data build` will write."""
    path = data_path("splits", base) / "pilot.jsonl"
    dev_rows = _load_splits(base, ["dev"])["dev"]
    if path.is_file():
        with path.open(encoding="utf-8") as f:
            ids = [json.loads(line)["query_id"] for line in f if line.strip()]
        source = "splits/pilot.jsonl"
    else:
        from odtr.data import select_pilot

        typer.echo(f"note: {path} not found (needs HO-0); using odtr.data.select_pilot")
        ids = [r.query_id for r in select_pilot(dev_rows, PILOT_PER_CATEGORY)]
        source = f"odtr.data.select_pilot(dev, {PILOT_PER_CATEGORY}); pilot.jsonl not written yet"
    dev = {q.query_id for q in dev_rows}
    if not ids or (outside := sorted(set(ids) - dev)):
        raise ValueError(f"pilot split must be a non-empty subset of dev; not in dev: {outside}")
    return ids, source


def pilot_tools(base: dict[str, Any]) -> dict[str, Any]:
    """Every tool the selector can see in the pilot: the candidates of every dev pool
    (retrieved and oracle) of a pilot query, plus each pilot query's labeled gold tool, which
    an oracle pool may inject. WS-A generates `d0_queries` and `dcon` for these tools."""
    pilot_ids, source = pilot_query_ids(base)
    ids = set(pilot_ids)
    pools_dir = data_path("pools", base)
    files = sorted(pools_dir.glob("retrieved/*/*/dev.jsonl")) + sorted(
        pools_dir.glob("oracle/dev.jsonl")
    )
    if not files:
        raise FileNotFoundError(f"no dev pools under {pools_dir}; build them first")
    tools = {q.labeled_tool_id for q in _load_splits(base, ["dev"])["dev"] if q.query_id in ids}
    for path in files:
        for row in read_jsonl(path, PoolRow):
            if row.query_id in ids:
                tools.update(row.candidates)
    return {
        "n_pilot_queries": len(ids),
        "pilot_source": source,
        "pools": [p.relative_to(pools_dir).as_posix() for p in files],
        "oracle_included": (pools_dir / "oracle" / "dev.jsonl").is_file(),
        "n_tools": len(tools),
        "tool_ids": sorted(tools),
    }


def export_pools(base: dict[str, Any], dest: Path, splits: list[str]) -> dict[str, int]:
    """Copy the chosen splits' retrieved pools, and the whole frozen oracle directory if it is
    built, to `dest` (DEC-13: pools are committed under results/pilot/data/pools/). Retrieved
    pools can go first, so BM25 runs need not wait for the dense embeddings. A different
    oracle freeze already at `dest` is never overwritten (Rule 2), unless the new one extends
    it with another split (`extend_manifest`)."""
    src = data_path("pools", base)
    oracle_src, oracle_dst = src / "oracle", dest / "oracle"
    has_oracle = (oracle_src / MANIFEST_NAME).is_file()
    if has_oracle:
        verify_manifest(oracle_src)
        if (oracle_dst / MANIFEST_NAME).is_file():
            old = json.loads((oracle_dst / MANIFEST_NAME).read_text(encoding="utf-8"))["digest"]
            new = json.loads((oracle_src / MANIFEST_NAME).read_text(encoding="utf-8"))
            if not _extends(new, old):
                raise FrozenError(f"{oracle_dst} holds a different frozen oracle pool (Rule 2)")
    else:
        typer.echo("note: no frozen oracle pool yet; exporting the retrieved pools only")
    for split in splits:
        for path in sorted(src.glob(f"retrieved/*/*/{split}.jsonl")):
            target = dest / path.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    if has_oracle:
        shutil.copytree(oracle_src, oracle_dst, dirs_exist_ok=True)
    return validate_all(base, dest)


# --- CLI ----------------------------------------------------------------------------------


@app.command("build")
def build(
    oracle_retriever: Annotated[
        str | None, typer.Option(help="DEC-3 retriever. Default: retrieval.oracle_retriever.")
    ] = None,
    split: SplitOption = None,
) -> None:
    """First build: retrieved pools for every cache, then the frozen oracle pools.
    Refuses once the oracle pools are frozen; use `build-retrieved` for new views and
    `build-oracle --split <split>` to add a split that is not frozen yet."""
    base = load_base()
    oracle_dir = data_path("pools", base) / "oracle"
    if (oracle_dir / MANIFEST_NAME).exists():
        raise FrozenError(
            f"{oracle_dir} is frozen; oracle pools are never rebuilt (Rule 2). "
            "Use `odtr pools build-retrieved` for retrieved pools, and "
            "`odtr pools build-oracle --split test` to add a split not frozen yet."
        )
    retriever = _oracle_retriever(oracle_retriever, base)
    write_retrieved(base, None, None, split)
    write_oracle(base, retriever, split)


@app.command("build-retrieved")
def build_retrieved(
    retriever: Annotated[list[str] | None, typer.Option(help="Repeatable. Default: all.")] = None,
    view: Annotated[list[str] | None, typer.Option(help="Repeatable. Default: all.")] = None,
    split: SplitOption = None,
) -> None:
    """(Re)write retrieved pools from the retrieval cache. Never touches the oracle pools."""
    write_retrieved(load_base(), retriever, view, split)


@app.command("build-oracle")
def build_oracle(
    oracle_retriever: Annotated[
        str | None, typer.Option(help="DEC-3 retriever. Default: retrieval.oracle_retriever.")
    ] = None,
    split: SplitOption = None,
) -> None:
    """Build and freeze the oracle pools from the DEC-3 retriever's d0 ranking. Each split is
    frozen once; a split not frozen yet joins under a new manifest that extends the old one."""
    base = load_base()
    write_oracle(base, _oracle_retriever(oracle_retriever, base), split)


@app.command("validate")
def validate(
    pools_dir: Annotated[
        Path | None, typer.Option(help="Pools directory. Default: $ODTR_DATA_ROOT/pools.")
    ] = None,
) -> None:
    """Check every pool file and the oracle manifest."""
    counts = validate_all(load_base(), pools_dir)
    for rel, n in counts.items():
        typer.echo(f"ok  {n:6d}  {rel}")
    typer.echo(f"{len(counts)} pool files valid")


@app.command("report")
def report() -> None:
    """Gold-injection rate per split and category, as a Markdown table for replication.md."""
    base = load_base()
    oracle_dir = data_path("pools", base) / "oracle"
    verify_manifest(oracle_dir)
    built = [s for s in POOL_SPLITS if (oracle_dir / f"{s}.jsonl").is_file()]
    categories = {q.query_id: q.category for qs in _load_splits(base, built).values() for q in qs}
    typer.echo("| Split | Group | Pools | Gold injected | Rate |\n|---|---|---|---|---|")
    for split in built:
        rates = injection_rates(read_jsonl(oracle_dir / f"{split}.jsonl", PoolRow), categories)
        for g, r in rates.items():
            typer.echo(f"| {split} | {g} | {r['n']} | {r['injected']} | {r['rate']:.1%} |")


@app.command("pilot-tools")
def pilot_tools_cmd(
    out: Annotated[Path, typer.Option(help="JSON file for WS-A.")] = PILOT_DIR / "pilot_tools.json",
) -> None:
    """Write the pilot tool list: every tool in a dev pool of a pilot query (TEAM.md §3).
    Rerun after the dense pools are built: they may add tools."""
    result = pilot_tools(load_base())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    typer.echo(
        f"{result['n_tools']} tools from {len(result['pools'])} pool files, "
        f"{result['n_pilot_queries']} pilot queries -> {out}"
    )


@app.command("export")
def export(
    dest: Annotated[Path, typer.Option(help="Destination.")] = PILOT_DIR / "data" / "pools",
    split: Annotated[
        list[str] | None,
        typer.Option("--split", help="dev or test (repeatable). Default: dev only."),
    ] = None,
) -> None:
    """Copy pools into the repo for committing (DEC-13): retrieved pools of the chosen splits
    (default: dev; pass `--split dev --split test` for both) and the frozen oracle directory,
    then validate the copy."""
    counts = export_pools(load_base(), dest, split or ["dev"])
    typer.echo(f"exported {len(counts)} pool files to {dest}; validated")
