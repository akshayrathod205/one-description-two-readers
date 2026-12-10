"""Selection (PLAN.md Phase 6; owner WS-C): cards, the DEC-9 parser, the selector clients, the
runner, and the run-matrix expansion.

Rules the runner keeps:
- Rule 1: the run config goes through `odtr.config.load_run_config`.
- Rule 2: oracle runs verify `pools/oracle/MANIFEST.json` before the first call.
- Rule 4: `assert_split_allowed` before anything else.
- Rule 5 and Rule 7: one call per query, one record per call, no retries (the client is built
  with `max_retries=0`). A call that raises is logged as a failure record (`error` set, scored
  incorrect), never skipped.
- Rule 8 (and its FP3 pilot exception): a run refuses to start if a tool in any of its pools has
  no text in the prompt view.
- Resume skips (query_id, trial_id) pairs already in records.jsonl, including failures, and
  refuses to resume a run whose config hash changed.
- manifest.json at start and on completion; summary.json on completion.

Selectors are named in run configs and resolved through `configs/models.yaml` (`selectors` or
`api` group). `mock` is a deterministic stand-in used by the fixture pipeline and CI.
"""

from __future__ import annotations

import asyncio
import getpass
import json
import os
import platform
import re
import subprocess
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Protocol

import typer
import yaml

from odtr.config import (
    REPO_ROOT,
    ConfigError,
    ResolvedConfig,
    data_path,
    data_root,
    load_models,
    load_run_config,
    make_condition_id,
    parse_run_config,
    resolve,
)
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

app = typer.Typer(help="Selector runs (S-6) and the run matrix.", no_args_is_help=True)

MATRIX_PATH = REPO_ROOT / "configs" / "matrix.yaml"
DEFAULT_CONCURRENCY = 4
# One attempt per call (Rule 5). A call slower than this is logged as a failure record.
REQUEST_TIMEOUT_S = 300.0
# Which pool file each split reads. api_subset and pilot read a parent split's pools, filtered.
POOL_SPLIT = {"dev": "dev", "test": "test", "api_subset": "test", "pilot": "dev"}
# Environment variables an endpoint entry falls back to (see .env.example).
DEFAULT_BASE_URL_ENV = "BASE_URL"
DEFAULT_API_KEY_ENV = "API_KEY"
PREFLIGHT_MESSAGE = "Reply with OK."

MOCK_SELECTOR = "mock"
MOCK_BACKEND = "mock (no model; fixtures only)"
# Fixture queries on which the mock selector misbehaves, to exercise the failure paths.
MOCK_ERROR_QUERY_IDS = frozenset({"q03"})  # the call raises -> failure record
MOCK_UNPARSEABLE_QUERY_IDS = frozenset({"q06"})  # output names no candidate -> parse failure


# --- Parser (DEC-9, proposed) ----------------------------------------------------------------

