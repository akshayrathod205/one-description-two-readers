"""The agent loop (DEC-11): a LangGraph agent that searches the whole ToolRet catalog itself.

The controlled study gives the selector a fixed pool of 10 retrieved tools. Here the model
writes its own search queries, may search again when the results don't fit, and ends by
choosing a tool or saying none fits. Reported separately from the controlled study.

    START -> agent -> tools -> agent -> tools -> ... -> END

Two nodes, the assistant/ToolNode loop from DADA3's fixer:
- `agent`: the chat model (Gemini 3.5 Flash-Lite by default), with three tools bound.
- `tools`: LangGraph's ToolNode, which runs the tools the model called.
After `tools`, `after_tools` ends the run once `select_tool` or `no_suitable_tool` has run;
otherwise the model gets another turn. If the model answers without a tool call, the run ends.

The tools:
- `search_tools(query)`: BM25 over the catalog's **index view**; returns the top k tools as
  cards with the **prompt view** text (the study's two readers: the retriever reads one text,
  the model another). At most `max_searches` searches per request.
- `select_tool(name)`: the final answer. The name must be one the model has seen in a search
  result; otherwise it gets an error and can try again.
- `no_suitable_tool()`: the final answer when nothing it found fits. Scored incorrect, since
  every query in the splits has a gold tool in the catalog.

Cards reuse the selector's card template, DEC-9 card cap and parser, so a name is matched the
same way as in the controlled study. Each request writes one record to
`runs/agent/<run_id>/records.jsonl`; a rerun skips requests already recorded, so a run can be
stopped and continued, or grown with a larger `--limit`.

Commands: `odtr agent run --limit 5` (a try run), `odtr agent summary <run dir>`,
`odtr agent show <run dir> <query_id>`, `odtr agent graph` (the graph as a Mermaid diagram). `--model mock` runs the whole loop with a scripted
stand-in for the model: no API key, no cost.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import BaseModel

from odtr.config import REPO_ROOT, data_path, load_base
from odtr.contracts import SplitRow, ViewRow, append_jsonl, read_jsonl, read_parquet
from odtr.manifest import assert_split_allowed, sha256_file
from odtr.retrieval import retriever_settings
from odtr.selection import (
    _git_commit,
    cap_card_text,
    drop_partial_record,
    model_entry,
    parse_output,
)

app = typer.Typer(help="The agent loop (DEC-11): LangGraph + Gemini.", no_args_is_help=True)

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # the DEC-2 entry in configs/models.yaml (`api` group)
MOCK_MODEL = "mock"
DEFAULT_RUNS_DIR = REPO_ROOT / "runs" / "agent"
# bm25s with the settings Tool-REX used (configs/base.yaml, `retrieval.retrievers.bm25s`).
SEARCH_RETRIEVER = "bm25s"
DEFAULT_K = 10  # the study's k
DEFAULT_MAX_SEARCHES = 3
# The run stops after this many requests fail in a row (a bad key, an exhausted quota).
MAX_ERRORS_IN_A_ROW = 3
FINAL_TOOLS = ("select_tool", "no_suitable_tool")

AGENT_PROMPT = """\
You help a user by finding the one tool, in a catalog of about 44,000 tools, that best \
fulfils their request. You do not run the tool.

