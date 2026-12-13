"""WS-A: description views (PLAN.md Phase 3). Static views per DEC-7 and DEC-8, Rule 8 with the
pilot exception, and generation with the Rule 3 guard, against a mocked client."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from odtr import views as V
from odtr.cli import app
from odtr.config import REPO_ROOT, load_base
from odtr.contracts import (
    RunRecord,
    SplitRow,
    ToolRexRow,
    ToolRow,
    ViewRow,
    read_jsonl,
    read_parquet,
    write_parquet,
)
from odtr.data import serialize_doc

FIXTURES = Path(__file__).parent / "fixtures"
CFG = load_base()["views"]
GEN = CFG["generation"]


def _tool(i: int, **doc: object) -> ToolRow:
    body = {"name": f"tool_{i}", "description": f"Does thing {i} — naïve"} | doc
    return ToolRow(tool_id=f"t{i}", name=f"tool_{i}", category="web", d0_text=serialize_doc(body))


def _rex(i: int, **fields: object) -> ToolRexRow:
    base = dict.fromkeys(("function_desc", "tags", "when_to_use", "limitations"))
    return ToolRexRow(tool_id=f"t{i}", **(base | fields))


TOOLS = [_tool(1, parameters={"q": "string"}), _tool(2), _tool(3)]
REX = [
    _rex(
        1,
        function_desc="Finds things.",
        tags=["find", "search"],
        when_to_use="When lost.",
        limitations="Not for people.",
    ),
    _rex(2, function_desc="Counts.", tags=["count"]),
    _rex(3),  # no usable profile
]


@pytest.fixture
def static() -> dict[str, list[ViewRow]]:
    return V.build_static_views(TOOLS, REX, CFG)


def _text(views: dict[str, list[ViewRow]], view_id: str, tool_id: str) -> str:
    return next(r.text for r in views[view_id] if r.tool_id == tool_id)


# --- Static views (DEC-7) ---------------------------------------------------------------------


def test_static_views_follow_dec7(static: dict[str, list[ViewRow]]) -> None:
    assert set(static) == set(V.STATIC_VIEWS)
    d0 = json.loads(_text(static, "d0", "t1"))
    full = json.loads(_text(static, "dfull", "t1"))
    assert list(full) == [*d0, "tool_profile"]  # d0 keys, then the profile at the end
    assert full["tool_profile"] == {
        "function": "Finds things.",
        "tags": ["find", "search"],
        "when_to_use": "When lost.",
        "limitation": "Not for people.",
    }
    assert json.loads(_text(static, "d0_func", "t1"))["tool_profile"] == {
        "function": "Finds things."
    }
    assert json.loads(_text(static, "d0_tags", "t1"))["tool_profile"] == {
        "tags": ["find", "search"]
    }
    assert list(json.loads(_text(static, "d0_whenlim", "t1"))["tool_profile"]) == [
        "when_to_use",
        "limitation",
    ]
    assert "naïve" in _text(static, "dfull", "t1")  # no ASCII escaping (DEC-7)


def test_missing_fields_fall_back_to_d0(static: dict[str, list[ViewRow]]) -> None:
    assert _text(static, "d0_whenlim", "t2") == _text(static, "d0", "t2")  # t2 has neither field
    for view_id in ("d0_func", "d0_tags", "d0_whenlim", "dfull", "d0_pad"):
        assert _text(static, view_id, "t3") == _text(static, "d0", "t3")  # no profile at all


def test_dfull_reproduces_released_toolrex_document() -> None:
    """DEC-7: d0 + full profile, serialized our way, equals Tool-REX's released string."""
    doc = {"name": "x", "description": "é"}
    prof = {"function": "f", "tags": ["a"]}
    released = json.dumps(doc | {"tool_profile": prof}, ensure_ascii=False)
    tool = ToolRow(tool_id="t", name="x", category="web", d0_text=serialize_doc(doc))
    rex = ToolRexRow(tool_id="t", function_desc="f", tags=["a"], when_to_use=None, limitations=None)
    assert _text(V.build_static_views([tool], [rex], CFG), "dfull", "t") == released