# Formatting a model may wrap around the name: whitespace, quotes, backticks, markdown bold.
_WRAPPING = " \t\r\n`'\"*"
# A leading label copied from the card template, e.g. "Tool name: get_weather".
_LABEL = re.compile(r"^tool(\s*name)?\s*:\s*", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!"
# A trailing call signature that some catalog names carry, e.g. "solve(x, y)" (562 tools), with
# an optional return type, e.g. "describe_object(image_patch: ImagePatch, ...) -> str" (525 more,
# nearly all craft_Vqa; E-C1 r1, 2026-12-08: 8B answered the bare name and was marked a failure).
_SIGNATURE = re.compile(r"\s*\(.*\)\s*(->.*)?$", re.DOTALL)


def _clean(text: str) -> str:
    return _LABEL.sub("", text.strip(_WRAPPING)).strip(_WRAPPING)


def _bare(name: str) -> str:
    return _SIGNATURE.sub("", name)


def _match(text: str, candidates: Sequence[tuple[str, str]]) -> tuple[str, str] | None:
    """Exact, then unique case-insensitive, first on full names, then on names without their
    call signature. Always returns the candidate's full name."""
    for key in (str, _bare):
        exact = [(name, tid) for tid, name in candidates if key(name) == text]
        if len(exact) == 1:
            return exact[0]
        folded = [(name, tid) for tid, name in candidates if key(name).lower() == text.lower()]
        if len(folded) == 1:
            return folded[0]
    return None


def parse_output(raw: str, candidates: Sequence[tuple[str, str]]) -> tuple[str | None, str | None]:
    """Proposed DEC-9 rule. `candidates` is [(tool_id, name), ...].

    1. Remove formatting around the answer: whitespace, quotes, backticks, `**`, and a leading
       "Tool name:" label.
    2. Exact match on one candidate name; else a unique case-insensitive match. Failing both,
       the same two matches against the names without a trailing call signature, so
       "solve" matches the candidate "solve(x, y)" if no other candidate is also "solve".
    3. Failing that, drop trailing sentence punctuation (`.,;:!`) and repeat step 2.

    Nothing else is tried: no substring search, no fuzzy matching. Returns (parsed_name, tool_id),
    or (None, None) for a parse failure, which is scored incorrect and kept.
    """
    cleaned = _clean(raw)
    for text in (cleaned, _clean(cleaned.rstrip(_TRAILING_PUNCT))):
        if text and (hit := _match(text, candidates)):
            return hit
    return None, None


# --- Cards and prompt --------------------------------------------------------------------------


def disambiguate(cards: Sequence[ViewRow]) -> list[ViewRow]:
    """DEC-9 (FP4): candidates in one pool that share a name (ignoring case) are shown as
    "name [1]", "name [2]", ... in pool order, so the selector can name either and the parser
    maps the answer to one tool ID. Other cards are unchanged, so pools without a shared name
    give the same prompt as before. In the FP3 pilot, 29 of 57 parse failures named a shared
    name. A bare shared name in an answer stays a parse failure: nothing chooses between them.
    Names are the same in every view (Rule 8), so a pool gets the same suffixes in every
    prompt view."""
    counts = Counter(c.name.lower() for c in cards)
    seen: Counter[str] = Counter()
    out = []
    for c in cards:
        key = c.name.lower()
        if counts[key] > 1:
            seen[key] += 1
            c = c.model_copy(update={"name": f"{c.name} [{seen[key]}]"})
        out.append(c)
    return out


CARD_CUT_MARKER = " [...]"


def cap_card_text(cards: Sequence[ViewRow], max_chars: int | None) -> list[ViewRow]:
    """DEC-9 step 5: a card text longer than `max_chars` keeps its first `max_chars` characters
    and ends with CARD_CUT_MARKER; other cards are unchanged. The same rule for every view and
    selector, so a prompt never exceeds the context (E-C1, 2026-12-10: tools with 40-68k-token
    documentation made 13-14 of 600 BM25 test prompts too long). None: no cap."""
    if max_chars is None:
        return list(cards)
    return [
        c.model_copy(update={"text": c.text[:max_chars] + CARD_CUT_MARKER})
        if len(c.text) > max_chars
        else c
        for c in cards
    ]


def render_cards(card_template: str, cards: Sequence[ViewRow]) -> str:
    """Candidates in pool order, one card each (PLAN.md Phase 6)."""
    return "\n".join(card_template.format(name=c.name, text=c.text) for c in cards)


def render_prompt(cfg: ResolvedConfig, query: str, cards: Sequence[ViewRow]) -> tuple[str, str]:
    """System prompt and user message. Identical across conditions except for the card text."""
    return render_prompt_from_base(cfg.base, query, cards)


def render_prompt_from_base(
    base: dict[str, Any], query: str, cards: Sequence[ViewRow]
) -> tuple[str, str]:
    sel = base["selection"]
    system = (REPO_ROOT / sel["system_prompt"]).read_text(encoding="utf-8").strip()
    card_tpl = (REPO_ROOT / sel["card_template"]).read_text(encoding="utf-8")
    cards = cap_card_text(cards, sel.get("card_max_chars"))
    return system, f"Request: {query}\n\nCandidate tools:\n\n{render_cards(card_tpl, cards)}"


# --- Selector clients --------------------------------------------------------------------------


class PromptTooLongError(RuntimeError):
    """The prompt did not fit the model's context window with room for the answer. Some
    backends (Ollama) cut such prompts from the start instead of refusing, which drops the
    system prompt; the call becomes a failure record instead of a silently wrong answer."""


@dataclass(frozen=True)
class Completion:
    raw_output: str
    prompt_tokens: int
    completion_tokens: int
    reasoning: str | None = None  # thinking text, if the backend returned it separately
    finish_reason: str | None = None


class Selector(Protocol):
    name: str
    revision: str
    backend: str  # backend, version, and precision (Rule 6)
    models: dict[str, Any]  # the models.yaml entries used, for the run manifest

    async def complete(
        self, query_id: str, query: str, cards: Sequence[ViewRow], system: str, user: str
    ) -> Completion: ...

    async def aclose(self) -> None: ...


class MockSelectorError(RuntimeError):
    """Raised by the mock selector to simulate a failed call (timeout, HTTP error, ...)."""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def mock_select(
    query_id: str, query: str, cards: Sequence[ViewRow], system: str, user: str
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


@dataclass
class MockSelector:
    name: str = MOCK_SELECTOR
    revision: str = MOCK_SELECTOR
    backend: str = MOCK_BACKEND
    models: dict[str, Any] = field(default_factory=dict)

    async def complete(
        self, query_id: str, query: str, cards: Sequence[ViewRow], system: str, user: str
    ) -> Completion:
        raw, prompt_tokens, completion_tokens = mock_select(query_id, query, cards, system, user)
        return Completion(raw, prompt_tokens, completion_tokens, finish_reason="stop")

    async def aclose(self) -> None:
        return None


def _message_reasoning(message: Any) -> str | None:
    """Thinking text that some backends return outside `content` (Ollama: `reasoning`;
    vLLM: `reasoning_content`)."""
    extra = getattr(message, "model_extra", None) or {}
    for key in ("reasoning", "reasoning_content"):
        value = getattr(message, key, None) or extra.get(key)
        if value:
            return str(value)
    return None


class OpenAISelector:
    """One OpenAI-compatible client for every backend (PLAN.md Phase 6): local Ollama, the
    DEC-1 backend, and the API model. Only the endpoint, model ID, and `extra_body` change, and
    all three come from the model's entry in `configs/models.yaml`:

    - `model_id`: the name the endpoint expects (an Ollama tag, a Hugging Face repo ID, ...);
    - `base_url_env` / `api_key_env`: environment variables holding the endpoint and key
      (default `BASE_URL` / `API_KEY`). Keys live in `.env` only, never in the repo;
    - `extra_body`: backend-specific request fields, e.g. how thinking is disabled;
    - `context_length`: the context window the backend serves, in tokens. A call whose prompt
      plus `max_tokens` reaches it is recorded as a failure (`PromptTooLongError`).
    """

    def __init__(
        self,
        name: str,
        entry: dict[str, Any],
        *,
        temperature: float,
        max_tokens: int,
        http_client: Any = None,
    ) -> None:
        from openai import AsyncOpenAI

        base_url_env = entry.get("base_url_env", DEFAULT_BASE_URL_ENV)
        base_url = os.environ.get(base_url_env)
        if not base_url:
            raise ConfigError(f"{base_url_env} is not set; see .env.example and docs/serving.md")
        # Local servers ignore the key, but the client requires one.
        api_key = os.environ.get(entry.get("api_key_env", DEFAULT_API_KEY_ENV)) or "unused"
        self.name = name
        self.model_id = str(entry["model_id"])
        self.revision = str(entry.get("revision") or entry["snapshot"])
        self.backend = f"{entry['backend']} {entry['backend_version']} ({entry['precision']})"
        self.models = {name: entry}
        self.extra_body = dict(entry.get("extra_body") or {})
        self.temperature = temperature
        self.max_tokens = max_tokens
        context_length = entry.get("context_length")
        if not isinstance(context_length, int) or context_length <= max_tokens:
            raise ConfigError(
                f"models.yaml: {name}.context_length must be an integer above max_tokens "
                f"({max_tokens}); got {context_length!r}"
            )
        self.context_length = context_length
        self._is_ollama = entry["backend"] == "ollama"
        self._base_url = base_url
        self._http_client = http_client
        self._client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key,
            max_retries=0,  # Rule 5: no retries
            timeout=REQUEST_TIMEOUT_S,
            http_client=http_client,
        )

    async def complete(
        self, query_id: str, query: str, cards: Sequence[ViewRow], system: str, user: str
    ) -> Completion:
        resp = await self._client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            extra_body=self.extra_body or None,
        )
        if not resp.choices:
            raise RuntimeError("backend returned no choices")
        if resp.usage is None:
            raise RuntimeError("backend returned no token usage")
        if resp.usage.prompt_tokens + self.max_tokens >= self.context_length:
            raise PromptTooLongError(
                f"prompt is {resp.usage.prompt_tokens} tokens; with max_tokens {self.max_tokens} "
                f"it reaches context_length {self.context_length}, so the backend may have cut it"
            )
        choice = resp.choices[0]
        return Completion(
            raw_output=choice.message.content or "",
            prompt_tokens=resp.usage.prompt_tokens,
            completion_tokens=resp.usage.completion_tokens,
            reasoning=_message_reasoning(choice.message),
            finish_reason=choice.finish_reason,
        )

    async def preflight(self) -> None:
        """Ollama serves every model with one context window (`OLLAMA_CONTEXT_LENGTH`, default
        4096) and silently cuts longer prompts. Refuse to start unless the loaded model's window
        is at least this entry's `context_length`. Other backends refuse long prompts with an
        error, so they need no check."""
        if not self._is_ollama:
            return
        import httpx2

        # Load the model, so /api/ps reports it.
        await self._client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "user", "content": PREFLIGHT_MESSAGE}],
            max_tokens=1,
            extra_body=self.extra_body or None,
        )
        root = self._base_url.rstrip("/").removesuffix("/v1")
        client = self._http_client or httpx2.AsyncClient(timeout=30)
        try:
            resp = await client.get(f"{root}/api/ps")
            resp.raise_for_status()
            loaded = {m.get("model"): m for m in resp.json().get("models", [])}
        finally:
            if self._http_client is None:
                await client.aclose()
        served = (loaded.get(self.model_id) or {}).get("context_length")
        if not isinstance(served, int):
            raise ConfigError(f"could not read the context window of {self.model_id} from {root}")
        if served < self.context_length:
            raise ConfigError(
                f"Ollama serves {self.model_id} with a {served}-token context window, but "
                f"models.yaml sets context_length {self.context_length}: longer prompts would be "
                f"cut silently. Restart Ollama with OLLAMA_CONTEXT_LENGTH={self.context_length} "
                "(docs/serving.md section 4)."
            )

    async def aclose(self) -> None:
        await self._client.close()