- Call search_tools with a short search query. It returns up to {k} tools, each with a name \
and a description. You may search up to {max_searches} times; if the results do not fit the \
request, search again with different words.
- When a tool you have seen fulfils the request, call select_tool with its exact name, as shown.
- If no tool you have seen fits the request after searching, call no_suitable_tool.
- Always finish by calling select_tool or no_suitable_tool."""


# --- The catalog search ------------------------------------------------------------------------


class Catalog:
    """BM25 over the index view; results are shown with the prompt view's text.

    Built once per run (about a minute for the full catalog) and shared by every request."""

    def __init__(
        self,
        index_rows: Sequence[ViewRow],
        prompt_rows: Sequence[ViewRow],
        settings: dict[str, Any],
        card_max_chars: int | None,
    ):
        import bm25s

        self.index_rows = list(index_rows)
        self.prompt = {r.tool_id: r for r in prompt_rows}
        missing = [r.tool_id for r in self.index_rows if r.tool_id not in self.prompt]
        if missing:  # Rule 8: every tool the search can return has a card
            raise ValueError(f"{len(missing)} tools have no prompt-view text, e.g. {missing[0]}")
        self.card_max_chars = card_max_chars
        self.stopwords = settings.get("stopwords", "en")
        corpus = bm25s.tokenize(
            [r.text for r in self.index_rows], stopwords=self.stopwords, show_progress=False
        )
        self.bm25 = bm25s.BM25(
            k1=float(settings["k1"]), b=float(settings["b"]), method=settings["method"]
        )
        self.bm25.index(corpus, show_progress=False)

    def search(self, query: str, k: int) -> list[ViewRow]:
        """The top k tools for `query`, as prompt-view rows, best first, card cap applied."""
        import bm25s

        tokens = bm25s.tokenize(
            [query], stopwords=self.stopwords, return_ids=False, show_progress=False
        )
        ids, scores = self.bm25.retrieve(
            [tokens[0] or ["none"]], k=min(k, len(self.index_rows)), show_progress=False
        )
        hits = [self.index_rows[int(j)].tool_id for j, s in zip(ids[0], scores[0]) if s > 0]
        return cap_card_text([self.prompt[t] for t in hits], self.card_max_chars)


# --- One request: what the model has seen, and its answer --------------------------------------


@dataclass
class Episode:
    """What the tools remember while the agent works on one request."""

    max_searches: int
    searches: list[dict[str, Any]] = field(default_factory=list)  # {query, tool_ids}
    labels: dict[str, str] = field(default_factory=dict)  # tool_id -> name as shown
    selected: str | None = None  # tool_id
    no_suitable: bool = False

    def label(self, row: ViewRow) -> str:
        """The name shown for a tool. Two different tools with the same name (ignoring case)
        are told apart as "name [2]", "name [3]", ..., as DEC-9 does within a pool; a tool
        keeps its label across searches."""
        if row.tool_id not in self.labels:
            name = row.name.lower()
            same = sum(
                1
                for shown in self.labels.values()
                if shown.lower() == name or shown.lower().startswith(name + " [")
            )
            self.labels[row.tool_id] = row.name if same == 0 else f"{row.name} [{same + 1}]"
        return self.labels[row.tool_id]

    def candidates(self) -> list[tuple[str, str]]:
        """Every tool shown so far, as (tool_id, shown name), for the DEC-9 parser."""
        return list(self.labels.items())


def render_results(episode: Episode, rows: Sequence[ViewRow], card_template: str) -> str:
    if not rows:
        return "No tools matched this search. Try other words."
    return "\n\n".join(
        card_template.format(name=episode.label(r), text=r.text).strip() for r in rows
    )


def make_tools(catalog: Catalog, episode: Episode, k: int, card_template: str) -> list:
    """The three tools, bound to this request's episode."""
    from langchain_core.tools import tool

    @tool
    def search_tools(query: str) -> str:
        """Search the tool catalog. query: a short description of what the tool must do."""
        if len(episode.searches) >= episode.max_searches:
            raise ValueError(
                f"You have used all {episode.max_searches} searches. "
                "Call select_tool or no_suitable_tool now."
            )
        rows = catalog.search(query, k)
        episode.searches.append({"query": query, "tool_ids": [r.tool_id for r in rows]})
        return render_results(episode, rows, card_template)

    @tool
    def select_tool(name: str) -> str:
        """Choose the tool that fulfils the request. name: its exact name, as shown."""
        _, tool_id = parse_output(name, episode.candidates())
        if tool_id is None:
            raise ValueError(
                f"{name!r} is not the name of a tool you have seen. Use a name exactly as "
                "shown in the search results."
            )
        episode.selected = tool_id
        return f"Selected {episode.labels[tool_id]}."

    @tool
    def no_suitable_tool() -> str:
        """Say that no tool you have seen fulfils the request."""
        episode.no_suitable = True
        return "Noted: no suitable tool."

    return [search_tools, select_tool, no_suitable_tool]


# --- The graph ---------------------------------------------------------------------------------


def after_tools(state: dict[str, Any]) -> str:
    """After the tools run: stop once a final tool has succeeded, otherwise back to the model.
    Looks at every tool reply to the model's last turn, since it may call several tools."""
    from langchain_core.messages import ToolMessage
    from langgraph.graph import END

    for message in reversed(state["messages"]):
        if not isinstance(message, ToolMessage):
            break
        if message.name in FINAL_TOOLS and message.status != "error":
            return END
    return "agent"