def test_views_use_released_profile_verbatim() -> None:
    """The S-1 columns are cleaned; views use the released profile so dfull stays byte-identical
    (8 real tools have an empty limitation, a string tag, or a leading space)."""
    doc = {"name": "x", "description": "d"}
    prof = {"function": " Write reports", "tags": "array", "limitation": ""}
    released = json.dumps(doc | {"tool_profile": prof}, ensure_ascii=False)
    tool = ToolRow(tool_id="t", name="x", category="web", d0_text=serialize_doc(doc))
    rex = ToolRexRow(
        tool_id="t",
        function_desc="Write reports",
        tags=["array"],
        when_to_use=None,
        limitations=None,
        expanded_doc=released,
    )
    views = V.build_static_views([tool], [rex], CFG)
    assert _text(views, "dfull", "t") == released
    assert json.loads(_text(views, "d0_func", "t"))["tool_profile"] == {
        "function": " Write reports"
    }


def test_profile_rejects_unknown_field() -> None:
    with pytest.raises(ValueError, match="unknown profile fields"):
        V.profile(REX[0], ["functions"])


# --- Padding (DEC-8) --------------------------------------------------------------------------


def test_pad_matches_dfull_length_exactly(static: dict[str, list[ViewRow]]) -> None:
    pad = {r.tool_id: r for r in static["d0_pad"]}
    full = {r.tool_id: r for r in static["dfull"]}
    for tool_id, row in pad.items():
        assert row.n_words == full[tool_id].n_words
    doc = json.loads(pad["t1"].text)
    assert list(doc) == [*json.loads(_text(static, "d0", "t1")), CFG["padding"]["key"]]
    filler = set(CFG["padding"]["filler"].split())
    assert set(doc[CFG["padding"]["key"]].split()) <= filler  # only neutral filler words


def test_pad_is_deterministic() -> None:
    a = V.build_static_views(TOOLS, REX, CFG)["d0_pad"]
    b = V.build_static_views(TOOLS, REX, CFG)["d0_pad"]
    assert a == b


@pytest.mark.parametrize("extra", [2, 3, 7, 40, 401])
def test_pad_to_hits_any_reachable_target(extra: int) -> None:
    tool = _tool(9)
    target = V.n_words(tool.d0_text) + extra
    assert V.n_words(V.pad_to(tool, target, "padding", "a b c")) == target


def test_pad_to_shorter_target_returns_d0() -> None:
    tool = _tool(9)
    assert V.pad_to(tool, V.n_words(tool.d0_text), "padding", "a b") == tool.d0_text


def test_plain_text_d0_still_works() -> None:
    """The test fixtures have plain-text d0; profiles are appended as JSON."""
    tool = ToolRow(tool_id="p", name="p", category="web", d0_text="Plain text doc.")
    rex = ToolRexRow(tool_id="p", function_desc="f", tags=None, when_to_use=None, limitations=None)
    views = V.build_static_views([tool], [rex], CFG)
    assert _text(views, "dfull", "p").startswith("Plain text doc. {")
    assert views["d0_pad"][0].n_words == views["dfull"][0].n_words


# --- Rule 8 and the pilot exception ------------------------------------------------------------


def test_rule8_full_views_must_match(static: dict[str, list[ViewRow]]) -> None:
    assert V.check_views(static) == dict.fromkeys(V.STATIC_VIEWS, 3)
    broken = dict(static)
    broken["d0_tags"] = static["d0_tags"][:2]
    with pytest.raises(ValueError, match="Rule 8"):
        V.check_views(broken)


def test_rule8_pilot_exception_allows_subset(static: dict[str, list[ViewRow]]) -> None:
    sub = {"dcon": [static["d0"][0]]}
    assert V.check_views(static | sub, partial=["dcon"])["dcon"] == 1
    with pytest.raises(ValueError, match="Rule 8"):
        V.check_views(static | sub)  # without the exception, a subset fails


def test_rule8_pilot_exception_still_checks_names(static: dict[str, list[ViewRow]]) -> None:
    renamed = [ViewRow(tool_id="t1", name="other", text="x", n_words=1)]
    with pytest.raises(ValueError, match="Rule 8"):
        V.check_views(static | {"dcon": renamed}, partial=["dcon"])


def test_rule8_rejects_empty_text(static: dict[str, list[ViewRow]]) -> None:
    blank = [ViewRow.model_construct(tool_id="t1", name="tool_1", text=" ", n_words=1)]
    with pytest.raises(ValueError, match="empty"):
        V.check_views(static | {"dcon": blank}, partial=["dcon"])