async def _preflight(selector: Selector) -> None:
    check = getattr(selector, "preflight", None)
    if check is not None:
        await check()


def model_entry(name: str) -> dict[str, Any]:
    """The pinned `configs/models.yaml` entry for a selector or API model."""
    models = load_models()
    for group in ("selectors", "api"):
        if name in models[group]:
            return models[group][name]
    known = sorted([*models["selectors"], *models["api"]])
    raise ConfigError(
        f"selector {name!r} is not pinned in configs/models.yaml (known: {known or 'none'})"
    )


def build_selector(name: str, base: dict[str, Any], http_client: Any = None) -> Selector:
    if name == MOCK_SELECTOR:
        return MockSelector()
    sel = base["selection"]
    return OpenAISelector(
        name,
        model_entry(name),
        temperature=sel["temperature"],
        max_tokens=sel["max_tokens"],
        http_client=http_client,
    )


# --- Runner ------------------------------------------------------------------------------------


def make_run_id(cfg: ResolvedConfig, trial_id: int) -> str:
    cond = cfg.condition_id.replace("/", "__")
    return f"{cfg.run.split}__{cond}__{cfg.run.selector}__t{trial_id}"


def _git_dirty() -> bool:
    """True if tracked files have uncommitted changes (untracked files are ignored)."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return bool(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return True  # unknown counts as dirty


def prompt_hashes(base: dict[str, Any]) -> dict[str, str]:
    """sha256 of the system prompt and card template, keyed by repo-relative path."""
    sel = base["selection"]
    return {
        rel: sha256_file(REPO_ROOT / rel) for rel in (sel["system_prompt"], sel["card_template"])
    }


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
    pool_split = POOL_SPLIT[cfg.run.split]
    pools = data_path("pools", cfg.base)
    if cfg.run.pool_type == "oracle":
        return pools / "oracle" / f"{pool_split}.jsonl"
    return pools / "retrieved" / cfg.run.retriever / cfg.run.index_view / f"{pool_split}.jsonl"


def _require(path: Path, what: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"{what} not found: {path}")


def check_prompt_view_coverage(
    pools: dict[str, PoolRow], views: dict[str, ViewRow], prompt_view: str
) -> None:
    """Rule 8 and its FP3 pilot exception: refuse a run whose pools hold a tool missing from
    the prompt view (a partial generated view must cover every tool the run will show)."""
    missing = sorted({t for p in pools.values() for t in p.candidates} - views.keys())
    if missing:
        shown = ", ".join(missing[:5]) + (" ..." if len(missing) > 5 else "")
        raise ValueError(
            f"{len(missing)} pool tools have no text in prompt view {prompt_view!r}: {shown} "
            "(Rule 8). Regenerate the view for these tools or run another condition."
        )


def run(
    run_config: Path,
    runs_dir: Path,
    trial_id: int = 0,
    limit: int | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    selector: Selector | None = None,
) -> Path:
    """Run one config. `limit` stops after that many new calls (to test resume). `selector`
    replaces the one named in the config (tests only; its name must match)."""
    return asyncio.run(
        run_async(run_config, runs_dir, trial_id, limit, concurrency, selector=selector)
    )


async def run_async(
    run_config: Path,
    runs_dir: Path,
    trial_id: int = 0,
    limit: int | None = None,
    concurrency: int = DEFAULT_CONCURRENCY,
    selector: Selector | None = None,
) -> Path:
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    cfg = load_run_config(run_config)
    root = data_root()
    inputs, queries, pools, views = load_run_inputs(cfg)

    if selector is None:
        selector = build_selector(cfg.run.selector, cfg.base)
    elif selector.name != cfg.run.selector:
        raise ValueError(f"selector {selector.name!r} does not match config {cfg.run.selector!r}")

    try:
        await _preflight(selector)
        return await _execute(
            cfg, root, inputs, queries, pools, views, selector, runs_dir, trial_id, limit,
            concurrency,
        )  # fmt: skip
    finally:
        await selector.aclose()


def load_run_inputs(
    cfg: ResolvedConfig,
) -> tuple[list[Path], list[SplitRow], dict[str, PoolRow], dict[str, ViewRow]]:
    """Everything a run reads, checked before any model call: the split (Rule 4), the pool file
    (and the oracle manifest, Rule 2), the prompt view, and its coverage of the pools (Rule 8).
    Returns (input files, queries, pools by query, view rows by tool)."""
    assert_split_allowed(cfg.run.split, views_dir=data_path("views", cfg.base))  # Rule 4
    pool_path = _pool_path(cfg)
    split_path = data_path("splits", cfg.base) / f"{cfg.run.split}.jsonl"
    view_path = data_path("views", cfg.base) / f"{cfg.run.prompt_view}.parquet"
    _require(split_path, f"split {cfg.run.split!r}")
    _require(pool_path, "pool file")
    _require(view_path, f"prompt view {cfg.run.prompt_view!r}")
    inputs = [pool_path]
    if cfg.run.pool_type == "oracle":
        verify_manifest(pool_path.parent)  # Rule 2
        inputs.append(pool_path.parent / MANIFEST_NAME)
    inputs += [split_path, view_path]

    queries = read_jsonl(split_path, SplitRow)
    all_pools = {p.query_id: p for p in read_jsonl(pool_path, PoolRow)}
    missing = [q.query_id for q in queries if q.query_id not in all_pools]
    if missing:
        raise ValueError(f"no pool for queries {missing} in {pool_path}")
    pools = {q.query_id: all_pools[q.query_id] for q in queries}  # filtered for api_subset, pilot
    views = {v.tool_id: v for v in read_parquet(view_path, ViewRow)}
    check_prompt_view_coverage(pools, views, cfg.run.prompt_view)
    return inputs, queries, pools, views


def drop_partial_record(path: Path) -> int:
    """Cut a half-written last line off `records.jsonl` (a job killed by its time limit while
    appending), so the run resumes: that query's call is lost, not recorded, and is made again.
    Every complete record ends with a newline (`append_jsonl`). Returns the bytes dropped."""
    if not path.exists():
        return 0
    data = path.read_bytes()
    if not data or data.endswith(b"\n"):
        return 0
    keep = data.rfind(b"\n") + 1
    with path.open("r+b") as f:
        f.truncate(keep)
    return len(data) - keep


async def _execute(
    cfg: ResolvedConfig,
    root: Path,
    inputs: list[Path],
    queries: list[SplitRow],
    pools: dict[str, PoolRow],
    views: dict[str, ViewRow],
    selector: Selector,
    runs_dir: Path,
    trial_id: int,
    limit: int | None,
    concurrency: int,
) -> Path:
    run_id = make_run_id(cfg, trial_id)
    run_dir = Path(runs_dir) / run_id
    records_path, manifest_path = run_dir / "records.jsonl", run_dir / "manifest.json"
    created_at = _now()
    prompts = prompt_hashes(cfg.base)
    done: set[tuple[str, int]] = set()
    if manifest_path.exists():
        prior = read_json(manifest_path, RunManifest)
        if prior.config_hash != cfg.config_hash:
            raise RuntimeError(f"{run_id} exists with a different config hash; refusing to resume")
        if prior.prompt_hashes != prompts:
            raise RuntimeError(f"{run_id} exists with a different prompt; refusing to resume")
        created_at = prior.created_at
    if dropped := drop_partial_record(records_path):
        typer.echo(
            f"{run_id}: dropped a half-written last record ({dropped} bytes); calling it again"
        )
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
        selector=selector.name,
        selector_revision=selector.revision,
        backend=selector.backend,
        models=selector.models,
        data_hashes={p.relative_to(root).as_posix(): sha256_file(p) for p in inputs},
        prompt_hashes=prompts,
        git_dirty=_git_dirty(),
        seeds={"global_seed": cfg.base["global_seed"]},
        hardware={
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        n_expected=len(queries),
        created_at=created_at,
    )
    write_json(manifest_path, manifest)

    pending = [q for q in queries if (q.query_id, trial_id) not in done]
    if limit is not None:
        pending = pending[:limit]
    sem = asyncio.Semaphore(concurrency)

    async def one(q: SplitRow) -> None:
        async with sem:
            record = await _call(cfg, selector, run_id, trial_id, git_commit, q, pools, views)
        append_jsonl(records_path, record)  # one event-loop thread: appends never interleave

    await asyncio.gather(*(one(q) for q in pending))

    records = read_jsonl(records_path, RunRecord) if records_path.exists() else []
    keys = [(r.query_id, r.trial_id) for r in records]
    if len(keys) != len(set(keys)):
        raise RuntimeError(f"{run_id}: duplicate records (Rule 7)")
    if len(records) == len(queries):
        manifest = manifest.model_copy(update={"status": "complete", "completed_at": _now()})
        write_json(manifest_path, manifest)
        write_json(run_dir / "summary.json", RunSummary.from_records(records, selector.backend))
    return run_dir


async def _call(
    cfg: ResolvedConfig,
    selector: Selector,
    run_id: str,
    trial_id: int,
    git_commit: str,
    q: SplitRow,
    pools: dict[str, PoolRow],
    views: dict[str, ViewRow],
) -> RunRecord:
    pool = pools[q.query_id]
    cards = disambiguate([views[t] for t in pool.candidates])
    system, user = render_prompt(cfg, q.text, cards)
    raw = parsed_name = parsed_id = error = finish_reason = None
    prompt_tokens = completion_tokens = latency = None
    started = _now()
    t0 = time.perf_counter()
    try:
        out = await selector.complete(q.query_id, q.text, cards, system, user)
        latency = time.perf_counter() - t0
        raw, prompt_tokens, completion_tokens = (
            out.raw_output,
            out.prompt_tokens,
            out.completion_tokens,
        )
        finish_reason = out.finish_reason
        parsed_name, parsed_id = parse_output(raw, [(c.tool_id, c.name) for c in cards])
    except Exception as e:  # noqa: BLE001 - every failure becomes a record (Rule 7)
        error = ErrorInfo(type=type(e).__name__, message=str(e))
        raw = prompt_tokens = completion_tokens = latency = finish_reason = None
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
        selector=selector.name,
        selector_revision=selector.revision,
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
        finish_reason=finish_reason,
        error=error,
    )


# --- Run matrix --------------------------------------------------------------------------------


def load_matrix(path: Path = MATRIX_PATH) -> dict[str, Any]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    blocks = data.get("blocks")
    if not isinstance(blocks, dict) or not blocks:
        raise ConfigError(f"{path} must define a non-empty `blocks` mapping")
    return blocks


def expand_block(
    block: str, selector: str | None = None, path: Path = MATRIX_PATH
) -> list[dict[str, Any]]:
    """Run configs for one block of `configs/matrix.yaml`, in a fixed order, each validated
    against the Rule 1 whitelist. `selector` keeps only that selector's runs."""
    blocks = load_matrix(path)
    if block not in blocks:
        raise ConfigError(f"no block {block!r} in {path}; known: {sorted(blocks)}")
    spec = blocks[block]
    selectors = list(spec["selectors"])
    if selector is not None:
        if selector not in selectors:
            raise ConfigError(f"block {block!r} has no selector {selector!r}: {selectors}")
        selectors = [selector]
    cells: list[dict[str, Any]] = []
    unified = spec.get("unified") or {}
    for retriever in unified.get("retrievers", []):
        for view in unified.get("views", []):
            cells.append(_cell("retrieved", view, view, retriever))
    for view in (spec.get("oracle") or {}).get("views", []):
        cells.append(_cell("oracle", None, view, None))
    split = spec.get("split_cells") or {}
    for retriever in split.get("retrievers", []):
        for index_view in split.get("index_views", []):
            for prompt_view in split.get("prompt_views", []):
                if index_view != prompt_view:  # the diagonal is in the unified block
                    cells.append(_cell("retrieved", index_view, prompt_view, retriever))
    runs: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for sel in selectors:
        for cell in cells:
            cfg = {**cell, "selector": sel, "split": spec["split"]}
            key = (sel, parse_run_config(cfg).condition_id)  # Rule 1
            if key in seen:
                raise ConfigError(f"block {block!r} lists {key} twice")
            seen.add(key)
            runs.append(cfg)
    return runs


