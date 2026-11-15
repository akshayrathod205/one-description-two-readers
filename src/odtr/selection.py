"""STUB (WS-0 bootstrap). Owner: WS-C. Replace the mock selector with the OpenAI-compatible
client, the DEC-9 parser, bounded async concurrency, and the run-matrix command (PLAN.md Phase 6).

What the real runner must keep from this stub:
- Rule 1: the run config goes through `odtr.config.load_run_config`.
- Rule 2: oracle runs verify `pools/oracle/MANIFEST.json` before the first call.
- Rule 4: `assert_split_allowed` before anything else.
- Rule 5 and Rule 7: one call per query, one record per call, no retries. A call that raises is
  logged as a failure record (`error` set, scored incorrect), never skipped.
- Resume skips (query_id, trial_id) pairs already in records.jsonl, including failures, and
  refuses to resume a run whose config hash changed.
- manifest.json at start and on completion; summary.json on completion.
"""

from __future__ import annotations

import getpass
import platform
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from odtr.config import REPO_ROOT, ResolvedConfig, data_path, data_root, load_run_config
from odtr.contracts import (
    ErrorInfo,
    PoolRow,
    RunManifest,
    RunRecord,
    RunSummary,
    SplitRow,
    ViewRow,
    append_jsonl,
    read_json,
    read_jsonl,
    read_parquet,
    write_json,
)
from odtr.manifest import MANIFEST_NAME, assert_split_allowed, sha256_file, verify_manifest

app = typer.Typer(help="Selector runs (S-6). STUB: mock selector only.", no_args_is_help=True)

MOCK_SELECTOR = "mock"
MOCK_BACKEND = "mock (no model; fixtures only)"
# Fixture queries on which the mock selector misbehaves, to exercise the failure paths.
MOCK_ERROR_QUERY_IDS = frozenset({"q03"})  # the call raises -> failure record
MOCK_UNPARSEABLE_QUERY_IDS = frozenset({"q06"})  # output names no candidate -> parse failure


class MockSelectorError(RuntimeError):
    """Raised by the mock selector to simulate a failed call (timeout, HTTP error, ...)."""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def mock_select(
    query_id: str, query: str, cards: list[ViewRow], system: str, user: str
) -> tuple[str, int, int]:
    """Deterministic stand-in for the LLM. Never sees gold labels: it names, in backticks, the
    card sharing the most words with the query (first in shown order on ties), so prompt-view
    text changes its answers. Returns (raw_output, prompt_tokens, completion_tokens); token
    counts are whitespace word counts."""
    if query_id in MOCK_ERROR_QUERY_IDS:
        raise MockSelectorError(f"simulated backend failure for {query_id}")
    if query_id in MOCK_UNPARSEABLE_QUERY_IDS:
        raw = "I am not sure."
    else:
        qw = _words(query)
        best = max(cards, key=lambda c: len(qw & _words(f"{c.name} {c.text}")))
        raw = f"`{best.name}`"
    return raw, len(system.split()) + len(user.split()), len(raw.split())


def parse_output(raw: str, candidates: list[tuple[str, str]]) -> tuple[str | None, str | None]:
    """Proposed DEC-9 rule: strip whitespace, quotes, and backticks; exact match on a candidate
    name; else a unique case-insensitive match. Returns (parsed_name, tool_id) or (None, None)."""
    cleaned = raw.strip().strip("`'\"").strip()
    exact = [(n, t) for t, n in candidates if n == cleaned]
    if len(exact) == 1:
        return exact[0]
    folded = [(n, t) for t, n in candidates if n.lower() == cleaned.lower()]
    if len(folded) == 1:
        return folded[0]
    return None, None


def render_prompt(cfg: ResolvedConfig, query: str, cards: list[ViewRow]) -> tuple[str, str]:
    """System prompt and user message. Cards are rendered in pool order."""
    sel = cfg.base["selection"]
    system = (REPO_ROOT / sel["system_prompt"]).read_text(encoding="utf-8").strip()
    card_tpl = (REPO_ROOT / sel["card_template"]).read_text(encoding="utf-8")
    body = "\n".join(card_tpl.format(name=c.name, text=c.text) for c in cards)
    return system, f"Request: {query}\n\nCandidate tools:\n\n{body}"


def make_run_id(cfg: ResolvedConfig, trial_id: int) -> str:
    cond = cfg.condition_id.replace("/", "__")
    return f"{cfg.run.split}__{cond}__{cfg.run.selector}__t{trial_id}"


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _now() -> datetime:
    return datetime.now(UTC)


def _pool_path(cfg: ResolvedConfig) -> Path:
    pool_split = "test" if cfg.run.split == "api_subset" else cfg.run.split
    pools = data_path("pools", cfg.base)
    if cfg.run.pool_type == "oracle":
        return pools / "oracle" / f"{pool_split}.jsonl"
    return pools / "retrieved" / cfg.run.retriever / cfg.run.index_view / f"{pool_split}.jsonl"


