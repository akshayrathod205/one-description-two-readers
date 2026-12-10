"""WS-A: the real generator client (docs/serving.md §5) against a fake OpenAI-compatible
endpoint, the pilot tool list reader, export into results/pilot/, and review samples."""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest
from typer.testing import CliRunner

from odtr import views as V
from odtr.cli import app
from odtr.config import REPO_ROOT, ConfigError, load_base, load_models
from odtr.contracts import ToolRow, ViewRow, read_parquet
from odtr.data import serialize_doc

GEN = load_base()["views"]["generation"]
VLLM = load_models()["generator"]["qwen3-8b-vllm"]
TEMPLATE = (REPO_ROOT / GEN["prompts"]["dcon"]).read_text(encoding="utf-8")
GUARD = V.LeakGuard([])
TOOLS = [
    ToolRow(
        tool_id=f"t{i}",
        name=f"tool_{i}",
        category="web",
        d0_text=serialize_doc({"name": f"tool_{i}", "description": f"Does {i}."}),
    )
    for i in range(1, 4)
]


def _chat(content: str, *, prompt_tokens: int = 50, finish: str = "stop", **message: str) -> dict:
    return {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "m",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content, **message},
                "finish_reason": finish,
            }
        ],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": 9, "total_tokens": 59},
    }


class Endpoint:
    """A fake OpenAI-compatible server that records every request."""

    def __init__(self, reply=lambda body: _chat("A new description.")) -> None:
        self.reply = reply
        self.requests: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        out = self.reply(body)
        return out if isinstance(out, httpx2.Response) else httpx2.Response(200, json=out)

    def generator(self, entry: dict = VLLM) -> V.OpenAIGenerator:
        return V.OpenAIGenerator(
            "qwen3-8b-vllm",
            entry,
            temperature=GEN["temperature"],
            max_tokens=GEN["max_tokens"],
            http_client=httpx2.Client(transport=httpx2.MockTransport(self)),
        )


@pytest.fixture(autouse=True)
def _endpoint_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BASE_URL", "http://fake-endpoint/v1")
    monkeypatch.setenv("API_KEY", "unused")


def test_generator_is_pinned_like_the_selectors() -> None:
    models = load_models()["generator"]
    assert models["qwen3-8b-vllm"]["model_id"] == "Qwen/Qwen3-8B"
    assert models["qwen3-8b-vllm"]["precision"] == "bf16"
    assert (
        models["qwen3-8b-vllm"]["revision"]
        == load_models()["selectors"]["qwen3-8b-vllm"]["revision"]
    )
    assert GEN["generator"] in models


def test_request_follows_serving_md(tmp_path: Path) -> None:
    """Temperature 0, the configured max_tokens, the entry's model ID and extra_body (thinking
    off on vLLM), one user message, and the endpoint from BASE_URL."""
    ep = Endpoint()
    counts = V.generate(
        "dcon", TOOLS[:1], ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN
    )
    assert counts["ok"] == 1
    body = ep.requests[0]
    assert body["model"] == "Qwen/Qwen3-8B"
    assert body["temperature"] == 0 and body["max_tokens"] == GEN["max_tokens"]
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert [m["role"] for m in body["messages"]] == ["user"]
    entry = json.loads((tmp_path / "log.jsonl").read_text(encoding="utf-8"))
    assert entry["generator_revision"] == VLLM["revision"]
    assert (entry["prompt_tokens"], entry["completion_tokens"]) == (50, 9)


def test_ollama_entry_sends_its_own_thinking_switch(tmp_path: Path) -> None:
    ep = Endpoint()
    gen = ep.generator(load_models()["generator"]["qwen3-8b"])
    V.generate("dcon", TOOLS[:1], gen, TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN)
    assert ep.requests[0]["reasoning_effort"] == "none" and ep.requests[0]["model"] == "qwen3:8b"


def test_missing_base_url_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BASE_URL")
    with pytest.raises(ConfigError, match="BASE_URL"):
        V.build_generator("qwen3-8b-vllm", GEN)
    with pytest.raises(ConfigError, match="not pinned"):
        V.build_generator("gpt-unknown", GEN)


def test_no_retries_on_a_server_error(tmp_path: Path) -> None:
    ep = Endpoint(reply=lambda body: httpx2.Response(500, json={"error": {"message": "boom"}}))
    counts = V.generate(
        "dcon", TOOLS[:1], ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN
    )
    assert len(ep.requests) == 1  # max_retries=0
    assert counts == {"called": 1, "skipped": 0, "ok": 0, "failed": 1}
    entry = json.loads((tmp_path / "log.jsonl").read_text(encoding="utf-8"))
    assert not entry["ok"] and "InternalServerError" in entry["error"]