def _cell(
    pool_type: str, index_view: str | None, prompt_view: str, retriever: str | None
) -> dict[str, Any]:
    cell: dict[str, Any] = {"pool_type": pool_type, "prompt_view": prompt_view}
    if pool_type == "retrieved":
        cell |= {"index_view": index_view, "retriever": retriever}
    return cell


def run_config_name(cfg: dict[str, Any]) -> str:
    """File name for an expanded run config, e.g. `qwen3-1.7b__split__d0+dcon__bm25.yaml`."""
    cond = make_condition_id(
        cfg["pool_type"], cfg.get("index_view"), cfg["prompt_view"], cfg.get("retriever")
    )
    return f"{cfg['selector']}__{cond.replace('/', '__')}.yaml"


def write_block(
    block: str, out_dir: Path, selector: str | None = None, matrix_path: Path = MATRIX_PATH
) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for cfg in expand_block(block, selector, matrix_path):
        p = out_dir / run_config_name(cfg)
        p.write_text(yaml.safe_dump(cfg, sort_keys=True), encoding="utf-8", newline="\n")
        paths.append(p)
    return paths


def run_block(
    block: str,
    selector: str,
    runs_dir: Path,
    concurrency: int = DEFAULT_CONCURRENCY,
    configs_dir: Path | None = None,
    matrix_path: Path = MATRIX_PATH,
) -> dict[str, Any]:
    """Run every config of one block for one selector, in order. A run that cannot start (a
    missing pool or view, Rule 8) is recorded and skipped; the others continue. Writes
    `runs_dir/_blocks/<block>__<selector>.json` with each run's outcome."""
    configs_dir = Path(configs_dir or Path(runs_dir) / "_configs" / block)
    outcomes = []
    for path in write_block(block, configs_dir, selector, matrix_path):
        cfg = load_run_config(path)
        entry: dict[str, Any] = {"config": path.name, "condition_id": cfg.condition_id}
        try:
            run_dir = run(path, runs_dir, concurrency=concurrency)
            status = read_json(run_dir / "manifest.json", RunManifest).status
            entry |= {"run_id": run_dir.name, "status": status}
        except Exception as e:  # noqa: BLE001 - record the failure, continue with the next run
            entry |= {"status": "failed", "error": f"{type(e).__name__}: {e}"}
        outcomes.append(entry)
        typer.echo(f"{entry['status']:9s} {entry['condition_id']}  {entry.get('error', '')}")
    report = {"block": block, "selector": selector, "finished_at": _now().isoformat(),
              "runs": outcomes}  # fmt: skip
    out = Path(runs_dir) / "_blocks" / f"{block}__{selector}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report


