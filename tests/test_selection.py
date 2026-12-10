"""WS-C: parser, OpenAI-compatible client, runner, pilot split, Rule 8 check, run matrix.

No network: the OpenAI client talks to an in-process mock transport.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter

import httpx2
import pytest
import yaml
from conftest import FIXTURES

from odtr.config import ConfigError, load_base, load_models
from odtr.contracts import (
    PoolRow,
    RunManifest,
    RunRecord,
    SplitRow,
    ViewRow,
    read_json,
    read_jsonl,
    read_parquet,
    write_jsonl,
    write_parquet,
)
from odtr.selection import (
    CARD_CUT_MARKER,
    PREFLIGHT_MESSAGE,
    Completion,
    MockSelector,
    OpenAISelector,
    cap_card_text,
    disambiguate,
    expand_block,
    parse_output,
    plan_block,
    render_prompt_from_base,
    run,
    run_block,
    run_config_name,
)

ORACLE_D0 = FIXTURES / "run_configs" / "oracle_d0.yaml"
CANDIDATES = [("t1", "get_weather"), ("t2", "search_news"), ("t3", "Search_News_v2")]


# --- Parser (DEC-9, proposed; PLAN.md Phase 6 edge cases) ----------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("get_weather", "t1"),  # exact match
        ("'get_weather'", "t1"),  # quoted
        ("`get_weather`", "t1"),  # backticks
        ("**get_weather**", "t1"),  # markdown bold
        ("get_weather.", "t1"),  # trailing punctuation
        ("get_weather!\n", "t1"),
        ("Tool name: get_weather", "t1"),  # label copied from the card template
        ("GET_WEATHER", "t1"),  # unique case-insensitive match
        ("search_news_v2", "t3"),  # case-insensitive, still unique
        ("send_email", None),  # not a candidate
        ("", None),  # empty output
        ("   \n", None),
        ("get_weather or search_news", None),  # names two tools
        ("get_weather\nsearch_news", None),
        ("The best tool is get_weather", None),  # no substring search
        ("get_wether", None),  # no fuzzy matching
    ],
)
def test_parser_edge_cases(raw, expected):
    assert parse_output(raw, CANDIDATES)[1] == expected


def test_parser_returns_the_candidate_name_not_the_raw_text():
    assert parse_output("  GET_WEATHER.", CANDIDATES) == ("get_weather", "t1")


def test_parser_refuses_duplicate_names():
    # Audit question 6: if names are not unique, the name alone cannot pick a tool.
    assert parse_output("dup", [("a", "dup"), ("b", "dup")]) == (None, None)


def _card(tool_id, name):
    return ViewRow(tool_id=tool_id, name=name, text="t", n_words=1)


def _long_card(tool_id, n_chars):
    return ViewRow(tool_id=tool_id, name=tool_id, text="x" * n_chars, n_words=1)


def test_cap_cuts_only_cards_over_the_limit_and_marks_them():
    cards = [_long_card("a", 10), _long_card("b", 11), _long_card("c", 50)]
    out = cap_card_text(cards, 10)
    assert out[0] is cards[0]  # at the limit: unchanged
    assert out[1].text == "x" * 10 + CARD_CUT_MARKER
    assert out[2].text == "x" * 10 + CARD_CUT_MARKER
    assert [c.name for c in out] == ["a", "b", "c"]  # names and order kept
    assert cap_card_text(cards, None) == cards  # no cap configured


def test_prompt_applies_the_configured_card_cap():
    base = load_base()
    cap = base["selection"]["card_max_chars"]
    _, user = render_prompt_from_base(base, "q", [_long_card("big", cap * 10), _card("s", "s")])
    assert "x" * cap + CARD_CUT_MARKER in user
    assert "x" * (cap + 1) not in user


def test_disambiguate_numbers_only_shared_names_in_pool_order():
    # DEC-9 (FP4): 29 of the 57 FP3 pilot parse failures named a name two candidates shared.
    cards = [_card("a", "dup"), _card("b", "solo"), _card("c", "DUP"), _card("d", "dup")]
    shown = disambiguate(cards)
    assert [c.name for c in shown] == ["dup [1]", "solo", "DUP [2]", "dup [3]"]
    assert [c.tool_id for c in shown] == ["a", "b", "c", "d"]
    assert [c.text for c in shown] == ["t"] * 4
    assert cards[0].name == "dup"  # the view rows themselves are not changed


def test_disambiguate_leaves_a_pool_without_shared_names_unchanged():
    cards = [_card("a", "solve(x)"), _card("b", "solve(y)"), _card("c", "other")]
    assert disambiguate(cards) == cards


def test_parser_maps_a_numbered_shared_name_to_its_tool():
    candidates = [(c.tool_id, c.name) for c in disambiguate([_card("a", "dup"), _card("b", "dup")])]
    assert parse_output("dup [2]", candidates) == ("dup [2]", "b")
    assert parse_output("`DUP [1]`.", candidates) == ("dup [1]", "a")
    assert parse_output("Tool name: dup [2]", candidates) == ("dup [2]", "b")
    # The bare shared name still cannot choose between them.
    assert parse_output("dup", candidates) == (None, None)


def test_runner_shows_shared_names_numbered_and_parses_them(fixture_data_root, tmp_path):
    pools = read_jsonl(fixture_data_root / "pools" / "oracle" / "dev.jsonl", PoolRow)
    queries = {
        q.query_id: q for q in read_jsonl(fixture_data_root / "splits" / "dev.jsonl", SplitRow)
    }
    pool = pools[0]
    a, b = pool.candidates[0], pool.candidates[1]
    view_path = fixture_data_root / "views" / "d0.parquet"
    rows = []
    for r in read_parquet(view_path, ViewRow):
        if r.tool_id in (a, b):
            # Both named "dup_tool"; the mock selector picks `a` (its text is the query).
            text = queries[pool.query_id].text if r.tool_id == a else r.text
            r = ViewRow(tool_id=r.tool_id, name="dup_tool", text=text, n_words=len(text.split()))
        rows.append(r)
    write_parquet(view_path, rows)
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: mock\nsplit: dev\n")
    run_dir = run(cfg, tmp_path / "runs")
    rec = next(
        r for r in read_jsonl(run_dir / "records.jsonl", RunRecord) if r.query_id == pool.query_id
    )
    assert rec.raw_output == "`dup_tool [1]`"
    assert (rec.parsed_name, rec.parsed_tool_id, rec.parse_failure) == ("dup_tool [1]", a, False)


def test_parser_prefers_exact_over_case_insensitive():
    assert parse_output("Tool", [("a", "tool"), ("b", "Tool")]) == ("Tool", "b")


def test_parser_keeps_a_name_that_ends_in_punctuation():
    assert parse_output("v2.", [("a", "v2."), ("b", "v2")]) == ("v2.", "a")


SIGNED = [
    ("t1", "rationalize_denominator_general(num_sqrt1, num_sqrt2, den_sqrt1, den_sqrt2)"),
    ("t2", "SQRT"),
    ("t3", "find_recursive_sqrt_constant(constant)"),
]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("rationalize_denominator_general", "t1"),  # the name without its call signature
        ("`rationalize_denominator_general`.", "t1"),  # with formatting around it
        ("Find_Recursive_Sqrt_Constant", "t3"),  # case-insensitive, still unique
        (SIGNED[0][1], "t1"),  # the full name still matches exactly
        ("rationalize_denominator", None),  # still no prefix or substring matching
    ],
)
def test_parser_matches_names_without_their_call_signature(raw, expected):
    assert parse_output(raw, SIGNED)[1] == expected


def test_parser_matches_names_without_a_signature_and_return_type():
    # craft_Vqa names (E-C1 r1): the selector answers the bare function name.
    cands = [
        ("a", "describe_object(image_patch: ImagePatch, object_name: str) -> str"),
        ("b", "query_object_state(image_patch: ImagePatch, object_name: str, query: str) -> str"),
        ("c", "list_items(df) -> List[str]"),
    ]
    assert parse_output("describe_object", cands)[1] == "a"
    assert parse_output("`query_object_state`", cands)[1] == "b"
    assert parse_output("list_items", cands)[1] == "c"
    assert parse_output(cands[0][1], cands)[1] == "a"  # the full name still matches exactly
    assert parse_output("describe", cands) == (None, None)  # still no prefix matching


def test_parser_full_names_win_over_signature_stripped_names():
    cands = [("a", "solve(x)"), ("b", "solve")]
    assert parse_output("solve", cands) == ("solve", "b")


def test_parser_refuses_an_ambiguous_signature_stripped_name():
    cands = [("a", "solve(x)"), ("b", "solve(x, y)")]
    assert parse_output("solve", cands) == (None, None)


# --- OpenAI-compatible client --------------------------------------------------------------

ENTRY = {
    "model_id": "qwen3:1.7b",
    "snapshot": "qwen3:1.7b@sha256:abc",
    "backend": "ollama",
    "backend_version": "0.19.0",
    "precision": "Q4_K_M",
    "context_length": 16384,
    "extra_body": {"reasoning_effort": "none"},
}
VLLM_ENTRY = {
    "model_id": "Qwen/Qwen3-1.7B",
    "revision": "0" * 40,
    "backend": "vllm",
    "backend_version": "0.33.0",
    "precision": "bf16",
    "context_length": 32768,
    "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
}


def _chat_response(content, prompt_tokens=50, completion_tokens=3, reasoning=None):
    message = {"role": "assistant", "content": content}
    if reasoning is not None:
        message["reasoning"] = reasoning
    return {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "qwen3:1.7b",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def _first_card_name(request) -> str:
    body = json.loads(request.content)
    return re.search(r"Tool name: (\S+)", body["messages"][1]["content"]).group(1)


class FakeEndpoint:
    """An OpenAI-compatible server in-process. Answers with the first card's name, or with
    `status` errors. Records every selection request body; Ollama preflight traffic (the
    warm-up call and `GET /api/ps`, which reports `served_context`) is kept apart."""

    def __init__(self, status: int = 200, served_context: int = 16384, prompt_tokens: int = 50):
        self.status = status
        self.served_context = served_context
        self.prompt_tokens = prompt_tokens
        self.requests: list[dict] = []
        self.warmups: list[dict] = []

    def __call__(self, request):
        if request.method == "GET" and request.url.path == "/api/ps":
            model = {"model": ENTRY["model_id"], "context_length": self.served_context}
            return httpx2.Response(200, json={"models": [model]})
        body = json.loads(request.content)
        if body["messages"][-1]["content"] == PREFLIGHT_MESSAGE:
            self.warmups.append(body)
            return httpx2.Response(200, json=_chat_response("OK", completion_tokens=1))
        self.requests.append(body)
        if self.status != 200:
            return httpx2.Response(self.status, json={"error": {"message": "boom"}})
        content = f"`{_first_card_name(request)}`"
        return httpx2.Response(200, json=_chat_response(content, prompt_tokens=self.prompt_tokens))

    def client(self):
        return httpx2.AsyncClient(transport=httpx2.MockTransport(self))


def _selector(endpoint, monkeypatch, name="qwen3-1.7b", entry=ENTRY):
    monkeypatch.setenv("BASE_URL", "http://fake/v1")
    sel = load_base()["selection"]
    return OpenAISelector(
        name,
        entry,
        temperature=sel["temperature"],
        max_tokens=sel["max_tokens"],
        http_client=endpoint.client(),
    )


def _cards():
    return [ViewRow(tool_id="t1", name="get_weather", text="Weather.", n_words=1)]


def test_client_sends_fixed_decoding_and_extra_body(monkeypatch):
    endpoint = FakeEndpoint()
    selector = _selector(endpoint, monkeypatch)
    out = asyncio.run(
        selector.complete("q", "rain?", _cards(), "sys", "Request: rain?\nTool name: get_weather")
    )
    assert out == Completion("`get_weather`", 50, 3, None, finish_reason="stop")
    (body,) = endpoint.requests
    assert body["model"] == "qwen3:1.7b"
    assert body["temperature"] == 0
    assert body["max_tokens"] == load_base()["selection"]["max_tokens"]
    assert body["reasoning_effort"] == "none"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert selector.backend == "ollama 0.19.0 (Q4_K_M)"
    assert selector.revision == ENTRY["snapshot"]


def test_client_does_not_retry(monkeypatch):
    endpoint = FakeEndpoint(status=500)
    selector = _selector(endpoint, monkeypatch)
    with pytest.raises(Exception, match="boom"):
        asyncio.run(selector.complete("q", "rain?", _cards(), "s", "Tool name: get_weather"))
    assert len(endpoint.requests) == 1  # Rule 5


def test_client_reports_reasoning_returned_outside_content(monkeypatch):
    def handler(request):
        return httpx2.Response(200, json=_chat_response("", reasoning="Okay, the user..."))

    monkeypatch.setenv("BASE_URL", "http://fake/v1")
    selector = OpenAISelector(
        "qwen3-1.7b",
        ENTRY,
        temperature=0,
        max_tokens=8,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    out = asyncio.run(selector.complete("q", "x", _cards(), "s", "u"))
    assert out.raw_output == "" and out.reasoning == "Okay, the user..."


def test_client_needs_an_endpoint(monkeypatch):
    monkeypatch.delenv("BASE_URL", raising=False)
    with pytest.raises(ConfigError, match="BASE_URL"):
        OpenAISelector("qwen3-1.7b", ENTRY, temperature=0, max_tokens=8)


def test_client_reads_endpoint_and_key_from_named_env_vars(monkeypatch):
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx2.Response(200, json=_chat_response("get_weather"))

    monkeypatch.setenv("GEMINI_BASE_URL", "http://gemini.fake/v1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    entry = {**ENTRY, "base_url_env": "GEMINI_BASE_URL", "api_key_env": "GEMINI_API_KEY"}
    selector = OpenAISelector(
        "gemini",
        entry,
        temperature=0,
        max_tokens=8,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    asyncio.run(selector.complete("q", "x", _cards(), "s", "u"))
    assert seen["url"].startswith("http://gemini.fake/v1/")
    assert seen["auth"] == "Bearer test-key"


def test_models_yaml_selectors_are_pinned_with_thinking_off():
    selectors = load_models()["selectors"]
    assert {"qwen3-1.7b", "qwen3-8b", "qwen3-1.7b-vllm", "qwen3-8b-vllm"} <= set(selectors)
    off = {
        "ollama": {"reasoning_effort": "none"},
        "vllm": {"chat_template_kwargs": {"enable_thinking": False}},
    }
    for entry in selectors.values():
        assert entry["extra_body"] == off[entry["backend"]]
        assert entry["context_length"] > load_base()["selection"]["max_tokens"]
    for name in ("qwen3-1.7b-vllm", "qwen3-8b-vllm"):
        assert selectors[name]["precision"] == "bf16" and len(selectors[name]["revision"]) == 40


def test_every_model_entry_needs_a_context_length(monkeypatch):
    monkeypatch.setenv("BASE_URL", "http://fake/v1")
    entry = {k: v for k, v in ENTRY.items() if k != "context_length"}
    with pytest.raises(ConfigError, match="context_length"):
        OpenAISelector("qwen3-1.7b", entry, temperature=0, max_tokens=64)


def test_a_prompt_that_fills_the_context_becomes_a_failure_record(
    fixture_data_root, tmp_path, monkeypatch
):
    # Ollama cuts an over-long prompt to its window, so the reported size sits at the limit.
    endpoint = FakeEndpoint(prompt_tokens=ENTRY["context_length"])
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b\nsplit: dev\n")
    run_dir = run(cfg, tmp_path / "runs", selector=_selector(endpoint, monkeypatch))
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert records and all(r.error is not None for r in records)
    assert all(r.error.type == "PromptTooLongError" and r.raw_output is None for r in records)


def test_runner_refuses_ollama_with_a_smaller_context_window(
    fixture_data_root, tmp_path, monkeypatch
):
    endpoint = FakeEndpoint(served_context=4096)  # Ollama's default
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b\nsplit: dev\n")
    with pytest.raises(ConfigError, match="OLLAMA_CONTEXT_LENGTH=16384"):
        run(cfg, tmp_path / "runs", selector=_selector(endpoint, monkeypatch))
    assert endpoint.requests == []  # no selection call was made


def test_preflight_is_ollama_only(monkeypatch):
    endpoint = FakeEndpoint(served_context=4096)
    selector = _selector(endpoint, monkeypatch, name="qwen3-1.7b-vllm", entry=VLLM_ENTRY)
    asyncio.run(selector.preflight())
    assert endpoint.warmups == [] and endpoint.requests == []


# --- Runner ----------------------------------------------------------------------------------


def test_runner_through_the_real_client(fixture_data_root, tmp_path, monkeypatch):
    endpoint = FakeEndpoint()
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b\nsplit: dev\n")
    run_dir = run(cfg, tmp_path / "runs", selector=_selector(endpoint, monkeypatch))
    manifest = read_json(run_dir / "manifest.json", RunManifest)
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert manifest.status == "complete" and len(records) == manifest.n_expected
    assert manifest.backend == "ollama 0.19.0 (Q4_K_M)"
    assert manifest.models == {"qwen3-1.7b": ENTRY}
    for r in records:
        assert r.error is None and not r.parse_failure
        assert r.parsed_tool_id == r.candidates[0]  # the fake names the first card
        assert (r.prompt_tokens, r.completion_tokens) == (50, 3)
    assert len(endpoint.requests) == len(records)
    assert len(endpoint.warmups) == 1  # the Ollama preflight


def test_endpoint_errors_become_failure_records(fixture_data_root, tmp_path, monkeypatch):
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b\nsplit: dev\n")
    selector = _selector(FakeEndpoint(status=500), monkeypatch)
    run_dir = run(cfg, tmp_path / "runs", selector=selector)
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert records and all(r.error is not None and not r.correct for r in records)
    assert read_json(run_dir / "manifest.json", RunManifest).status == "complete"


class CountingSelector(MockSelector):
    """Mock selector that tracks how many calls are in flight."""

    def __init__(self):
        super().__init__()
        self.in_flight = self.peak = 0

    async def complete(self, *args):
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        await asyncio.sleep(0.01)
        self.in_flight -= 1
        return await super().complete(*args)


@pytest.mark.parametrize("concurrency", [1, 3])
def test_concurrency_is_bounded(fixture_data_root, tmp_path, concurrency):
    selector = CountingSelector()
    run(ORACLE_D0, tmp_path / "runs", concurrency=concurrency, selector=selector)
    assert selector.peak == concurrency  # 6 fixture dev queries > 3


def test_selector_must_match_config(fixture_data_root, tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="does not match"):
        run(ORACLE_D0, tmp_path / "runs", selector=_selector(FakeEndpoint(), monkeypatch))


def test_unknown_selector_is_refused(fixture_data_root, tmp_path):
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: nope\nsplit: dev\n")
    with pytest.raises(ConfigError, match="not pinned"):
        run(cfg, tmp_path / "runs")


def _make_pilot_split(root, n=3):
    dev = read_jsonl(root / "splits" / "dev.jsonl", SplitRow)[:n]
    pilot = [q.model_copy(update={"split": "pilot"}) for q in dev]
    write_jsonl(root / "splits" / "pilot.jsonl", pilot)
    return pilot


def test_pilot_split_reads_dev_pools_filtered(fixture_data_root, tmp_path):
    pilot = _make_pilot_split(fixture_data_root)
    cfg = tmp_path / "run.yaml"
    cfg.write_text(
        "index_view: d0\nprompt_view: d0\nretriever: overlap\npool_type: retrieved\n"
        "selector: mock\nsplit: pilot\n"
    )
    run_dir = run(cfg, tmp_path / "runs")
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert {r.query_id for r in records} == {q.query_id for q in pilot}
    assert all(r.split == "pilot" for r in records)
    manifest = read_json(run_dir / "manifest.json", RunManifest)
    assert manifest.status == "complete" and manifest.n_expected == len(pilot)
    assert "pools/retrieved/overlap/d0/dev.jsonl" in manifest.data_hashes
    assert run_dir.name.startswith("pilot__unified__d0__overlap__mock")


def test_rule8_refuses_a_pool_tool_missing_from_the_prompt_view(fixture_data_root, tmp_path):
    # A partial generated view (FP3 pilot exception) that misses one pool tool.
    pools = read_jsonl(fixture_data_root / "pools" / "oracle" / "dev.jsonl", PoolRow)
    dropped = pools[0].candidates[0]
    view_path = fixture_data_root / "views" / "dcon.parquet"
    rows = [r for r in read_parquet(view_path, ViewRow) if r.tool_id != dropped]
    write_parquet(view_path, rows)
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: dcon\npool_type: oracle\nselector: mock\nsplit: dev\n")
    with pytest.raises(ValueError, match="Rule 8") as e:
        run(cfg, tmp_path / "runs")
    assert dropped in str(e.value)
    assert not (tmp_path / "runs").exists()  # refused before any manifest or call


def test_missing_split_file_is_reported(fixture_data_root, tmp_path):
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: mock\nsplit: pilot\n")
    with pytest.raises(FileNotFoundError, match="split 'pilot'"):
        run(cfg, tmp_path / "runs")


# --- Run matrix ------------------------------------------------------------------------------


def test_pilot_block_is_22_runs_per_selector():
    runs = expand_block("pilot")
    per_selector = Counter(r["selector"] for r in runs)
    assert per_selector == {"qwen3-8b-vllm": 22, "qwen3-1.7b-vllm": 22}
    kinds = Counter(
        "oracle"
        if r["pool_type"] == "oracle"
        else "unified"
        if r["index_view"] == r["prompt_view"]
        else "split"
        for r in runs
        if r["selector"] == "qwen3-1.7b-vllm"
    )
    assert kinds == {"unified": 10, "oracle": 8, "split": 4}
    assert all(r["split"] == "pilot" for r in runs)
    assert len({run_config_name(r) for r in runs}) == len(runs)


def test_pilot_api_block_is_the_gemini_check():
    runs = expand_block("pilot_api")
    assert len(runs) == 2 and {r["selector"] for r in runs} == {"gemini"}


def test_expand_filters_by_selector():
    assert len(expand_block("pilot", selector="qwen3-1.7b-vllm")) == 22
    with pytest.raises(ConfigError, match="no selector"):
        expand_block("pilot", selector="gemini")


def test_run_block_records_failures_and_continues(fixture_data_root, tmp_path):
    matrix = tmp_path / "matrix.yaml"
    matrix.write_text(
        yaml.safe_dump(
            {
                "blocks": {
                    "fx": {
                        "split": "dev",
                        "selectors": ["mock"],
                        "unified": {"retrievers": ["overlap", "missing"], "views": ["d0"]},
                        "oracle": {"views": ["d0", "dfull"]},
                    }
                }
            }
        )
    )
    runs = tmp_path / "runs"
    report = run_block("fx", "mock", runs, matrix_path=matrix)
    status = {r["condition_id"]: r["status"] for r in report["runs"]}
    assert status == {
        "unified/d0/overlap": "complete",
        "unified/d0/missing": "failed",
        "oracle/d0": "complete",
        "oracle/dfull": "complete",
    }
    saved = json.loads((runs / "_blocks" / "fx__mock.json").read_text())
    assert saved["runs"] == report["runs"]
    # Rerunning is a no-op for complete runs (resume).
    again = run_block("fx", "mock", runs, matrix_path=matrix)
    assert [r["status"] for r in again["runs"]] == [r["status"] for r in report["runs"]]


def test_plan_says_what_a_block_would_do_without_a_model(fixture_data_root, tmp_path):
    matrix = tmp_path / "matrix.yaml"
    block = {
        "split": "dev",
        "selectors": ["mock"],
        "unified": {"retrievers": ["overlap", "missing"], "views": ["d0"]},
        "oracle": {"views": ["d0", "dfull", "dcon"]},
    }
    matrix.write_text(yaml.safe_dump({"blocks": {"fx": block}}))
    (fixture_data_root / "views" / "dcon.parquet").unlink()  # not generated yet
    runs = tmp_path / "runs"
    n_dev = len((fixture_data_root / "splits" / "dev.jsonl").read_text().splitlines())

    def status(**kw):
        return {p["condition_id"]: p["status"] for p in plan_block("fx", "mock", runs, **kw,
                                                                   matrix_path=matrix)}  # fmt: skip

    before = plan_block("fx", "mock", runs, matrix_path=matrix)
    assert {p["condition_id"]: (p["status"], p["calls"]) for p in before} == {
        "unified/d0/overlap": ("ready", n_dev),
        "unified/d0/missing": ("blocked", 0),
        "oracle/d0": ("ready", n_dev),
        "oracle/dfull": ("ready", n_dev),
        "oracle/dcon": ("blocked", 0),
    }
    assert "pool file not found" in next(
        p["reason"] for p in before if "missing" in p["condition_id"]
    )
    # A view the same job generates first is not a reason to skip the job; a missing pool is.
    assert status(will_generate=["dcon"])["oracle/dcon"] == "after-generation"
    run_block("fx", "mock", runs, matrix_path=matrix)
    assert status() == {
        "unified/d0/overlap": "done",
        "unified/d0/missing": "blocked",
        "oracle/d0": "done",
        "oracle/dfull": "done",
        "oracle/dcon": "blocked",
    }


# --- S-6 additions: prompt hashes, git_dirty, finish_reason --------------------------------


def test_manifest_records_prompt_hashes_and_git_state(fixture_data_root, tmp_path):
    run_dir = run(ORACLE_D0, tmp_path / "runs")
    manifest = read_json(run_dir / "manifest.json", RunManifest)
    assert set(manifest.prompt_hashes) == {
        "prompts/selector_system.txt",
        "prompts/card_template.txt",
    }
    assert isinstance(manifest.git_dirty, bool)


def test_resume_refuses_changed_prompt(fixture_data_root, tmp_path):
    runs = tmp_path / "runs"
    run_dir = run(ORACLE_D0, runs, limit=1)
    m = json.loads((run_dir / "manifest.json").read_text())
    m["prompt_hashes"]["prompts/selector_system.txt"] = "0" * 64  # as if the prompt was edited
    (run_dir / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(RuntimeError, match="different prompt"):
        run(ORACLE_D0, runs)


def test_run_killed_mid_write_resumes_without_loss_or_repeat(fixture_data_root, tmp_path):
    # The kill-and-restart test (FP4: jobs under 60 minutes stop at their time limit). A kill
    # can land while a record is being appended, leaving half a line: the rerun drops it, calls
    # that query again, and ends with every query recorded exactly once.
    runs = tmp_path / "runs"
    run_dir = run(ORACLE_D0, runs, limit=4)
    records = run_dir / "records.jsonl"
    lines = records.read_bytes().split(b"\n")
    assert len(lines) == 5 and lines[-1] == b""  # 4 complete records
    records.write_bytes(b"\n".join(lines[:3]) + b"\n" + lines[3][: len(lines[3]) // 2])
    run(ORACLE_D0, runs)
    got = read_jsonl(records, RunRecord)
    keys = [(r.query_id, r.trial_id) for r in got]
    n_queries = read_json(run_dir / "manifest.json", RunManifest).n_expected
    assert len(keys) == len(set(keys)) == n_queries
    assert read_json(run_dir / "manifest.json", RunManifest).status == "complete"


def test_finish_reason_is_recorded(fixture_data_root, tmp_path, monkeypatch):
    def handler(request):
        body = _chat_response("get_wea", completion_tokens=64)
        body["choices"][0]["finish_reason"] = "length"  # cut off at max_tokens
        return httpx2.Response(200, json=body)

    monkeypatch.setenv("BASE_URL", "http://fake/v1")
    selector = OpenAISelector(
        "qwen3-1.7b-vllm",
        VLLM_ENTRY,
        temperature=0,
        max_tokens=64,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    cfg = tmp_path / "run.yaml"
    cfg.write_text("prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b-vllm\nsplit: dev\n")
    run_dir = run(cfg, tmp_path / "runs", selector=selector)
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert all(r.finish_reason == "length" and r.parse_failure for r in records)


def test_error_records_have_no_finish_reason(fixture_data_root, tmp_path):
    run_dir = run(ORACLE_D0, tmp_path / "runs")
    for r in read_jsonl(run_dir / "records.jsonl", RunRecord):
        assert (r.finish_reason is None) == (r.error is not None)