def test_thinking_stops_the_run(tmp_path: Path) -> None:
    ep = Endpoint(reply=lambda body: _chat("Desc.", reasoning_content="Let me think..."))
    with pytest.raises(V.GenerationAbort, match="thinking"):
        V.generate("dcon", TOOLS, ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN)
    assert len(ep.requests) == 1
    inline = Endpoint(reply=lambda body: _chat("<think>hmm</think>Desc."))
    with pytest.raises(V.GenerationAbort):
        V.generate("dcon", TOOLS, inline.generator(), TEMPLATE, tmp_path / "log2.jsonl", GUARD, GEN)


def test_empty_think_block_is_stripped(tmp_path: Path) -> None:
    ep = Endpoint(reply=lambda body: _chat("<think>\n\n</think>\n\nShort desc."))
    V.generate("dcon", TOOLS[:1], ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN)
    row = V.assemble(TOOLS, tmp_path / "log.jsonl")[0]
    assert json.loads(row.text)["description"] == "Short desc."


def test_cut_output_and_long_prompt_are_failures(tmp_path: Path) -> None:
    cut = Endpoint(reply=lambda body: _chat("A desc that stops", finish="length"))
    V.generate("dcon", TOOLS[:1], cut.generator(), TEMPLATE, tmp_path / "a.jsonl", GUARD, GEN)
    assert json.loads((tmp_path / "a.jsonl").read_text())["error"] == "output cut at max_tokens"
    long = Endpoint(reply=lambda body: _chat("Desc.", prompt_tokens=VLLM["context_length"]))
    V.generate("dcon", TOOLS[:1], long.generator(), TEMPLATE, tmp_path / "b.jsonl", GUARD, GEN)
    assert "PromptTooLongError" in json.loads((tmp_path / "b.jsonl").read_text())["error"]


def test_repeated_errors_stop_the_run(tmp_path: Path) -> None:
    many = [
        ToolRow(
            tool_id=f"x{i}", name=f"x{i}", category="web", d0_text=serialize_doc({"name": f"x{i}"})
        )
        for i in range(V.generation.MAX_CONSECUTIVE_ERRORS + 3)
    ]
    ep = Endpoint(reply=lambda body: httpx2.Response(503, json={"error": {"message": "down"}}))
    with pytest.raises(V.GenerationAbort, match="in a row"):
        V.generate("dcon", many, ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN)
    assert len(ep.requests) == V.generation.MAX_CONSECUTIVE_ERRORS


def test_concurrent_generation_logs_every_tool_once(tmp_path: Path) -> None:
    many = [
        ToolRow(
            tool_id=f"x{i}", name=f"x{i}", category="web", d0_text=serialize_doc({"name": f"x{i}"})
        )
        for i in range(40)
    ]
    ep = Endpoint()
    counts = V.generate(
        "dcon", many, ep.generator(), TEMPLATE, tmp_path / "log.jsonl", GUARD, GEN, concurrency=8
    )
    assert counts["ok"] == 40
    ids = [
        json.loads(line)["tool_id"] for line in (tmp_path / "log.jsonl").read_text().splitlines()
    ]
    assert sorted(ids) == sorted(t.tool_id for t in many)


def _many(n: int) -> list[ToolRow]:
    return [
        ToolRow(
            tool_id=f"x{i}", name=f"x{i}", category="web", d0_text=serialize_doc({"name": f"x{i}"})
        )
        for i in range(n)
    ]


def test_run_stopped_by_a_time_limit_resumes_without_loss_or_repeat(tmp_path: Path) -> None:
    """A Delta job killed at its time limit: the run stops between calls, and the last log line
    may be cut mid-write. The next job removes the partial line and calls each tool once."""
    many, log = _many(12), tmp_path / "log.jsonl"
    calls: list[str] = []

    def killed_after(n: int):
        def reply(prompt: str) -> str:
            if len(calls) == n:
                raise KeyboardInterrupt  # SIGTERM-like: not a logged failure, the job just stops
            calls.append(prompt)
            return "Desc."

        return reply

    with pytest.raises(KeyboardInterrupt):
        V.generate("dcon", many, V.MockGenerator(reply=killed_after(5)), TEMPLATE, log, GUARD, GEN)
    with log.open("a", encoding="utf-8") as f:  # the job died while writing a 6th entry
        f.write('{"tool_id": "x5", "view_id": "dcon", "ok": tr')
    assert len(V.generation._read_log(log)) == 5  # the partial line is ignored on read

    calls.clear()
    counts = V.generate(
        "dcon", many, V.MockGenerator(reply=lambda _: "Desc."), TEMPLATE, log, GUARD, GEN
    )
    assert counts == {"called": 7, "skipped": 5, "ok": 7, "failed": 0}
    lines = log.read_text(encoding="utf-8").splitlines()
    ids = [json.loads(line)["tool_id"] for line in lines]  # every line parses
    assert sorted(ids) == sorted(t.tool_id for t in many)  # none lost, none repeated
    assert len(V.assemble(many, log)) == 12