def plan_block(
    block: str,
    selector: str,
    runs_dir: Path,
    will_generate: Sequence[str] = (),
    matrix_path: Path = MATRIX_PATH,
) -> list[dict[str, Any]]:
    """What `run_block` would do, without a model: each run is `done` (complete), `ready`
    (inputs pass every check `run` makes; `calls` is how many are left), `after-generation`
    (its pool exists, and its prompt view is in `will_generate`, i.e. made earlier in the same
    job), or `blocked` (with the reason). Used before a GPU job, so a job with nothing to do is
    never submitted."""
    plan = []
    for cfg_dict in expand_block(block, selector, matrix_path):
        resolved = resolve(cfg_dict)
        run_dir = Path(runs_dir) / make_run_id(resolved, 0)
        entry: dict[str, Any] = {"condition_id": resolved.condition_id, "calls": 0}
        manifest = run_dir / "manifest.json"
        if manifest.exists() and read_json(manifest, RunManifest).status == "complete":
            plan.append(entry | {"status": "done"})
            continue
        try:
            _, queries, _, _ = load_run_inputs(resolved)
        except (OSError, ValueError, RuntimeError) as e:
            later = resolved.run.prompt_view in will_generate and _pool_path(resolved).is_file()
            status = "after-generation" if later else "blocked"
            plan.append(entry | {"status": status, "reason": f"{type(e).__name__}: {e}"})
            continue
        records = run_dir / "records.jsonl"
        # Complete records only: a half-written last line (a killed job) has no newline yet.
        done = records.read_bytes().count(b"\n") if records.exists() else 0
        plan.append(entry | {"status": "ready", "calls": max(len(queries) - done, 0)})
    return plan