def test_stats_table(static: dict[str, list[ViewRow]]) -> None:
    table = V.stats_table(static)
    assert table.splitlines()[0].startswith("| View |")
    assert "`d0_pad`" in table


# --- Generation and Rule 3 ---------------------------------------------------------------------


def _split(qid: str, text: str, split: str = "dev") -> SplitRow:
    return SplitRow(
        query_id=qid,
        split=split,
        category="web",
        text=text,
        labeled_tool_id="t1",
        gold_ids=["t1"],
        tooleq_covered=False,
    )


GUARD = V.LeakGuard([_split("web_query_7", "Please book me a flight to Lisbon tomorrow")])


def test_prompts_exist_and_take_only_the_tool_document() -> None:
    for view_id in ("d0_queries", "dcon"):
        template = (REPO_ROOT / GEN["prompts"][view_id]).read_text(encoding="utf-8")
        assert "{tool_document}" in template
        prompt = V.tool_prompt(template, TOOLS[0], GEN)
        assert TOOLS[0].d0_text in prompt and "{" + "n}" not in prompt
        GUARD.check(prompt)


def test_guard_blocks_query_ids_and_text() -> None:
    with pytest.raises(V.LeakError, match="IDs"):
        GUARD.check("doc mentions apibank_query_12 somewhere")
    with pytest.raises(V.LeakError, match="IDs"):
        V.LeakGuard([_split("q05", "short")]).check("see q05 here")
    with pytest.raises(V.LeakError, match="text"):
        GUARD.check("x  PLEASE book me a flight\nto Lisbon tomorrow  y")
    assert GUARD.check("A tool that books flights.") == []  # unrelated text passes


def test_guard_allows_text_already_in_the_tools_own_document() -> None:
    doc = 'code: ask("Please book me a flight to Lisbon tomorrow")'
    prompt = f"Rewrite this.\n{doc}\nReturn it."
    assert GUARD.check(prompt, own_doc=doc) == ["please book me a flight to lisbon tomorrow"]
    with pytest.raises(V.LeakError):  # still refused when it is not in the tool's own document
        GUARD.check(prompt, own_doc="something else")
    with pytest.raises(V.LeakError):  # and when the prompt adds it a second time
        GUARD.check(prompt + " Please book me a flight to Lisbon tomorrow", own_doc=doc)
    with pytest.raises(V.LeakError, match="IDs"):  # query IDs are never allowed
        GUARD.check("web_query_7 " + doc, own_doc="web_query_7 " + doc)


def test_generation_inputs_contain_no_query_text(tmp_path: Path) -> None:
    """Rule 3 (PLAN.md §7 invariant): every prompt is checked before it is sent. Query text that
    reaches a prompt from anywhere but the tool's own document stops generation with no call."""
    calls: list[str] = []
    gen = V.MockGenerator(reply=lambda p: calls.append(p) or "Desc.")
    template = (REPO_ROOT / GEN["prompts"]["d_errfb"]).read_text(encoding="utf-8")
    leaky = "1. Like 'please book me a flight to Lisbon tomorrow', be specific."
    with pytest.raises(V.LeakError):
        V.generate(
            "d_errfb", TOOLS, gen, template, tmp_path / "log.jsonl", GUARD, GEN, guidelines=leaky
        )
    assert calls == []


def test_catalog_overlap_is_logged(tmp_path: Path) -> None:
    """A tool whose own ToolRet document holds a query's text (one real tool) is generated, and
    the overlap is recorded in its log entry."""
    tool = _tool(5, description="Please book me a flight to Lisbon tomorrow")
    gen = V.MockGenerator(reply=lambda _: "Desc.")
    template = (REPO_ROOT / GEN["prompts"]["dcon"]).read_text(encoding="utf-8")
    log = tmp_path / "log.jsonl"
    V.generate("dcon", [tool], gen, template, log, GUARD, GEN)
    entry = json.loads(log.read_text(encoding="utf-8"))
    assert entry["rule3_catalog_overlaps"] == ["please book me a flight to lisbon tomorrow"]