def test_corrupt_line_inside_a_log_is_refused(tmp_path: Path) -> None:
    log = tmp_path / "log.jsonl"
    V.generate("dcon", TOOLS[:1], V.MockGenerator(reply=lambda _: "D."), TEMPLATE, log, GUARD, GEN)
    log.write_text("not json\n" + log.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError, match=":1: not a JSON log entry"):
        V.generate("dcon", TOOLS, V.MockGenerator(reply=lambda _: "D."), TEMPLATE, log, GUARD, GEN)


def test_resume_refuses_another_max_tokens_or_prompt(tmp_path: Path) -> None:
    """Rule 5: one view, one decoding setting and one prompt. A log from another setting (such
    as the pilot's at 512) must not be topped up."""
    log, gen = tmp_path / "log.jsonl", V.MockGenerator(reply=lambda _: "D.")
    V.generate("dcon", TOOLS[:1], gen, TEMPLATE, log, GUARD, GEN)
    assert json.loads(log.read_text(encoding="utf-8"))["max_tokens"] == GEN["max_tokens"]
    with pytest.raises(V.LogMismatchError, match="max_tokens"):
        V.generate("dcon", TOOLS, gen, TEMPLATE, log, GUARD, GEN | {"max_tokens": 7})
    with pytest.raises(V.LogMismatchError, match="another prompt"):
        V.generate("dcon", TOOLS, gen, TEMPLATE + "\nBe brief.", log, GUARD, GEN)
    assert V.generate("dcon", TOOLS, gen, TEMPLATE, log, GUARD, GEN)["skipped"] == 1


def test_fallback_d0_covers_only_unusable_outputs(tmp_path: Path) -> None:
    """DEC-5: a tool whose output was cut or unparseable gets its d0 text with `fallback_d0`;
    an endpoint error never does (it is retried with --retry-failed)."""
    log = tmp_path / "log.jsonl"
    replies = {"t1": _chat("Good."), "t2": _chat("Stops", finish="length")}

    def reply(body: dict) -> object:
        for tool_id, chat in replies.items():
            if f"tool_{tool_id[1:]}" in body["messages"][0]["content"]:
                return chat
        return httpx2.Response(503, json={"error": {"message": "down"}})

    V.generate("dcon", TOOLS, Endpoint(reply=reply).generator(), TEMPLATE, log, GUARD, GEN)
    assert V.d0_fallbacks(TOOLS, log) == ["t2"]
    assert [r.tool_id for r in V.assemble(TOOLS, log)] == ["t1"]
    rows = V.assemble(TOOLS, log, fallback_d0=True)
    assert [r.tool_id for r in rows] == ["t1", "t2"]
    assert rows[1].text == TOOLS[1].d0_text


def test_fallback_d0_covers_context_overflow_but_not_other_400s(tmp_path: Path) -> None:
    """DEC-5 exception (2026-12-10): a prompt longer than the model's context can never
    succeed, so it falls back to d0 like a cut output. Any other 400 stays retryable."""
    log = tmp_path / "log.jsonl"
    overflow = (
        "This model's maximum context length is 32768 tokens. However, your prompt "
        "contains at least 32769 input tokens."
    )
    replies = {"t1": overflow, "t2": "invalid request"}

    def reply(body: dict) -> object:
        for tool_id, message in replies.items():
            if f"tool_{tool_id[1:]}" in body["messages"][0]["content"]:
                return httpx2.Response(400, json={"error": {"message": message}})
        return _chat("Good.")

    V.generate("dcon", TOOLS, Endpoint(reply=reply).generator(), TEMPLATE, log, GUARD, GEN)
    errors = {
        e["tool_id"]: e["error"]
        for e in map(json.loads, log.read_text(encoding="utf-8").splitlines())
    }
    assert errors["t1"].startswith("BadRequestError") and "maximum context length" in errors["t1"]
    assert errors["t2"].startswith("BadRequestError")
    assert V.d0_fallbacks(TOOLS, log) == ["t1"]
    rows = V.assemble(TOOLS, log, fallback_d0=True)
    assert [r.tool_id for r in rows] == [t.tool_id for t in TOOLS if t.tool_id != "t2"]
    assert rows[0].text == TOOLS[0].d0_text
    from odtr.contracts import write_parquet

    write_parquet(tmp_path / "views" / "dcon.parquet", rows)
    (tmp_path / "views" / "logs").mkdir()
    log.rename(tmp_path / "views" / "logs" / "dcon.jsonl")
    report = V.generation_report("dcon", tmp_path / "views", TOOLS)
    assert report["fallback_tools"] == ["t1"] and report["fell_back_to_d0"] == 1
    assert report["failed_by_error"] == {"BadRequestError": 2}  # every failure, by kind


