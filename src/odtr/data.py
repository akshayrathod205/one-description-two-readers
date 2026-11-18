"""Processed data (S-1) and splits (S-2). Owner: WS-A. PLAN.md Phases 1 and 2.

Raw inputs, under `$ODTR_DATA_ROOT/raw/` (sources and hashes in `docs/data_audit.md`):

- `toolret/tools/{web,code,customized}/*.parquet`: the ToolRet catalog (view `d0`).
- `toolret/queries/<source>/*.parquet`: the ToolRet queries.
- `toolrex/tools/{web,code,customized}/*.parquet`: the same tools, each ToolRet document with a
  `tool_profile` object added (Tool-REX, released as `Lux1997/Tool-REX-Tools`).

ToolEQ has no public release (audit Q4), so `tooleq.parquet` is written empty: no query is
covered, and every gold set is the labeled tool alone.

`build --source DIR` instead reads S-1 rows from JSONL (the fixtures in `tests/fixtures/`), so the
fixture pipeline runs without raw data.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any, get_args

import typer

from odtr.config import data_path, load_base
from odtr.contracts import (
    QueryRow,
    Split,
    SplitRow,
    ToolEqRow,
    ToolRexRow,
    ToolRow,
    read_jsonl,
    write_jsonl,
    write_parquet,
)
from odtr.manifest import MANIFEST_NAME, write_manifest

app = typer.Typer(help="Processed data (S-1) and splits (S-2).", no_args_is_help=True)

CATEGORIES = ("web", "code", "customized")
# Written next to the S-1 files: where the processed data came from ("raw" or "fixtures").
# `views build` writes placeholder generated views only for fixture data.
BUILD_INFO = "BUILD.json"

# Tool-REX's names for the four profile fields, mapped to the S-1 column names.
PROFILE_FIELDS = {
    "function": "function_desc",
    "tags": "tags",
    "when_to_use": "when_to_use",
    "limitation": "limitations",
}


class DataError(ValueError):
    """Raw data does not match what the audit established."""


# --- Raw readers ------------------------------------------------------------------------------


def _read_rows(paths: Iterable[Path]) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    rows: list[dict[str, Any]] = []
    for path in paths:
        rows.extend(pq.read_table(path).to_pylist())
    return rows


def _category_files(root: Path, category: str) -> list[Path]:
    files = sorted((root / category).glob("*.parquet"))
    if not files:
        raise DataError(f"no parquet files in {root / category}")
    return files


def decode_doc(raw: str) -> dict[str, Any]:
    """Parse a ToolRet `documentation` string, which must be a JSON object."""
    value: Any = json.loads(raw)
    if not isinstance(value, dict):
        raise DataError(f"documentation is {type(value).__name__}, not an object")
    return value


def decode_toolrex_doc(raw: str) -> dict[str, Any] | None:
    """Parse a Tool-REX `documentation` string, or return None if it is unusable. Eleven
    Tool-REX documents are a JSON string wrapping malformed JSON (audit §3): the generated
    profile broke the document, so neither can be recovered. A string that wraps valid JSON
    is unwrapped."""
    value: Any = json.loads(raw)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def serialize_doc(doc: dict[str, Any]) -> str:
    """The text of a tool document, as indexed and shown. Matches Tool-REX's released
    serialization (`json.dumps` without ASCII escaping, audit Q3 / DEC-7), so `d0` and every
    Tool-REX-derived view differ only in content, never in escaping."""
    return json.dumps(doc, ensure_ascii=False)


def load_tools(root: Path) -> list[ToolRow]:
    """ToolRet catalog. `d0_text` is the tool's JSON document; `name` is its `name` field,
    stripped. Two ToolRet tools have an empty name (audit Q6); they fall back to their tool ID,
    and the document text is left unchanged.
    Raw extra columns: `source` (the dataset prefix of the ID) and `documentation` (verbatim)."""
    tools: list[ToolRow] = []
    seen: set[str] = set()
    for category in CATEGORIES:
        for row in _read_rows(_category_files(root, category)):
            tool_id = row["id"]
            if tool_id in seen:
                raise DataError(f"duplicate tool ID {tool_id}")
            seen.add(tool_id)
            doc = decode_doc(row["documentation"])
            name = str(doc.get("name") or "").strip() or tool_id
            tools.append(
                ToolRow(
                    tool_id=tool_id,
                    name=name,
                    category=category,
                    d0_text=serialize_doc(doc),
                    source=tool_id.rsplit("_tool_", 1)[0],
                    documentation=row["documentation"],
                )
            )
    return tools


def _clean_profile_value(field: str, value: Any) -> str | list[str] | None:
    if field == "tags":
        if isinstance(value, str):  # one tool has a string instead of a list (audit §3)
            value = [value]
        tags = [str(t).strip() for t in value or [] if str(t).strip()]
        return tags or None
    text = str(value).strip() if value is not None else ""
    return text or None


def load_toolrex(root: Path, tools: list[ToolRow]) -> list[ToolRexRow]:
    """Tool-REX profiles, one row per catalog tool. A tool with no usable profile (audit §3:
    eleven malformed documents) gets all fields None, so every Tool-REX view falls back to `d0`
    for it. Asserts that each Tool-REX document, minus its `tool_profile`, is the ToolRet
    document, so the profile describes the same tool."""
    by_id = {t.tool_id: t for t in tools}
    rows: dict[str, ToolRexRow] = {}
    for category in CATEGORIES:
        for row in _read_rows(_category_files(root, category)):
            tool_id = row["id"]
            tool = by_id.get(tool_id)
            if tool is None:
                raise DataError(f"Tool-REX tool {tool_id} is not in the ToolRet catalog")
            if tool.category != category:
                raise DataError(
                    f"Tool-REX puts {tool_id} in {category}, ToolRet in {tool.category}"
                )
            doc = decode_toolrex_doc(row["documentation"]) or {}
            profile = doc.pop("tool_profile", None)
            if profile is not None and doc != json.loads(tool.d0_text):
                raise DataError(
                    f"Tool-REX document for {tool_id} differs from ToolRet beyond its profile"
                )
            profile = profile or {}
            fields = {
                ours: _clean_profile_value(theirs, profile.get(theirs))
                for theirs, ours in PROFILE_FIELDS.items()
            }
            rows[tool_id] = ToolRexRow(
                tool_id=tool_id,
                expanded_doc=row["documentation"] if profile else None,
                **fields,
            )
    missing = set(by_id) - set(rows)
    if missing:
        raise DataError(
            f"{len(missing)} catalog tools have no Tool-REX row, e.g. {sorted(missing)[:3]}"
        )
    return [rows[t.tool_id] for t in tools]


def load_queries(root: Path, tool_ids: set[str]) -> tuple[list[QueryRow], list[str]]:
    """ToolRet queries, and the IDs of queries excluded because their text is empty (audit
    §4: one, `mnms_query_17`; it can be neither retrieved nor shown to a selector).
    `gold_tool_ids` are the label IDs with relevance > 0, in label order. The `instruction`
    field is dropped: ToolRet generated it with access to the gold tools, so it would leak the
    label into the query (FP2)."""
    files = sorted(root.glob("*/*.parquet"))
    if not files:
        raise DataError(f"no query parquet files under {root}")
    queries: list[QueryRow] = []
    excluded: list[str] = []
    seen: set[str] = set()
    for row in _read_rows(files):
        query_id = row["id"]
        if query_id in seen:
            raise DataError(f"duplicate query ID {query_id}")
        seen.add(query_id)
        text = (row["query"] or "").strip()
        if not text:
            excluded.append(query_id)
            continue
        gold: list[str] = []
        for label in json.loads(row["labels"]):
            if label.get("relevance", 0) > 0 and label["id"] not in gold:
                gold.append(label["id"])
        if not gold:
            raise DataError(f"query {query_id} has no relevant label")
        unknown = [g for g in gold if g not in tool_ids]
        if unknown:
            raise DataError(f"query {query_id} labels tools not in the catalog: {unknown}")
        queries.append(
            QueryRow(query_id=query_id, text=text, category=row["category"], gold_tool_ids=gold)
        )
    return queries, excluded


def load_raw(
    raw: Path,
) -> tuple[list[ToolRow], list[ToolRexRow], list[QueryRow], list[ToolEqRow], list[str]]:
    """S-1 rows from the raw downloads, plus the IDs of excluded queries."""
    tools = load_tools(raw / "toolret" / "tools")
    toolrex = load_toolrex(raw / "toolrex" / "tools", tools)
    queries, excluded = load_queries(raw / "toolret" / "queries", {t.tool_id for t in tools})
    return tools, toolrex, queries, [], excluded


# --- Splits -----------------------------------------------------------------------------------


def _seeded_order(seed: int, query_id: str) -> str:
    return hashlib.sha256(f"{seed}:{query_id}".encode()).hexdigest()


def allocate(total: int, categories: list[str]) -> dict[str, int]:
    """Split `total` across categories as evenly as possible; the remainder goes to the first
    categories in sorted order (200 over three → code 67, customized 67, web 66)."""
    base, extra = divmod(total, len(categories))
    return {c: base + (1 if i < extra else 0) for i, c in enumerate(sorted(categories))}


def make_splits(
    queries: list[QueryRow],
    tooleq: list[ToolEqRow],
    seed: int,
    dev_per_category: int,
    test_per_category: int,
    api_per_category: dict[str, int] | int,
) -> dict[str, list[SplitRow]]:
    """Single-tool queries only, stratified by category. Within a category, queries are ordered
    by a seeded hash of the query ID; dev takes the first block and test the next, so they are
    disjoint. `api_subset` is the head of each category's test block, a fixed subset of test."""
    equivalents = {r.query_id: r.equivalent_tool_ids for r in tooleq}
    by_cat: dict[str, list[QueryRow]] = defaultdict(list)
    for q in queries:
        if len(q.gold_tool_ids) == 1:
            by_cat[q.category].append(q)
    if isinstance(api_per_category, int):
        api_per_category = dict.fromkeys(by_cat, api_per_category)
    splits: dict[str, list[SplitRow]] = {"dev": [], "test": [], "api_subset": []}
    for cat in sorted(by_cat):
        pool = sorted(by_cat[cat], key=lambda q: _seeded_order(seed, q.query_id))
        need = dev_per_category + test_per_category
        if len(pool) < need:
            raise ValueError(f"category {cat}: {len(pool)} single-tool queries, need {need}")
        dev = pool[:dev_per_category]
        test = pool[dev_per_category:need]
        n_api = api_per_category.get(cat, 0)
        if n_api > len(test):
            raise ValueError(f"category {cat}: api_subset of {n_api} exceeds test ({len(test)})")
        for name, members in (("dev", dev), ("test", test), ("api_subset", test[:n_api])):
            for q in members:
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