def test_parse_example_queries() -> None:
    n = 3
    assert V.parse_example_queries('["a", "b", "c", "d"]', n) == ["a", "b", "c"]
    assert V.parse_example_queries('```json\n["a", "b", "c"]\n```', n) == ["a", "b", "c"]
    assert V.parse_example_queries('["a", "b"]', n) is None
    assert V.parse_example_queries("not json", n) is None
    assert V.parse_example_queries('{"a": 1}', n) is None


def test_parse_description() -> None:
    assert V.parse_description('  "Short text."  ') == "Short text."
    assert V.parse_description("```\nFenced.\n```") == "Fenced."
    assert V.parse_description("   ") is None


def test_generated_view_texts() -> None:
    queries = json.dumps([f"q{i}" for i in range(GEN["n_example_queries"])])
    text = V.view_text("d0_queries", TOOLS[0], queries, GEN)
    doc = json.loads(text)
    assert doc[GEN["example_queries_key"]] == [f"q{i}" for i in range(GEN["n_example_queries"])]
    con = json.loads(V.view_text("dcon", TOOLS[0], "New desc.", GEN))
    assert con == {"name": "tool_1", "description": "New desc.", "parameters": {"q": "string"}}
    assert V.view_text("dcon", TOOLS[0], "  ", GEN) is None


def test_generate_is_resumable_and_logged(tmp_path: Path) -> None:
    log = tmp_path / "logs" / "dcon.jsonl"
    template = (REPO_ROOT / GEN["prompts"]["dcon"]).read_text(encoding="utf-8")
    replies = iter(["", "Desc two.", "Desc three.", "Desc one."])  # first parse fails
    gen = V.MockGenerator(reply=lambda _: next(replies), name="mock-gen")
    first = V.generate("dcon", TOOLS, gen, template, log, GUARD, GEN)
    assert first == {"called": 3, "skipped": 0, "ok": 2, "failed": 1}
    again = V.generate("dcon", TOOLS, gen, template, log, GUARD, GEN)
    assert again == {"called": 0, "skipped": 3, "ok": 0, "failed": 0}  # no retries by default
    second = V.generate("dcon", TOOLS, gen, template, log, GUARD, GEN, retry_failed=True)
    assert second == {"called": 1, "skipped": 2, "ok": 1, "failed": 0}  # only the failed tool
    entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert {"prompt", "raw_output", "generator", "timestamp", "ok"} <= set(entries[0])
    assert entries[0]["generator"] == "mock-gen"
    rows = V.assemble(TOOLS, log)
    assert [r.tool_id for r in rows] == ["t1", "t2", "t3"]
    assert json.loads(rows[0].text)["description"] == "Desc one."


def test_generated_subset_passes_pilot_exception(tmp_path: Path, static) -> None:
    log = tmp_path / "log.jsonl"
    template = (REPO_ROOT / GEN["prompts"]["dcon"]).read_text(encoding="utf-8")
    gen = V.MockGenerator(reply=lambda _: "Desc.")
    V.generate("dcon", TOOLS[:1], gen, template, log, GUARD, GEN)
    assert (
        V.check_views(static | {"dcon": V.assemble(TOOLS, log)}, partial=V.GENERATED_VIEWS)["dcon"]
        == 1
    )


# --- d_errfb guidelines (Rule 3) ---------------------------------------------------------------


def _records() -> list[RunRecord]:
    path = FIXTURES / "runs" / "dev__oracle__d0__mock__t0" / "records.jsonl"
    return read_jsonl(path, RunRecord)


def test_failure_cases_and_guidelines_prompt() -> None:
    records = _records()
    dev = read_jsonl(FIXTURES / "splits" / "dev.jsonl", SplitRow)
    d0 = {r.tool_id: r for r in read_jsonl(FIXTURES / "views" / "d0.jsonl", ViewRow)}
    wrong = records[0].model_copy(
        update={"correct": False, "parsed_tool_id": records[0].candidates[0]}
    )
    cases = V.failure_cases([*records, wrong], dev, d0, locked_ids=set())
    assert len(cases) == sum(not r.correct for r in records) + 1
    assert cases[-1]["correct"] == d0[wrong.gold_ids[0]].text
    template = (REPO_ROOT / GEN["prompts"]["d_errfb_guidelines"]).read_text(encoding="utf-8")
    prompt = V.guidelines_prompt(template, cases)
    assert cases[-1]["request"] in prompt and "{failures}" not in prompt