def test_rule3_is_checked_before_any_call(tmp_path: Path) -> None:
    guard = V.LeakGuard([])
    leaky = ToolRow(
        tool_id="t9", name="t9", category="web", d0_text='{"name": "t9", "see": "web_query_4"}'
    )
    ep = Endpoint()
    with pytest.raises(V.LeakError):
        V.generate(
            "dcon", [*TOOLS, leaky], ep.generator(), TEMPLATE, tmp_path / "l.jsonl", guard, GEN
        )
    assert ep.requests == []


# --- Tool lists, export, samples ---------------------------------------------------------------


def test_read_tool_ids_formats(tmp_path: Path) -> None:
    pilot = tmp_path / "pilot_tools.json"
    pilot.write_text(json.dumps({"n_tools": 2, "tool_ids": ["b", "a", "b"]}))
    assert V.read_tool_ids(pilot) == ["b", "a"]
    (tmp_path / "list.json").write_text('["c", "d"]')
    assert V.read_tool_ids(tmp_path / "list.json") == ["c", "d"]
    (tmp_path / "ids.txt").write_text("e\n\nf\n")
    assert V.read_tool_ids(tmp_path / "ids.txt") == ["e", "f"]
    (tmp_path / "bad.json").write_text('{"tools": []}')
    with pytest.raises(ValueError, match="tool_ids"):
        V.read_tool_ids(tmp_path / "bad.json")


def test_real_pilot_tool_list_reads() -> None:
    path = REPO_ROOT / "results" / "pilot" / "pilot_tools.json"
    if not path.exists():
        pytest.skip("no pilot tool list in this checkout")
    ids = V.read_tool_ids(path)
    assert len(ids) == json.loads(path.read_text())["n_tools"]


def _generated(tmp_path: Path, tools: list[ToolRow]) -> Path:
    views = tmp_path / "views"
    V.generate(
        "dcon",
        tools,
        V.MockGenerator(reply=lambda _: "Desc."),
        TEMPLATE,
        views / "logs" / "dcon.jsonl",
        GUARD,
        GEN,
    )
    from odtr.contracts import write_parquet

    write_parquet(views / "dcon.parquet", V.assemble(tools, views / "logs" / "dcon.jsonl"))
    return views


def test_export_writes_pilot_view_and_log(tmp_path: Path) -> None:
    views = _generated(tmp_path, TOOLS)
    info = V.export_view("dcon", views, TOOLS, ["t1", "t3"], tmp_path / "pilot")
    view_file = tmp_path / "pilot" / "data" / "views" / "dcon.parquet"
    assert Path(info["view_file"]) == view_file and len(info["view_sha256"]) == 64
    assert (tmp_path / "pilot" / "logs" / "views" / "dcon.jsonl").exists()
    assert {r.tool_id for r in read_parquet(view_file, ViewRow)} == {"t1", "t2", "t3"}


def test_export_refuses_missing_tools_and_renames(tmp_path: Path) -> None:
    views = _generated(tmp_path, TOOLS[:2])
    with pytest.raises(ValueError, match="1 of 3 listed tools"):
        V.export_view("dcon", views, TOOLS, ["t1", "t2", "t3"], tmp_path / "pilot")
    renamed = [TOOLS[0].model_copy(update={"name": "other"}), *TOOLS[1:]]
    with pytest.raises(ValueError, match="Rule 8"):
        V.export_view("dcon", views, renamed, ["t1"], tmp_path / "pilot")