# --- Endpoint check (HO-4) ---------------------------------------------------------------------

_CHECK_TOOLS = (
    ("get_weather", "Returns the current weather and a 3-day forecast for a city."),
    ("convert_currency", "Converts an amount between two currencies at today's rate."),
    ("translate_text", "Translates text between languages."),
)
_CHECK_QUERIES = (
    ("Will it rain in Boston tomorrow?", "get_weather"),
    ("How much is 50 euros in US dollars?", "convert_currency"),
    ("How do I say 'good morning' in Spanish?", "translate_text"),
)


async def check_endpoint(selector_name: str, base: dict[str, Any]) -> list[dict[str, Any]]:
    """Send a few toy selection prompts and report output, tokens, latency, and whether any
    thinking was produced (PLAN.md Phase 6: verify thinking is disabled)."""
    selector = build_selector(selector_name, base)
    cards = [ViewRow(tool_id=n, name=n, text=t, n_words=len(t.split())) for n, t in _CHECK_TOOLS]
    candidates = [(c.tool_id, c.name) for c in cards]
    results = []
    try:
        await _preflight(selector)
        for i, (query, expected) in enumerate(_CHECK_QUERIES):
            system, user = render_prompt_from_base(base, query, cards)
            t0 = time.perf_counter()
            out = await selector.complete(f"check{i}", query, cards, system, user)
            latency = time.perf_counter() - t0
            thinking = bool(out.reasoning) or "<think>" in out.raw_output.lower()
            results.append(
                {
                    "query": query,
                    "raw_output": out.raw_output,
                    "parsed": parse_output(out.raw_output, candidates)[1],
                    "expected": expected,
                    "thinking": thinking,
                    "prompt_tokens": out.prompt_tokens,
                    "completion_tokens": out.completion_tokens,
                    "latency_s": round(latency, 2),
                }
            )
    finally:
        await selector.aclose()
    return results