def test_guidelines_cases_are_balanced_across_categories() -> None:
    """Sorted by query ID, the DEC-6 run's first 50 failures were 39 code, 11 web, 0 customized
    (2026-12-11). The prompt takes cases from each category in turn instead."""
    cases = [{"category": "code", "request": f"c{i}"} for i in range(40)]
    cases += [{"category": "web", "request": f"w{i}"} for i in range(30)]
    cases += [{"category": "customized", "request": f"u{i}"} for i in range(3)]
    shown = V.balanced_cases(cases, 10)
    assert [c["request"] for c in shown[:3]] == ["c0", "u0", "w0"]  # categories in name order
    assert [c["category"] for c in shown].count("customized") == 3
    assert len(V.balanced_cases(cases, 50)) == 50
    assert {c["category"] for c in V.balanced_cases(cases, 50)[-10:]} == {"code", "web"}
    assert len(V.balanced_cases(cases, 500)) == len(cases)  # never more than there are
    template = (REPO_ROOT / GEN["prompts"]["d_errfb_guidelines"]).read_text(encoding="utf-8")
    prompt = V.guidelines_prompt(
        template, [c | {"chosen": "x", "correct": "y"} for c in cases], max_cases=6
    )
    assert "Request: u1" in prompt and "Request: c2" not in prompt


def test_failure_cases_refuse_test_queries() -> None:
    records = _records()
    dev = read_jsonl(FIXTURES / "splits" / "dev.jsonl", SplitRow)
    d0 = {r.tool_id: r for r in read_jsonl(FIXTURES / "views" / "d0.jsonl", ViewRow)}
    with pytest.raises(V.LeakError):
        V.failure_cases(records, dev, d0, locked_ids={records[0].query_id})
    with pytest.raises(ValueError, match="DEC-6"):
        V.failure_cases([records[0].model_copy(update={"prompt_view": "dfull"})], dev, d0, set())


def test_errfb_rewrite_prompt_holds_guidelines_and_tool_only() -> None:
    template = (REPO_ROOT / GEN["prompts"]["d_errfb"]).read_text(encoding="utf-8")
    prompt = V.tool_prompt(template, TOOLS[0], GEN, guidelines="1. Be specific.")
    assert "1. Be specific." in prompt and TOOLS[0].d0_text in prompt
    GUARD.check(prompt)


# --- CLI ---------------------------------------------------------------------------------------


def test_cli_build_real_data_writes_static_views_only(tmp_path: Path) -> None:
    from test_data import make_raw

    root = tmp_path / "root"
    make_raw(root, n_tools=4, n_single=8)
    env = {"ODTR_DATA_ROOT": str(root), "BASE_URL": None}  # no endpoint in tests
    split_args = [
        "--dev-per-category",
        "3",
        "--test-per-category",
        "4",
        "--api-total",
        "3",
        "--pilot-per-category",
        "1",
    ]
    assert CliRunner().invoke(app, ["data", "build", *split_args], env=env).exit_code == 0
    result = CliRunner().invoke(app, ["views", "build"], env=env)
    assert result.exit_code == 0, result.output
    written = {p.stem for p in (root / "views").glob("*.parquet")}
    assert written == set(V.STATIC_VIEWS)  # never placeholders for real data

    gen = CliRunner().invoke(app, ["views", "generate", "--view", "dcon", "--mock"], env=env)
    assert gen.exit_code == 0, gen.output
    assert (root / "views" / "_mock" / "dcon.parquet").exists()
    assert not (root / "views" / "dcon.parquet").exists()  # mock output stays apart
    real = CliRunner().invoke(app, ["views", "generate", "--view", "dcon"], env=env)
    assert real.exit_code != 0 and "BASE_URL" in str(real.exception)  # needs an endpoint
    assert CliRunner().invoke(app, ["views", "check"], env=env).exit_code == 0