def build_graph(model: Any, tools: list, system_prompt: str):
    """START -> agent -> (tools -> agent)* -> END. `model` is a chat model or MockModel."""
    from langchain_core.messages import SystemMessage
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode, tools_condition

    model_with_tools = model.bind_tools(tools)
    sys_msg = SystemMessage(content=system_prompt)

    def agent(state: MessagesState) -> dict:
        return {"messages": [model_with_tools.invoke([sys_msg, *state["messages"]])]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", agent)
    # handle_tool_errors: a tool that raises (an unknown name, no searches left) becomes an
    # error reply the model reads, instead of ending the run.
    builder.add_node("tools", ToolNode(tools, handle_tool_errors=True))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition, ["tools", END])
    builder.add_conditional_edges("tools", after_tools, ["agent", END])
    return builder.compile()


def recursion_limit(max_searches: int) -> int:
    """Graph steps allowed: each turn is two steps (agent, tools). Room for every search, a
    final answer, and two corrections (an unknown name, a search past the limit)."""
    return 2 * (max_searches + 3) + 1


# --- The model ---------------------------------------------------------------------------------


class MockModel:
    """A scripted stand-in for the chat model, for tests and a run with no API key: it searches
    once with the request's text, then selects the first result (or says none fits)."""

    def bind_tools(self, tools: list) -> MockModel:
        return self

    def invoke(self, messages: list) -> Any:
        from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

        last = messages[-1]
        if isinstance(last, HumanMessage):
            return _call("search_tools", {"query": last.content})
        if isinstance(last, ToolMessage) and last.name == "search_tools":
            first = next(
                (line for line in last.content.splitlines() if line.startswith("Tool name: ")),
                None,
            )
            if first is None:
                return _call("no_suitable_tool", {})
            return _call("select_tool", {"name": first.removeprefix("Tool name: ")})
        return AIMessage(content="Done.")


def _call(name: str, args: dict[str, Any]) -> Any:
    from langchain_core.messages import AIMessage

    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"call_{name}", "type": "tool_call"}],
        usage_metadata={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    )


def build_model(name: str, rpm: float | None) -> Any:
    """The chat model for a pinned `configs/models.yaml` entry (Rule 6), or the mock.

    Gemini 3 can't turn thinking off, so the entry's `reasoning_effort` (minimal) is sent, as in
    the controlled study (DEC-2). No temperature: Flash-Lite uses fixed sampling defaults."""
    if name == MOCK_MODEL:
        return MockModel()
    from langchain_google_genai import ChatGoogleGenerativeAI

    entry = model_entry(name)
    key_env = entry.get("api_key_env", "GEMINI_API_KEY")
    key = os.environ.get(key_env)
    if not key:
        raise typer.BadParameter(f"{key_env} is not set; put it in .env (see .env.example)")
    kwargs: dict[str, Any] = {}
    effort = (entry.get("extra_body") or {}).get("reasoning_effort")
    if effort and effort != "none":
        kwargs["reasoning_effort"] = effort
    if rpm:
        from langchain_core.rate_limiters import InMemoryRateLimiter

        kwargs["rate_limiter"] = InMemoryRateLimiter(requests_per_second=rpm / 60)
    return ChatGoogleGenerativeAI(
        model=entry["model_id"], google_api_key=key, max_retries=6, **kwargs
    )


# --- Records -----------------------------------------------------------------------------------

Outcome = Literal["selected", "no_suitable_tool", "no_decision", "step_limit"]


class AgentRecord(BaseModel):
    """One request: what the agent searched, what it chose, and whether that was right."""

    run_id: str
    query_id: str
    category: str
    split: str
    request: str
    gold_ids: list[str]
    outcome: Outcome
    selected_tool_id: str | None
    correct: bool
    searches: list[dict[str, Any]]  # [{query, tool_ids}], in order
    n_searches: int
    gold_seen: bool  # a gold tool was in some search result
    gold_rank_first_search: int | None  # its rank in the first search, 1 = top
    model_calls: int
    input_tokens: int
    output_tokens: int
    latency_s: float
    trajectory: list[dict[str, Any]]  # every message after the request, compact


def _text(message: Any) -> str:
    """A message's text, without Gemini's thought signatures or other non-text parts."""
    return str(message.text or "")


