"""The agent loop (odtr.agent, DEC-11). No model and no network: the graph tests drive it with
scripted models on the fixture catalog."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from odtr.contracts import SplitRow, ViewRow, read_jsonl

pytest.importorskip("langgraph")
pytest.importorskip("bm25s")

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END

from odtr import agent

CARD = "Tool name: {name}\nDescription: {text}"


def _row(qid: str, category: str) -> SplitRow:
    return SplitRow(
        query_id=qid,
        split="dev",
        category=category,
        text=f"request {qid}",
        labeled_tool_id="t01",
        gold_ids=["t01"],
        tooleq_covered=False,
    )


def _view(tool_id: str, name: str, text: str = "does things") -> ViewRow:
    return ViewRow(tool_id=tool_id, name=name, text=text, n_words=len(text.split()))


def _call(name: str, args: dict, i: int = 0) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"c{i}"}])


class Script:
    """A model that answers each turn with the next of `turns` (a function of the messages)."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.calls = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        turn = self.turns[min(self.calls, len(self.turns) - 1)]
        self.calls += 1
        return turn(messages)


# --- Choosing requests -------------------------------------------------------------------------


def test_choose_requests_takes_categories_in_turn():
    rows = [_row("c1", "code"), _row("c2", "code"), _row("w1", "web"), _row("u1", "customized")]
    assert [r.query_id for r in agent.choose_requests(rows, 3)] == ["c1", "u1", "w1"]
    assert [r.query_id for r in agent.choose_requests(rows, None)] == ["c1", "u1", "w1", "c2"]
    # a larger limit extends a smaller one, so a try run's records are reused
    assert agent.choose_requests(rows, 2) == agent.choose_requests(rows, 4)[:2]


def test_choose_requests_by_id_keeps_order_and_refuses_unknown_ids():
    rows = [_row("c1", "code"), _row("w1", "web")]
    assert [r.query_id for r in agent.choose_requests(rows, 1, ["w1", "c1"])] == ["w1", "c1"]
    with pytest.raises(Exception, match="nope"):
        agent.choose_requests(rows, None, ["nope"])


# --- Routing and labels ------------------------------------------------------------------------


def _reply(name: str, status: str = "success") -> ToolMessage:
    return ToolMessage(content="x", name=name, tool_call_id="c", status=status)


def test_after_tools_ends_only_after_a_final_tool_succeeds():
    req = HumanMessage(content="r")
    assert agent.after_tools({"messages": [req, _reply("search_tools")]}) == "agent"
    assert agent.after_tools({"messages": [req, _reply("select_tool")]}) == END
    assert agent.after_tools({"messages": [req, _reply("no_suitable_tool")]}) == END
    # an unknown name is an error reply: the model gets another turn
    assert agent.after_tools({"messages": [req, _reply("select_tool", "error")]}) == "agent"
    # several calls in one turn: any successful final tool ends the run
    both = [req, _reply("select_tool"), _reply("search_tools")]
    assert agent.after_tools({"messages": both}) == END
    # an older turn's final tool doesn't count
    old = [req, _reply("select_tool"), AIMessage(content="hm"), _reply("search_tools")]
    assert agent.after_tools({"messages": old}) == "agent"


def test_episode_labels_tell_apart_tools_with_the_same_name():
    ep = agent.Episode(max_searches=3)
    assert ep.label(_view("a", "weather")) == "weather"
    assert ep.label(_view("b", "Weather")) == "Weather [2]"
    assert ep.label(_view("c", "weather")) == "weather [3]"
    assert ep.label(_view("a", "weather")) == "weather"  # a tool keeps its label
    assert ep.label(_view("d", "news")) == "news"


# --- The graph on the fixture catalog ----------------------------------------------------------


@pytest.fixture
def catalog(fixture_data_root):
    from odtr.config import load_base
    from odtr.contracts import read_parquet
    from odtr.retrieval import retriever_settings

    base = load_base()
    rows = read_parquet(fixture_data_root / "views" / "d0.parquet", ViewRow)
    return agent.Catalog(rows, rows, retriever_settings("bm25s", base), 6000)


@pytest.fixture
def dev(fixture_data_root):
    return {r.query_id: r for r in read_jsonl(fixture_data_root / "splits" / "dev.jsonl", SplitRow)}