def _fixture_root(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A data root built from the test fixtures (all nine views, placeholders for generated)."""
    from fixtures.pipeline import SPLIT_SIZES

    root = tmp_path / "root"
    env = {"ODTR_DATA_ROOT": str(root), "BASE_URL": None}
    source = ["--source", str(FIXTURES / "processed")]
    assert CliRunner().invoke(app, ["data", "build", *source, *SPLIT_SIZES], env=env).exit_code == 0
    assert CliRunner().invoke(app, ["views", "build"], env=env).exit_code == 0
    return root, env


def _dec6_records(root: Path, path: Path, split: str = "dev") -> Path:
    """DEC-6-shaped records (d0 prompt view, oracle pool) for the root's queries in `split`:
    every query answered with the wrong tool."""
    queries = read_jsonl(root / "splits" / f"{split}.jsonl", SplitRow)
    tools = [r.tool_id for r in read_parquet(root / "views" / "d0.parquet", ViewRow)]
    template = _records()[0]
    recs = []
    for q in queries:
        wrong = next(t for t in tools if t not in q.gold_ids)
        recs.append(
            template.model_copy(
                update={
                    "query_id": q.query_id,
                    "split": split,
                    "category": q.category,
                    "gold_ids": q.gold_ids,
                    "candidates": [*q.gold_ids, wrong],
                    "parsed_tool_id": wrong,
                    "correct": False,
                }
            )
        )
    path.write_text("".join(r.model_dump_json() + "\n" for r in recs), encoding="utf-8")
    return path


def test_cli_errfb_guidelines_then_generate_with_mock(tmp_path: Path) -> None:
    """d_errfb end to end without a model: DEC-6 failures -> guidelines file -> d_errfb for every
    tool, each prompt holding the guidelines. Rule 3: test records are refused."""
    root, env = _fixture_root(tmp_path)
    run = CliRunner()
    res = run.invoke(app, ["views", "generate", "--view", "d_errfb", "--mock"], env=env)
    assert res.exit_code != 0 and "errfb-guidelines" in res.output  # guidelines come first

    leaky = _dec6_records(root, tmp_path / "test_records.jsonl", split="test")
    res = run.invoke(app, ["views", "errfb-guidelines", "--records", str(leaky), "--mock"], env=env)
    assert isinstance(res.exception, V.LeakError)

    records = _dec6_records(root, tmp_path / "records.jsonl")
    args = ["views", "errfb-guidelines", "--records", str(records), "--mock"]
    res = run.invoke(app, args, env=env)
    assert res.exit_code == 0, res.output
    saved = json.loads((root / "views" / "_mock" / "logs" / "d_errfb_guidelines.json").read_text())
    n_dev = len(read_jsonl(root / "splits" / "dev.jsonl", SplitRow))
    assert saved["n_failures"] == n_dev and saved["guidelines"] == "1. A mock guideline."
    assert run.invoke(app, args, env=env).exit_code != 0  # never overwritten

    res = run.invoke(app, ["views", "generate", "--view", "d_errfb", "--mock"], env=env)
    assert res.exit_code == 0, res.output
    log = (root / "views" / "_mock" / "logs" / "d_errfb.jsonl").read_text().splitlines()
    n_tools = len(read_parquet(root / "views" / "d0.parquet", ViewRow))
    assert len(log) == n_tools
    assert all("1. A mock guideline." in json.loads(line)["prompt"] for line in log)


def test_cli_check_strict_needs_the_whole_catalog(tmp_path: Path) -> None:
    root, env = _fixture_root(tmp_path)
    run = CliRunner()
    assert run.invoke(app, ["views", "check", "--strict"], env=env).exit_code == 0
    for path in (root / "views").glob("*.parquet"):  # all nine agree, but one tool short
        write_parquet(path, read_parquet(path, ViewRow)[:-1])
    assert run.invoke(app, ["views", "check"], env=env).exit_code == 0
    res = run.invoke(app, ["views", "check", "--strict"], env=env)
    assert res.exit_code != 0 and "catalog tools" in res.output


def test_cli_check_strict_skips_cut_views(tmp_path: Path) -> None:
    # DEC-15: d_errfb was cut from FP4; --strict checks the other eight, like the freeze.
    root, env = _fixture_root(tmp_path)
    run = CliRunner()
    (root / "views" / "d_errfb.parquet").unlink()
    res = run.invoke(app, ["views", "check", "--strict"], env=env)
    assert res.exit_code == 0, res.output
    (root / "views" / "dcon.parquet").unlink()
    res = run.invoke(app, ["views", "check", "--strict"], env=env)
    assert res.exit_code != 0 and "dcon" in res.output