def trajectory(messages: Sequence[Any]) -> list[dict[str, Any]]:
    """The conversation in a compact form. Search results are kept as the names shown, since
    the full cards are in the view files."""
    from langchain_core.messages import AIMessage, ToolMessage

    steps = []
    for m in messages:
        if isinstance(m, AIMessage):
            steps.append(
                {
                    "role": "agent",
                    "text": _text(m),
                    "tool_calls": [{"name": c["name"], "args": c["args"]} for c in m.tool_calls],
                }
            )
        elif isinstance(m, ToolMessage):
            content = _text(m)
            if m.name == "search_tools" and m.status != "error":
                names = [
                    line.removeprefix("Tool name: ")
                    for line in content.splitlines()
                    if line.startswith("Tool name: ")
                ]
                content = "shown: " + "; ".join(names) if names else content
            steps.append({"role": "tool", "name": m.name, "status": m.status, "text": content})
    return steps


def make_record(
    run_id: str,
    row: SplitRow,
    episode: Episode,
    messages: Sequence[Any],
    hit_step_limit: bool,
    latency_s: float,
) -> AgentRecord:
    from langchain_core.messages import AIMessage

    if episode.selected is not None:
        outcome: Outcome = "selected"
    elif episode.no_suitable:
        outcome = "no_suitable_tool"
    elif hit_step_limit:
        outcome = "step_limit"
    else:
        outcome = "no_decision"
    gold = set(row.gold_ids)
    first = episode.searches[0]["tool_ids"] if episode.searches else []
    ai = [m for m in messages if isinstance(m, AIMessage)]
    usage = [m.usage_metadata or {} for m in ai]
    return AgentRecord(
        run_id=run_id,
        query_id=row.query_id,
        category=row.category,
        split=row.split,
        request=row.text,
        gold_ids=row.gold_ids,
        outcome=outcome,
        selected_tool_id=episode.selected,
        correct=episode.selected in gold,
        searches=episode.searches,
        n_searches=len(episode.searches),
        gold_seen=any(t in gold for s in episode.searches for t in s["tool_ids"]),
        gold_rank_first_search=next((i + 1 for i, t in enumerate(first) if t in gold), None),
        model_calls=len(ai),
        input_tokens=sum(u.get("input_tokens", 0) for u in usage),
        output_tokens=sum(u.get("output_tokens", 0) for u in usage),
        latency_s=round(latency_s, 3),
        trajectory=trajectory(messages[1:]),  # messages[0] is the request
    )


def solve(
    row: SplitRow,
    run_id: str,
    catalog: Catalog,
    model: Any,
    k: int,
    max_searches: int,
    card_template: str,
) -> AgentRecord:
    """Run the agent on one request and return its record."""
    from langchain_core.messages import HumanMessage
    from langgraph.errors import GraphRecursionError

    episode = Episode(max_searches=max_searches)
    graph = build_graph(
        model,
        make_tools(catalog, episode, k, card_template),
        AGENT_PROMPT.format(k=k, max_searches=max_searches),
    )
    start = time.perf_counter()
    messages: list[Any] = [HumanMessage(content=row.text)]
    hit_step_limit = False
    try:
        for state in graph.stream(
            {"messages": messages},
            {"recursion_limit": recursion_limit(max_searches)},
            stream_mode="values",
        ):
            messages = state["messages"]
    except GraphRecursionError:
        hit_step_limit = True
    return make_record(run_id, row, episode, messages, hit_step_limit, time.perf_counter() - start)


# --- Choosing requests, and the run ------------------------------------------------------------


def choose_requests(
    rows: Sequence[SplitRow], limit: int | None, query_ids: Sequence[str] = ()
) -> list[SplitRow]:
    """The requests to run. With `query_ids`, those (in that order). Otherwise the first `limit`
    of the split with the categories taken in turn (code, customized, web, code, ...), each in
    file order, so a small try run covers every category and a larger one extends it."""
    if query_ids:
        by_id = {r.query_id: r for r in rows}
        unknown = [q for q in query_ids if q not in by_id]
        if unknown:
            raise typer.BadParameter(f"not in this split: {', '.join(unknown)}")
        return [by_id[q] for q in query_ids]
    groups: dict[str, list[SplitRow]] = defaultdict(list)
    for r in rows:
        groups[r.category].append(r)
    ordered = []
    for i in range(max((len(g) for g in groups.values()), default=0)):
        ordered += [groups[c][i] for c in sorted(groups) if i < len(groups[c])]
    return ordered if limit is None else ordered[:limit]