def test_export_allow_failed_needs_a_logged_failure(tmp_path: Path) -> None:
    views = _generated(tmp_path, TOOLS[:2])
    wanted = ["t1", "t2", "t3"]
    with pytest.raises(ValueError, match="1 of 3 listed tools"):  # t3 never called
        V.export_view("dcon", views, TOOLS, wanted, tmp_path / "pilot", allow_failed=True)
    log = views / "logs" / "dcon.jsonl"
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"tool_id": "t3", "ok": False, "error": "output cut"}) + "\n")
    with pytest.raises(ValueError, match="1 of 3 listed tools"):  # still refused by default
        V.export_view("dcon", views, TOOLS, wanted, tmp_path / "pilot")
    info = V.export_view("dcon", views, TOOLS, wanted, tmp_path / "pilot", allow_failed=True)
    assert info["failed"] == ["t3"] and info["tools"] == 2
    assert V.export_view("dcon", views, TOOLS, ["t1"], tmp_path / "pilot")["failed"] == []


def test_samples_are_seeded(tmp_path: Path) -> None:
    rows = [
        ViewRow(tool_id=f"x{i}", name=f"x{i}", text='{"description": "d"}', n_words=2)
        for i in range(50)
    ]
    a = V.samples_markdown("dcon", rows, {}, n=30, seed=1)
    assert a == V.samples_markdown("dcon", rows, {}, n=30, seed=1)
    assert a != V.samples_markdown("dcon", rows, {}, n=30, seed=2)
    assert (
        len([line for line in a.splitlines() if line.startswith("| ") and line[2].isdigit()]) == 30
    )


def test_cli_generate_export_with_mock(tmp_path: Path) -> None:
    from test_data import make_raw

    root = tmp_path / "root"
    make_raw(root, n_tools=4, n_single=8)
    env = {"ODTR_DATA_ROOT": str(root)}
    args = [
        "--dev-per-category",
        "3",
        "--test-per-category",
        "4",
        "--api-total",
        "3",
        "--pilot-per-category",
        "1",
    ]
    assert CliRunner().invoke(app, ["data", "build", *args], env=env).exit_code == 0
    tool_list = tmp_path / "pilot_tools.json"
    tool_list.write_text(json.dumps({"tool_ids": ["web_tool_1", "code_tool_2"]}))
    res = CliRunner().invoke(
        app,
        ["views", "generate", "--view", "d0_queries", "--tool-ids", str(tool_list), "--mock"],
        env=env,
    )
    assert res.exit_code == 0, res.output
    assert "2 tools" in res.output


def test_sample_tools_is_stratified_and_seeded() -> None:
    tools = [
        ToolRow(tool_id=f"{c}{i}", name=f"{c}{i}", category=c, d0_text="{}")
        for c, k in (("web", 50), ("code", 50), ("customized", 3))
        for i in range(k)
    ]
    ids = V.sample_tools(tools, 20, seed=1)
    assert len(ids) == len(set(ids)) == 20
    by_cat = {c: sum(i.startswith(c) for i in ids) for c in ("web", "code", "customized")}
    assert by_cat["customized"] == 3 and abs(by_cat["web"] - by_cat["code"]) <= 1
    assert ids == V.sample_tools(tools, 20, seed=1) != V.sample_tools(tools, 20, seed=2)
    with pytest.raises(ValueError):
        V.sample_tools(tools, 500, seed=1)


def test_generation_report_counts_failures_fallbacks_and_not_use(tmp_path: Path) -> None:
    views = tmp_path / "views"
    log = views / "logs" / "dcon.jsonl"
    texts = {"t1": "Gets data. It should not be used for files.", "t2": "Gets more data."}

    def reply(body: dict) -> object:
        prompt = body["messages"][0]["content"]
        for tool_id, text in texts.items():
            if f"tool_{tool_id[1:]}" in prompt:
                return _chat(text)
        return _chat("Stops", finish="length")

    V.generate("dcon", TOOLS, Endpoint(reply=reply).generator(), TEMPLATE, log, GUARD, GEN)
    from odtr.contracts import write_parquet

    write_parquet(views / "dcon.parquet", V.assemble(TOOLS, log, fallback_d0=True))
    many = [*TOOLS, ToolRow(tool_id="t9", name="tool_9", category="web", d0_text="{}")]
    report = V.generation_report("dcon", views, many)
    assert report["ok"] == 2 and report["failed_by_error"] == {"output cut at max_tokens": 1}
    assert report["fallback_tools"] == ["t3"] and report["in_view"] == 3
    assert report["never_called"] == 1 and report["not_use_sentence"] == "1/2"
    assert report["max_tokens"] == [GEN["max_tokens"]] and len(report["view_sha256"]) == 64