def _solve(row, catalog, model, max_searches=3):
    return agent.solve(row, "run", catalog, model, 5, max_searches, CARD)


def test_mock_model_searches_once_and_selects_the_top_result(catalog, dev):
    row = dev["q05"]
    rec = _solve(row, catalog, agent.MockModel())
    top = catalog.search(row.text, 5)[0].tool_id
    assert rec.outcome == "selected" and rec.selected_tool_id == top
    assert rec.n_searches == 1 and rec.searches[0]["query"] == row.text
    assert rec.model_calls == 2
    assert rec.correct == (top in row.gold_ids)
    assert [s["role"] for s in rec.trajectory] == ["agent", "tool", "agent", "tool"]


def test_unknown_name_is_an_error_the_model_can_correct(catalog, dev):
    row = dev["q05"]
    gold = row.gold_ids[0]
    names = {r.tool_id: r.name for r in catalog.prompt.values()}
    model = Script(
        lambda m: _call("search_tools", {"query": row.text}, 0),
        lambda m: _call("select_tool", {"name": "no_such_tool"}, 1),
        lambda m: _call("select_tool", {"name": names[gold]}, 2),
    )
    rec = _solve(row, catalog, model)
    errors = [s for s in rec.trajectory if s["role"] == "tool" and s["status"] == "error"]
    assert len(errors) == 1 and "no_such_tool" in errors[0]["text"]
    if rec.gold_seen:  # the gold tool was shown, so its name is accepted
        assert rec.outcome == "selected" and rec.correct
    else:  # never shown: the name is refused again and the run hits its step limit
        assert rec.outcome == "step_limit"


def test_search_limit_then_step_limit(catalog, dev):
    always_search = Script(lambda m: _call("search_tools", {"query": "python"}, len(m)))
    rec = _solve(dev["q05"], catalog, always_search, max_searches=2)
    assert rec.outcome == "step_limit" and rec.selected_tool_id is None and not rec.correct
    assert rec.n_searches == 2  # the third search was refused
    assert always_search.calls <= agent.recursion_limit(2)


def test_no_tool_call_ends_the_run_without_a_decision(catalog, dev):
    rec = _solve(dev["q05"], catalog, Script(lambda m: AIMessage(content="I don't know.")))
    assert rec.outcome == "no_decision" and rec.n_searches == 0 and not rec.correct


def test_no_suitable_tool_is_an_answer_scored_incorrect(catalog, dev):
    model = Script(
        lambda m: _call("search_tools", {"query": "x"}, 0),
        lambda m: _call("no_suitable_tool", {}, 1),
    )
    rec = _solve(dev["q05"], catalog, model)
    assert rec.outcome == "no_suitable_tool" and not rec.correct


# --- The command -------------------------------------------------------------------------------


def _run(runs_dir, *args):
    from odtr.cli import app

    return CliRunner().invoke(
        app, ["agent", "run", "--model", "mock", "--runs-dir", str(runs_dir), *args]
    )


def test_run_command_records_resumes_and_grows(fixture_data_root, tmp_path):
    runs = tmp_path / "runs"
    first = _run(runs, "--limit", "2")
    assert first.exit_code == 0, first.output
    run_dir = runs / agent.make_run_id("mock", "d0", "d0", "dev")
    assert len(read_jsonl(run_dir / "records.jsonl", agent.AgentRecord)) == 2

    again = _run(runs, "--limit", "3")  # one new request; the first two are kept
    assert again.exit_code == 0, again.output
    assert "2 already done" in again.output
    records = read_jsonl(run_dir / "records.jsonl", agent.AgentRecord)
    assert len({r.query_id for r in records}) == len(records) == 3

    summary = json.loads((run_dir / "summary.json").read_text())
    assert summary["requests"] == 3 and sum(summary["outcomes"].values()) == 3

    changed = _run(runs, "--limit", "3", "--k", "4")  # other settings: refused
    assert changed.exit_code != 0 and "k" in changed.output


def test_run_command_refuses_the_locked_test_split(fixture_data_root, tmp_path):
    result = _run(tmp_path / "runs", "--limit", "1", "--split", "test")
    assert result.exit_code != 0