def make_run_id(model: str, index_view: str, prompt_view: str, split: str) -> str:
    return f"agent__{split}__{index_view}-{prompt_view}__{model}"


def done_query_ids(records_path: Path) -> set[str]:
    if not records_path.is_file():
        return set()
    drop_partial_record(records_path)  # a run killed mid-write leaves half a line
    return {r.query_id for r in read_jsonl(records_path, AgentRecord)}


def run_settings(
    model: str, index_view: str, prompt_view: str, split: str, k: int, max_searches: int
) -> dict[str, Any]:
    """What must stay the same for records to belong to one run. Resume refuses a change."""
    base = load_base()
    views = data_path("views", base)
    return {
        "model": model,
        "model_entry": None if model == MOCK_MODEL else model_entry(model),
        "index_view": index_view,
        "prompt_view": prompt_view,
        "split": split,
        "k": k,
        "max_searches": max_searches,
        "search": {SEARCH_RETRIEVER: retriever_settings(SEARCH_RETRIEVER, base)},
        "card_max_chars": base["selection"].get("card_max_chars"),
        "prompt_sha256": hashlib.sha256(AGENT_PROMPT.encode()).hexdigest(),
        "card_template_sha256": sha256_file(REPO_ROOT / base["selection"]["card_template"]),
        "view_sha256": {
            v: sha256_file(views / f"{v}.parquet") for v in sorted({index_view, prompt_view})
        },
    }


def start_run(run_dir: Path, settings: dict[str, Any]) -> None:
    """Write manifest.json, or check that a resumed run has the same settings."""
    path = run_dir / "manifest.json"
    if path.is_file():
        old = json.loads(path.read_text(encoding="utf-8"))["settings"]
        changed = sorted(k for k in settings.keys() | old.keys() if settings.get(k) != old.get(k))
        if changed:
            raise typer.BadParameter(
                f"{run_dir} was run with other settings ({', '.join(changed)}); "
                "use another --runs-dir or delete the run"
            )
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_dir.name,
        "started": datetime.now(UTC).isoformat(),
        "git_commit": _git_commit(),
        "settings": settings,
    }
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# --- Summary -----------------------------------------------------------------------------------


def summarize(records: Sequence[AgentRecord]) -> dict[str, Any]:
    n = len(records)
    if n == 0:
        return {"requests": 0}

    def rate(xs: Sequence[AgentRecord]) -> float:
        return round(sum(r.correct for r in xs) / len(xs), 3) if xs else 0.0

    seen = [r for r in records if r.gold_seen]
    by_cat: dict[str, list[AgentRecord]] = defaultdict(list)
    for r in records:
        by_cat[r.category].append(r)
    return {
        "requests": n,
        "accuracy": rate(records),
        "accuracy_by_category": {c: rate(xs) for c, xs in sorted(by_cat.items())},
        "gold_seen": round(len(seen) / n, 3),
        "accuracy_when_gold_seen": rate(seen),
        "gold_in_first_search": round(
            sum(r.gold_rank_first_search is not None for r in records) / n, 3
        ),
        "outcomes": dict(Counter(r.outcome for r in records)),
        "mean_searches": round(sum(r.n_searches for r in records) / n, 2),
        "mean_model_calls": round(sum(r.model_calls for r in records) / n, 2),
        "input_tokens": sum(r.input_tokens for r in records),
        "output_tokens": sum(r.output_tokens for r in records),
        "mean_latency_s": round(sum(r.latency_s for r in records) / n, 2),
    }


# --- CLI ---------------------------------------------------------------------------------------