# --- CLI ---------------------------------------------------------------------------------------

_RUNS_DIR = REPO_ROOT / "runs"


@app.command("run")
def run_cmd(
    run_config: Path,
    runs_dir: Annotated[Path, typer.Option(help="Where run directories go.")] = _RUNS_DIR,
    trial_id: Annotated[int, typer.Option(min=0)] = 0,
    limit: Annotated[int | None, typer.Option(help="Stop after N new calls (testing).")] = None,
    concurrency: Annotated[int, typer.Option(min=1, help="Calls in flight.")] = (
        DEFAULT_CONCURRENCY
    ),
) -> None:
    """Run one run config."""
    run_dir = run(run_config, runs_dir, trial_id=trial_id, limit=limit, concurrency=concurrency)
    typer.echo(f"run: {run_dir}")


@app.command("expand")
def expand_cmd(
    block: Annotated[str, typer.Option(help="Block name in configs/matrix.yaml.")],
    out: Annotated[Path, typer.Option(help="Directory for the run configs.")],
    selector: Annotated[str | None, typer.Option(help="Only this selector's runs.")] = None,
) -> None:
    """Expand one block of configs/matrix.yaml into run config files."""
    paths = write_block(block, out, selector)
    typer.echo(f"{len(paths)} run configs written to {out}")