def run(run_config: Path, runs_dir: Path, trial_id: int = 0, limit: int | None = None) -> Path:
    """Run one config. `limit` stops after that many new calls (to test resume)."""
    cfg = load_run_config(run_config)
    assert_split_allowed(cfg.run.split, views_dir=data_path("views", cfg.base))
    if cfg.run.selector != MOCK_SELECTOR:
        raise NotImplementedError("the stub runner only supports `selector: mock` (WS-C)")

    root = data_root()
    pool_path = _pool_path(cfg)
    inputs = [pool_path]
    if cfg.run.pool_type == "oracle":
        verify_manifest(pool_path.parent)  # Rule 2
        inputs.append(pool_path.parent / MANIFEST_NAME)
    split_path = data_path("splits", cfg.base) / f"{cfg.run.split}.jsonl"
    view_path = data_path("views", cfg.base) / f"{cfg.run.prompt_view}.parquet"
    inputs += [split_path, view_path]

    queries = read_jsonl(split_path, SplitRow)
    pools = {p.query_id: p for p in read_jsonl(pool_path, PoolRow)}
    views = {v.tool_id: v for v in read_parquet(view_path, ViewRow)}
    missing = [q.query_id for q in queries if q.query_id not in pools]
    if missing:
        raise ValueError(f"no pool for queries {missing} in {pool_path}")

    run_id = make_run_id(cfg, trial_id)
    run_dir = Path(runs_dir) / run_id
    records_path, manifest_path = run_dir / "records.jsonl", run_dir / "manifest.json"
    created_at = _now()
    done: set[tuple[str, int]] = set()
    if manifest_path.exists():
        prior = read_json(manifest_path, RunManifest)
        if prior.config_hash != cfg.config_hash:
            raise RuntimeError(f"{run_id} exists with a different config hash; refusing to resume")
        created_at = prior.created_at
    if records_path.exists():
        done = {(r.query_id, r.trial_id) for r in read_jsonl(records_path, RunRecord)}

    git_commit = _git_commit()
    manifest = RunManifest(
        run_id=run_id,
        condition_id=cfg.condition_id,
        trial_id=trial_id,
        status="running",
        owner=getpass.getuser(),
        git_commit=git_commit,
        config_hash=cfg.config_hash,
        config={"base": cfg.base, "run": cfg.run.model_dump(mode="json")},
        selector=cfg.run.selector,
        selector_revision=MOCK_SELECTOR,
        backend=MOCK_BACKEND,
        models={},
        data_hashes={p.relative_to(root).as_posix(): sha256_file(p) for p in inputs},
        seeds={"global_seed": cfg.base["global_seed"]},
        hardware={"platform": platform.platform(), "python": platform.python_version()},
        n_expected=len(queries),
        created_at=created_at,
    )
    write_json(manifest_path, manifest)

    calls = 0
    for q in queries:
        if (q.query_id, trial_id) in done:
            continue
        if limit is not None and calls >= limit:
            break
        append_jsonl(records_path, _call(cfg, run_id, trial_id, git_commit, q, pools, views))
        calls += 1

    records = read_jsonl(records_path, RunRecord) if records_path.exists() else []
    keys = [(r.query_id, r.trial_id) for r in records]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{run_id}: duplicate records (Rule 7)")
    if len(records) == len(queries):
        manifest = manifest.model_copy(update={"status": "complete", "completed_at": _now()})
        write_json(manifest_path, manifest)
        write_json(run_dir / "summary.json", RunSummary.from_records(records, MOCK_BACKEND))
    return run_dir


def _call(
    cfg: ResolvedConfig,
    run_id: str,
    trial_id: int,
    git_commit: str,
    q: SplitRow,
    pools: dict[str, PoolRow],
    views: dict[str, ViewRow],
) -> RunRecord:
    pool = pools[q.query_id]
    cards = [views[t] for t in pool.candidates]
    system, user = render_prompt(cfg, q.text, cards)
    raw = parsed_name = parsed_id = error = None
    prompt_tokens = completion_tokens = latency = None
    started = _now()
    t0 = time.perf_counter()
    try:
        raw, prompt_tokens, completion_tokens = mock_select(q.query_id, q.text, cards, system, user)
        latency = time.perf_counter() - t0
        parsed_name, parsed_id = parse_output(raw, [(c.tool_id, c.name) for c in cards])
    except Exception as e:  # noqa: BLE001 - every failure becomes a record (Rule 7)
        error = ErrorInfo(type=type(e).__name__, message=str(e))
    finished = _now()

    retrieved = cfg.run.pool_type == "retrieved"
    ranks = {t.tool_id: t.rank for t in pool.retrieved_list}
    return RunRecord(
        run_id=run_id,
        trial_id=trial_id,
        condition_id=cfg.condition_id,
        git_commit=git_commit,
        config_hash=cfg.config_hash,
        timestamp=_now(),
        started_at=started,
        finished_at=finished,
        query_id=q.query_id,
        category=q.category,
        split=cfg.run.split,
        selector=cfg.run.selector,
        selector_revision=MOCK_SELECTOR,
        retriever=cfg.run.retriever,
        index_view=cfg.run.index_view,
        prompt_view=cfg.run.prompt_view,
        pool_type=cfg.run.pool_type,
        candidates=pool.candidates,
        retrieved_list=pool.retrieved_list if retrieved else None,
        gold_ids=q.gold_ids,
        gold_ranks=[ranks.get(g) for g in q.gold_ids] if retrieved else None,
        gold_injected=None if retrieved else pool.gold_injected,
        raw_output=raw,
        parsed_name=parsed_name if error is None else None,
        parsed_tool_id=parsed_id if error is None else None,
        parse_failure=error is None and parsed_id is None,
        correct=error is None and parsed_id in q.gold_ids,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        latency_s=latency,
        error=error,
    )


@app.command("run")
def run_cmd(
    run_config: Path,
    runs_dir: Annotated[Path, typer.Option(help="Where run directories go.")] = REPO_ROOT / "runs",
    trial_id: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int | None, typer.Option(help="Stop after N new calls (testing).")] = None,
) -> None:
    """Run one run config with the mock selector."""
    run_dir = run(run_config, runs_dir, trial_id=trial_id, limit=limit)
    typer.echo(f"run: {run_dir}")