@app.command("run")
def run_cmd(
    limit: Annotated[
        int | None, typer.Option(help="How many requests (categories in turn). Default: all.")
    ] = None,
    query_id: Annotated[
        list[str] | None, typer.Option("--query-id", help="Run these requests only. Repeatable.")
    ] = None,
    split: Annotated[str, typer.Option(help="dev, test or api_subset (Rule 4 locks test).")] = (
        "dev"
    ),
    model: Annotated[
        str, typer.Option(help=f"A models.yaml `api` entry, or {MOCK_MODEL!r} (no API calls).")
    ] = DEFAULT_MODEL,
    index_view: Annotated[str, typer.Option(help="The view search_tools ranks.")] = "d0",
    prompt_view: Annotated[str, typer.Option(help="The view the model reads.")] = "d0",
    k: Annotated[int, typer.Option(help="Tools per search.")] = DEFAULT_K,
    max_searches: Annotated[int, typer.Option(help="Searches per request.")] = (
        DEFAULT_MAX_SEARCHES
    ),
    rpm: Annotated[
        float | None, typer.Option(help="Model calls per minute at most (free tier: 15).")
    ] = None,
    runs_dir: Annotated[Path, typer.Option(help="Where run directories go.")] = DEFAULT_RUNS_DIR,
) -> None:
    """Run the agent on `--limit` requests of a split. A rerun continues where it stopped."""
    assert_split_allowed(split)  # Rule 4
    base = load_base()
    rows = read_jsonl(data_path("splits", base) / f"{split}.jsonl", SplitRow)
    chosen = choose_requests(rows, limit, query_id or ())
    run_id = make_run_id(model, index_view, prompt_view, split)
    run_dir = runs_dir / run_id
    start_run(run_dir, run_settings(model, index_view, prompt_view, split, k, max_searches))
    records_path = run_dir / "records.jsonl"
    done = done_query_ids(records_path)
    todo = [r for r in chosen if r.query_id not in done]
    typer.echo(f"{run_id}: {len(chosen)} requests chosen, {len(chosen) - len(todo)} already done")
    if not todo:
        return

    views = data_path("views", base)
    typer.echo(f"indexing {index_view} for search (BM25) ...")
    catalog = Catalog(
        read_parquet(views / f"{index_view}.parquet", ViewRow),
        read_parquet(views / f"{prompt_view}.parquet", ViewRow),
        retriever_settings(SEARCH_RETRIEVER, base),
        base["selection"].get("card_max_chars"),
    )
    card_template = (REPO_ROOT / base["selection"]["card_template"]).read_text(encoding="utf-8")
    chat = build_model(model, rpm)
    errors_in_a_row = 0
    for i, row in enumerate(todo, 1):
        try:
            record = solve(row, run_id, catalog, chat, k, max_searches, card_template)
        except Exception as e:  # an API failure after the client's retries: not recorded
            errors_in_a_row += 1
            typer.echo(f"[{i}/{len(todo)}] {row.query_id}: ERROR {type(e).__name__}: {e}")
            if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
                typer.echo(f"stopping after {errors_in_a_row} errors in a row; rerun to continue")
                raise typer.Exit(1) from e
            continue
        errors_in_a_row = 0
        append_jsonl(records_path, record)
        mark = "correct" if record.correct else "wrong"
        typer.echo(
            f"[{i}/{len(todo)}] {row.query_id}: {record.outcome}, {mark}, "
            f"{record.n_searches} searches, gold seen: {record.gold_seen}"
        )
    _print_summary(run_dir)


def _print_summary(run_dir: Path) -> None:
    records = read_jsonl(run_dir / "records.jsonl", AgentRecord)
    summary = summarize(records)
    (run_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    typer.echo(json.dumps(summary, indent=2))


@app.command("summary")
def summary_cmd(run_dir: Path) -> None:
    """Accuracy, how often the gold tool was found, outcomes and tokens for a run."""
    _print_summary(run_dir)


@app.command("show")
def show_cmd(run_dir: Path, query_id: str) -> None:
    """Print one request's trajectory: every search, what it showed, and the answer."""
    for r in read_jsonl(run_dir / "records.jsonl", AgentRecord):
        if r.query_id == query_id:
            typer.echo(f"request: {r.request}\ngold: {', '.join(r.gold_ids)}\n")
            for step in r.trajectory:
                if step["role"] == "agent":
                    for c in step["tool_calls"]:
                        typer.echo(f"agent -> {c['name']}({json.dumps(c['args'])})")
                    if step["text"]:
                        typer.echo(f"agent: {step['text']}")
                else:
                    typer.echo(f"  {step['name']} [{step['status']}]: {step['text']}")
            typer.echo(
                f"\n{r.outcome}: {r.selected_tool_id} ({'correct' if r.correct else 'wrong'})"
            )
            return
    raise typer.BadParameter(f"{query_id} is not in {run_dir}")


@app.command("graph")
def graph_cmd() -> None:
    """Print the graph as a Mermaid diagram (paste it into mermaid.live), with no model."""
    episode = Episode(max_searches=DEFAULT_MAX_SEARCHES)
    tools = make_tools(None, episode, DEFAULT_K, "")  # type: ignore[arg-type]
    typer.echo(build_graph(MockModel(), tools, "").get_graph().draw_mermaid())