def select_pilot(dev: list[SplitRow], per_category: int) -> list[SplitRow]:
    """The `pilot` split (PLAN.md §2): the first `per_category` dev queries of each category in
    dev's seeded order. A fixed subset of dev, so pilot runs read the dev pools, filtered.
    Returns the chosen dev rows unchanged; `pilot_rows` relabels them."""
    by_cat: dict[str, list[SplitRow]] = defaultdict(list)
    for row in dev:
        by_cat[row.category].append(row)
    chosen: list[SplitRow] = []
    for cat in sorted(by_cat):
        if len(by_cat[cat]) < per_category:
            raise ValueError(
                f"category {cat}: {len(by_cat[cat])} dev queries, pilot needs {per_category}"
            )
        chosen.extend(by_cat[cat][:per_category])
    return chosen


def pilot_rows(dev: list[SplitRow], per_category: int) -> list[SplitRow]:
    """`select_pilot` relabeled as split `pilot`. Needs `pilot` in `contracts.Split` (HO-0)."""
    return [
        SplitRow.model_validate({**r.model_dump(), "split": "pilot"})
        for r in select_pilot(dev, per_category)
    ]


# --- Writing ----------------------------------------------------------------------------------


def _write_empty_tooleq(path: Path) -> None:
    """`write_parquet` refuses empty seams; ToolEQ is legitimately empty (audit Q4)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    schema = pa.schema([("query_id", pa.string()), ("equivalent_tool_ids", pa.list_(pa.string()))])
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(schema.empty_table(), path)


def check_catalog(tools: list[ToolRow], queries: list[QueryRow], tooleq: list[ToolEqRow]) -> None:
    tool_ids = {t.tool_id for t in tools}
    if len(tool_ids) != len(tools):
        raise DataError("tool IDs are not unique")
    unknown = {g for q in queries for g in q.gold_tool_ids} - tool_ids
    unknown |= {t for r in tooleq for t in r.equivalent_tool_ids} - tool_ids
    if unknown:
        raise DataError(f"gold or equivalent tool IDs not in the catalog: {sorted(unknown)[:10]}")


@app.command("build")
def build(
    source: Annotated[
        Path | None,
        typer.Option(
            help="Read S-1 rows from JSONL in this directory instead of raw data (fixtures)."
        ),
    ] = None,
    dev_per_category: Annotated[int, typer.Option()] = 100,
    test_per_category: Annotated[int, typer.Option()] = 200,
    api_per_category: Annotated[
        int | None, typer.Option(help="Per category; default spreads --api-total evenly.")
    ] = None,
    api_total: Annotated[int, typer.Option()] = 200,
    pilot_per_category: Annotated[int, typer.Option()] = 10,
) -> None:
    """Write data/processed/*.parquet and data/splits/*.jsonl with a manifest."""
    excluded: list[str] = []
    if source is not None:
        tools = read_jsonl(source / "tools.jsonl", ToolRow)
        toolrex = read_jsonl(source / "toolrex.jsonl", ToolRexRow)
        queries = read_jsonl(source / "queries.jsonl", QueryRow)
        tooleq = read_jsonl(source / "tooleq.jsonl", ToolEqRow)
    else:
        tools, toolrex, queries, tooleq, excluded = load_raw(data_path("raw"))
    check_catalog(tools, queries, tooleq)
    if excluded:
        typer.echo(f"excluded {len(excluded)} queries with empty text: {', '.join(excluded)}")

    splits_dir = data_path("splits")
    if (splits_dir / MANIFEST_NAME).exists():
        raise FileExistsError(f"{splits_dir} is already built; delete it by hand to rebuild")

    processed = data_path("processed")
    write_parquet(processed / "tools.parquet", tools)
    write_parquet(processed / "toolrex.parquet", toolrex)
    write_parquet(processed / "queries.parquet", queries)
    if tooleq:
        write_parquet(processed / "tooleq.parquet", tooleq)
    else:
        _write_empty_tooleq(processed / "tooleq.parquet")
    info = {"source": "fixtures" if source is not None else "raw", "excluded_queries": excluded}
    (processed / BUILD_INFO).write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")

    has_pilot = "pilot" in get_args(Split)
    if not has_pilot and pilot_per_category:
        typer.echo(
            "warning: contracts.Split has no 'pilot' yet (HO-0, WS-0); pilot.jsonl not written"
        )
    categories = sorted({q.category for q in queries if len(q.gold_tool_ids) == 1})
    api = api_per_category if api_per_category is not None else allocate(api_total, categories)
    seed = load_base()["global_seed"]
    splits = make_splits(queries, tooleq, seed, dev_per_category, test_per_category, api)
    if has_pilot and pilot_per_category:
        splits["pilot"] = pilot_rows(splits["dev"], pilot_per_category)
    for name, rows in splits.items():
        write_jsonl(splits_dir / f"{name}.jsonl", rows)
    digest = write_manifest(splits_dir)
    counts = {k: len(v) for k, v in splits.items()}
    typer.echo(f"processed: {len(tools)} tools, {len(queries)} queries; splits {counts}")
    typer.echo(f"splits manifest sha256:{digest}")