@app.command("run-block")
def run_block_cmd(
    block: Annotated[str, typer.Option(help="Block name in configs/matrix.yaml.")],
    selector: Annotated[str, typer.Option(help="Selector to run.")],
    runs_dir: Annotated[Path, typer.Option(help="Where run directories go.")] = _RUNS_DIR,
    concurrency: Annotated[int, typer.Option(min=1, help="Calls in flight.")] = (
        DEFAULT_CONCURRENCY
    ),
) -> None:
    """Run every condition of one block for one selector. Resumable: rerun the same command."""
    report = run_block(block, selector, runs_dir, concurrency=concurrency)
    failed = [r for r in report["runs"] if r["status"] != "complete"]
    typer.echo(f"{len(report['runs']) - len(failed)}/{len(report['runs'])} runs complete")
    if failed:
        raise typer.Exit(1)


PLAN_NOTHING_TO_DO = 3


@app.command("plan")
def plan_cmd(
    block: Annotated[str, typer.Option(help="Block name in configs/matrix.yaml.")],
    selector: Annotated[str, typer.Option(help="Selector to plan for.")],
    runs_dir: Annotated[Path, typer.Option(help="Where run directories go.")] = _RUNS_DIR,
    will_generate: Annotated[
        list[str] | None,
        typer.Option(help="Prompt view the same job generates first (repeatable)."),
    ] = None,
) -> None:
    """What `run-block` would do, with no model: done, ready (calls left), after-generation, or
    blocked (why). Exits 3 when nothing is ready, so a GPU job with no work is not submitted."""
    plan = plan_block(block, selector, runs_dir, will_generate or ())
    root = str(data_root())
    for p in plan:
        typer.echo(f"{p['status']:16s} {p['condition_id']:32s} {p['calls'] or '':>4}  "
                   f"{p.get('reason', '').replace(root, '$ODTR_DATA_ROOT')}")  # fmt: skip
    count = {s: sum(p["status"] == s for p in plan) for s in
             ("done", "ready", "after-generation", "blocked")}  # fmt: skip
    calls = sum(p["calls"] for p in plan)
    typer.echo(
        f"{selector}: {count['ready']} ready ({calls} calls), {count['after-generation']} after "
        f"generation, {count['done']} done, {count['blocked']} blocked, of {len(plan)}"
    )
    if not count["ready"] and not count["after-generation"]:
        raise typer.Exit(PLAN_NOTHING_TO_DO)


@app.command("check-endpoint")
def check_endpoint_cmd(
    selector: Annotated[str, typer.Option(help="Selector name in configs/models.yaml.")],
) -> None:
    """Send three toy prompts; fail if the model produces thinking (HO-4 check)."""
    from odtr.config import load_base

    results = asyncio.run(check_endpoint(selector, load_base()))
    for r in results:
        typer.echo(json.dumps(r, ensure_ascii=False))
    if any(r["thinking"] for r in results):
        typer.echo("FAIL: thinking was produced; fix `extra_body` in configs/models.yaml")
        raise typer.Exit(1)
    typer.echo("OK: no thinking produced")
