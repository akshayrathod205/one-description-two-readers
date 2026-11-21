"""WS-A: raw loaders (PLAN.md Phase 1) and splits (Phase 2), on a tiny raw tree in the layout
of the real downloads (`docs/data_audit.md`)."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from typer.testing import CliRunner

from odtr import data
from odtr.cli import app
from odtr.contracts import QueryRow, SplitRow, ToolEqRow, ToolRow, read_jsonl, read_parquet

CATS = ("web", "code", "customized")


def _parquet(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), path)


def _tool_doc(i: int, cat: str) -> dict:
    return {"name": f"{cat}_tool_{i}", "description": f"Does thing {i} for {cat} — café"}


def make_raw(root: Path, n_tools: int = 4, n_single: int = 6) -> Path:
    """Per category: `n_tools` tools and `n_single` single-tool queries, plus one multi-tool
    query. Includes the quirks found in the audit: one Tool-REX document that is a JSON string
    wrapping malformed JSON, one string-valued `tags`, non-ASCII text, and a query
    `instruction`."""
    raw = root / "raw"
    for cat in CATS:
        docs = {f"{cat}_tool_{i}": _tool_doc(i, cat) for i in range(n_tools)}
        _parquet(
            raw / "toolret" / "tools" / cat / "tools-00000-of-00001.parquet",
            [{"id": k, "documentation": json.dumps(v)} for k, v in docs.items()],
        )
        rex = []
        for k, v in docs.items():
            if k.endswith("_0"):  # a string wrapping broken JSON, as in the real data
                broken = json.dumps(v)[:-1] + ', "example_usage": "query": "x"}'
                rex.append({"id": k, "documentation": json.dumps(broken)})
                continue
            tags: object = "single tag" if k.endswith("_1") else ["a", "b", " "]
            profile = {"function": f"fn {k}", "tags": tags}
            if k.endswith("_2"):
                profile |= {"when_to_use": "When X.", "limitation": "Not Y."}
            rex.append(
                {
                    "id": k,
                    "documentation": json.dumps(v | {"tool_profile": profile}, ensure_ascii=False),
                }
            )
        _parquet(raw / "toolrex" / "tools" / cat / "tools-00000-of-00001.parquet", rex)
        queries = [
            {
                "id": f"{cat}_query_{j}",
                "query": f"please do {j} in {cat}",
                "instruction": "Given a task, retrieve the gold tool.",
                "labels": json.dumps(
                    [{"id": f"{cat}_tool_{j % n_tools}", "doc": {}, "relevance": 1}]
                ),
                "category": cat,
            }
            for j in range(n_single)
        ]
        queries.append(
            {
                "id": f"{cat}_query_multi",
                "query": "two things",
                "instruction": "x",
                "labels": json.dumps(
                    [
                        {"id": f"{cat}_tool_0", "doc": {}, "relevance": 1},
                        {"id": f"{cat}_tool_1", "doc": {}, "relevance": 1},
                        {"id": f"{cat}_tool_2", "doc": {}, "relevance": 0},
                    ]
                ),
                "category": cat,
            }
        )
        _parquet(
            raw / "toolret" / "queries" / f"src-{cat}" / "queries-00000-of-00001.parquet", queries
        )
    return raw


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    return make_raw(tmp_path)


# --- Loaders ----------------------------------------------------------------------------------


def test_decode_doc_is_strict() -> None:
    doc = {"name": "x"}
    assert data.decode_doc(json.dumps(doc)) == doc
    with pytest.raises(data.DataError):
        data.decode_doc(json.dumps([1, 2]))
    with pytest.raises(data.DataError):
        data.decode_doc(json.dumps(json.dumps(doc)))


def test_decode_toolrex_doc() -> None:
    doc = {"name": "x", "tool_profile": {"function": "f"}}
    assert data.decode_toolrex_doc(json.dumps(doc)) == doc
    assert data.decode_toolrex_doc(json.dumps(json.dumps(doc))) == doc  # wrapped valid JSON
    assert data.decode_toolrex_doc(json.dumps('{"name": "x", "a": "b": "c"}')) is None
    assert data.decode_toolrex_doc(json.dumps([1])) is None


def test_load_tools(raw: Path) -> None:
    tools = data.load_tools(raw / "toolret" / "tools")
    assert len(tools) == 12
    t = next(t for t in tools if t.tool_id == "web_tool_1")
    assert t.name == "web_tool_1" and t.category == "web"
    assert t.source == "web"  # ID prefix before "_tool_"
    # d0 uses Tool-REX's serialization: no ASCII escaping (DEC-7).
    assert "café" in t.d0_text and json.loads(t.d0_text) == _tool_doc(1, "web")
    assert json.loads(t.documentation) == _tool_doc(1, "web")


def test_load_tools_rejects_duplicate_ids(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = raw / "toolret" / "tools" / "code" / "tools-00000-of-00001.parquet"
    _parquet(path, [{"id": "web_tool_1", "documentation": json.dumps({"name": "dup"})}])
    with pytest.raises(data.DataError, match="duplicate"):
        data.load_tools(raw / "toolret" / "tools")


def test_load_tools_empty_name_falls_back_to_id(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = raw / "toolret" / "tools" / "code" / "tools-00000-of-00001.parquet"
    _parquet(path, [{"id": "c1", "documentation": json.dumps({"name": "  ", "description": "d"})}])
    tool = next(t for t in data.load_tools(raw / "toolret" / "tools") if t.tool_id == "c1")
    assert tool.name == "c1"
    assert json.loads(tool.d0_text)["name"] == "  "  # document text unchanged


def test_load_toolrex_maps_fields(raw: Path) -> None:
    tools = data.load_tools(raw / "toolret" / "tools")
    rex = {r.tool_id: r for r in data.load_toolrex(raw / "toolrex" / "tools", tools)}
    assert [r for r in rex] == [t.tool_id for t in tools]  # one row per tool, catalog order
    none = rex["web_tool_0"]  # malformed document: no usable profile
    assert (none.function_desc, none.tags, none.when_to_use, none.limitations) == (None,) * 4
    assert none.expanded_doc is None
    assert rex["web_tool_1"].tags == ["single tag"]  # str tags become a list
    assert rex["web_tool_3"].tags == ["a", "b"]  # blank tags dropped
    full = rex["web_tool_2"]
    assert full.function_desc == "fn web_tool_2"
    assert (full.when_to_use, full.limitations) == ("When X.", "Not Y.")
    assert "tool_profile" in json.loads(full.expanded_doc)
    assert rex["web_tool_3"].when_to_use is None and rex["web_tool_3"].limitations is None


def test_load_toolrex_rejects_changed_document(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = raw / "toolrex" / "tools" / "web" / "tools-00000-of-00001.parquet"
    rows = pq.read_table(path).to_pylist()
    doc = json.loads(rows[1]["documentation"]) | {"description": "something else"}
    rows[1]["documentation"] = json.dumps(doc)
    _parquet(path, rows)
    tools = data.load_tools(raw / "toolret" / "tools")
    with pytest.raises(data.DataError, match="differs from ToolRet"):
        data.load_toolrex(raw / "toolrex" / "tools", tools)


def test_load_toolrex_rejects_missing_tool(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = raw / "toolrex" / "tools" / "web" / "tools-00000-of-00001.parquet"
    _parquet(path, pq.read_table(path).to_pylist()[1:])
    tools = data.load_tools(raw / "toolret" / "tools")
    with pytest.raises(data.DataError, match="no Tool-REX row"):
        data.load_toolrex(raw / "toolrex" / "tools", tools)


def test_load_queries(raw: Path) -> None:
    tools = data.load_tools(raw / "toolret" / "tools")
    rows, excluded = data.load_queries(raw / "toolret" / "queries", {t.tool_id for t in tools})
    queries = {q.query_id: q for q in rows}
    assert len(queries) == 21 and excluded == []
    assert queries["code_query_2"].gold_tool_ids == ["code_tool_2"]
    # relevance 0 is not gold; label order is kept
    assert queries["web_query_multi"].gold_tool_ids == ["web_tool_0", "web_tool_1"]
    # the instruction is dropped: it was generated with the gold tools (FP2)
    assert "instruction" not in QueryRow.model_fields
    assert "retrieve the gold tool" not in queries["code_query_2"].text


def test_load_queries_excludes_empty_text(tmp_path: Path) -> None:
    raw = make_raw(tmp_path)
    path = raw / "toolret" / "queries" / "src-web" / "queries-00000-of-00001.parquet"
    rows = pq.read_table(path).to_pylist()
    rows[0]["query"] = "  "
    _parquet(path, rows)
    tools = data.load_tools(raw / "toolret" / "tools")
    queries, excluded = data.load_queries(raw / "toolret" / "queries", {t.tool_id for t in tools})
    assert excluded == [rows[0]["id"]]
    assert rows[0]["id"] not in {q.query_id for q in queries}


def test_load_queries_rejects_unknown_label(raw: Path) -> None:
    with pytest.raises(data.DataError, match="not in the catalog"):
        data.load_queries(raw / "toolret" / "queries", {"web_tool_0"})


# --- Splits -----------------------------------------------------------------------------------


def _queries(n_per_cat: int = 40) -> list[QueryRow]:
    out = []
    for cat in CATS:
        out += [
            QueryRow(
                query_id=f"{cat}_q{j}", text=f"q {j}", category=cat, gold_tool_ids=[f"{cat}_t{j}"]
            )
            for j in range(n_per_cat)
        ]
        out.append(
            QueryRow(query_id=f"{cat}_multi", text="m", category=cat, gold_tool_ids=["a", "b"])
        )
    return out


def test_allocate() -> None:
    assert data.allocate(200, ["web", "code", "customized"]) == {
        "code": 67,
        "customized": 67,
        "web": 66,
    }
    assert sum(data.allocate(200, list(CATS)).values()) == 200
    assert data.allocate(3, list(CATS)) == dict.fromkeys(["code", "customized", "web"], 1)


def test_splits_counts_disjoint_and_single_tool() -> None:
    api = data.allocate(20, list(CATS))
    splits = data.make_splits(_queries(), [], 6983, 5, 10, api)
    for cat in CATS:
        assert sum(r.category == cat for r in splits["dev"]) == 5
        assert sum(r.category == cat for r in splits["test"]) == 10
        assert sum(r.category == cat for r in splits["api_subset"]) == api[cat]
    dev, test = {r.query_id for r in splits["dev"]}, {r.query_id for r in splits["test"]}
    assert not dev & test
    assert {r.query_id for r in splits["api_subset"]} <= test
    assert not any("multi" in r.query_id for rows in splits.values() for r in rows)
    for rows in splits.values():
        for r in rows:
            assert r.gold_ids == [r.labeled_tool_id] and not r.tooleq_covered


def test_splits_deterministic_and_seed_dependent() -> None:
    def ids(seed: int) -> list[str]:
        return [r.query_id for r in data.make_splits(_queries(), [], seed, 5, 10, 3)["dev"]]

    assert ids(6983) == ids(6983)
    assert ids(6983) != ids(1)


def test_splits_use_tooleq_when_present() -> None:
    eq = [ToolEqRow(query_id="web_q0", equivalent_tool_ids=["web_t0", "web_t99"])]
    splits = data.make_splits(_queries(), eq, 6983, 40, 0, 0)
    row = next(r for r in splits["dev"] if r.query_id == "web_q0")
    assert row.gold_ids == ["web_t0", "web_t99"] and row.tooleq_covered


def test_splits_reject_too_few_queries() -> None:
    with pytest.raises(ValueError, match="need"):
        data.make_splits(_queries(10), [], 6983, 5, 10, 1)


def test_select_pilot_is_seeded_head_of_dev() -> None:
    dev = data.make_splits(_queries(), [], 6983, 12, 10, 1)["dev"]
    pilot = data.select_pilot(dev, 10)
    assert len(pilot) == 30
    for cat in CATS:
        cat_dev = [r.query_id for r in dev if r.category == cat]
        assert [r.query_id for r in pilot if r.category == cat] == cat_dev[:10]
    assert pilot == data.select_pilot(dev, 10)
    with pytest.raises(ValueError, match="pilot needs"):
        data.select_pilot(dev, 13)


def test_check_catalog() -> None:
    tools = [ToolRow(tool_id="t1", name="n", category="web", d0_text="d")]
    q = [QueryRow(query_id="q", text="x", category="web", gold_tool_ids=["t2"])]
    with pytest.raises(data.DataError, match="not in the catalog"):
        data.check_catalog(tools, q, [])


# --- CLI end to end ----------------------------------------------------------------------------


def test_build_from_raw(tmp_path: Path) -> None:
    root = tmp_path / "root"
    make_raw(root, n_tools=4, n_single=8)
    args = [
        "data",
        "build",
        "--dev-per-category",
        "3",
        "--test-per-category",
        "4",
        "--api-total",
        "5",
    ]
    args += ["--pilot-per-category", "2"]
    result = CliRunner().invoke(app, args, env={"ODTR_DATA_ROOT": str(root)})
    assert result.exit_code == 0, result.output
    processed = root / "processed"
    assert len(read_parquet(processed / "tools.parquet", ToolRow)) == 12
    assert read_parquet(processed / "tooleq.parquet", ToolEqRow) == []
    dev = read_jsonl(root / "splits" / "dev.jsonl", SplitRow)
    api = read_jsonl(root / "splits" / "api_subset.jsonl", SplitRow)
    assert len(dev) == 9 and len(api) == 5
    assert (root / "splits" / "MANIFEST.json").exists()
    rerun = CliRunner().invoke(app, args, env={"ODTR_DATA_ROOT": str(root)})
    assert rerun.exit_code != 0  # write-once
