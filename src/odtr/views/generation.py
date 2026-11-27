"""Generated views (PLAN.md Phase 3b): generation with the Rule 3 guard, and the `d_errfb`
guideline summarizer. See `odtr.views`."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from odtr.config import ConfigError, load_models
from odtr.contracts import SplitRow, ToolRow, ViewRow, read_jsonl
from odtr.data import serialize_doc
from odtr.views.static import _row, with_keys

# Same conventions as WS-C's selector client (odtr.selection, docs/serving.md §2 and §5).
DEFAULT_BASE_URL_ENV = "BASE_URL"
DEFAULT_API_KEY_ENV = "API_KEY"
REQUEST_TIMEOUT_S = 300
MAX_CONSECUTIVE_ERRORS = 5

# --- Generation (Phase 3b) --------------------------------------------------------------------


@dataclass(frozen=True)
class GenResult:
    text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    finish_reason: str | None = None


class Generator(Protocol):
    """An LLM client for generation. `name` is the generator's key in `configs/models.yaml`.
    `complete` may return plain text (mocks) or a `GenResult`."""

    name: str

    def complete(self, prompt: str) -> str | GenResult: ...


@dataclass
class MockGenerator:
    """Deterministic stand-in for tests and dry runs."""

    reply: Callable[[str], str]
    name: str = "mock"
    revision: str = "mock"

    def complete(self, prompt: str) -> str:
        return self.reply(prompt)


class GenerationAbort(RuntimeError):
    """A problem that would spoil every call, so the run stops: thinking is on, or the endpoint
    keeps failing."""


class PromptTooLongError(RuntimeError):
    """The prompt plus `max_tokens` reaches the context window; the backend may have cut it."""


_THINK = re.compile(r"^\s*<think>(.*?)</think>\s*", flags=re.DOTALL)


def _reasoning(message: Any) -> str | None:
    """Thinking text a backend returns outside `content` (Ollama `reasoning`, vLLM
    `reasoning_content`)."""
    extra = getattr(message, "model_extra", None) or {}
    for key in ("reasoning", "reasoning_content"):
        value = getattr(message, key, None) or extra.get(key)
        if value:
            return str(value)
    return None


class OpenAIGenerator:
    """The generator client, per `docs/serving.md` §5: one OpenAI-compatible endpoint for local
    Ollama and vLLM on Delta. Everything comes from the model's `generator` entry in
    `configs/models.yaml`: `model_id`, `extra_body` (how thinking is turned off), `context_length`,
    and `base_url_env` / `api_key_env` (default `BASE_URL` / `API_KEY`). No retries (Rule 5)."""

    def __init__(
        self,
        name: str,
        entry: dict[str, Any],
        *,
        temperature: float,
        max_tokens: int,
        http_client: Any = None,
    ) -> None:
        from openai import OpenAI

        base_url_env = entry.get("base_url_env", DEFAULT_BASE_URL_ENV)
        base_url = os.environ.get(base_url_env)
        if not base_url:
            raise ConfigError(f"{base_url_env} is not set; see docs/serving.md section 2")
        api_key = os.environ.get(entry.get("api_key_env", DEFAULT_API_KEY_ENV)) or "unused"
        context_length = entry.get("context_length")
        if not isinstance(context_length, int) or context_length <= max_tokens:
            raise ConfigError(
                f"models.yaml: generator {name}.context_length must be an integer above "
                f"max_tokens ({max_tokens}); got {context_length!r}"
            )
        self.name = name
        self.model_id = str(entry["model_id"])
        self.revision = str(entry.get("revision") or entry["snapshot"])
        self.backend = f"{entry['backend']} {entry['backend_version']} ({entry['precision']})"
        self.extra_body = dict(entry.get("extra_body") or {})
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.context_length = context_length
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            max_retries=0,  # Rule 5: no retries
            timeout=REQUEST_TIMEOUT_S,
            http_client=http_client,
        )

    def complete(self, prompt: str) -> GenResult:
        resp = self._client.chat.completions.create(
            model=self.model_id,
            messages=[{"role": "user", "content": prompt}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            extra_body=self.extra_body or None,
        )
        if not resp.choices or resp.usage is None:
            raise RuntimeError("backend returned no choices or no token usage")
        if resp.usage.prompt_tokens + self.max_tokens >= self.context_length:
            raise PromptTooLongError(
                f"prompt is {resp.usage.prompt_tokens} tokens; with max_tokens {self.max_tokens} "
                f"it reaches context_length {self.context_length}"
            )
        choice = resp.choices[0]
        text = choice.message.content or ""
        think = _THINK.match(text)
        if _reasoning(choice.message) or (think and think.group(1).strip()):
            raise GenerationAbort(
                f"{self.name} produced thinking; turn it off in its extra_body (docs/serving.md §4)"
            )
        if think:  # an empty <think></think> block, as Qwen3 emits with thinking disabled
            text = text[think.end() :]
        return GenResult(
            text=text,
            prompt_tokens=resp.usage.prompt_tokens,
            completion_tokens=resp.usage.completion_tokens,
            finish_reason=choice.finish_reason,
        )


def build_generator(name: str, gen_cfg: dict[str, Any]) -> OpenAIGenerator:
    """The pinned generator `name` from the `generator` group of `configs/models.yaml`."""
    models = load_models()["generator"]
    if name not in models:
        raise ConfigError(
            f"generator {name!r} is not pinned in configs/models.yaml: {sorted(models)}"
        )
    return OpenAIGenerator(
        name, models[name], temperature=gen_cfg["temperature"], max_tokens=gen_cfg["max_tokens"]
    )


class LeakError(AssertionError):
    """A generation prompt holds a query ID or query text (Rule 3)."""


_QUERY_ID = re.compile(r"\b[\w-]+_query_\d+\b")  # ToolRet query IDs, e.g. apibank_query_0
_TOKEN = re.compile(r"[\w-]+")


class LeakGuard:
    """Rule 3: refuses a prompt that contains any query ID, or the text of any query in the
    given splits. Texts shorter than `min_chars` are not matched, so short generic queries
    ("hello") don't flag ordinary documentation.

    One exception: query text that already appears in the tool's own ToolRet document
    (`own_doc`) is returned as an overlap instead of raised, because the catalog itself holds it
    and every view shows it anyway (audit §6: one tool, `craft_Vqa_tool_522`). Callers log it.
    Query IDs are never allowed."""

    def __init__(self, splits: Iterable[SplitRow], min_chars: int = 20) -> None:
        rows = list(splits)
        self.ids = {r.query_id for r in rows}
        self.texts = {
            " ".join(r.text.lower().split()) for r in rows if len(r.text.strip()) >= min_chars
        }

    @classmethod
    def from_splits_dir(cls, splits_dir: Path) -> LeakGuard:
        rows = [r for p in sorted(splits_dir.glob("*.jsonl")) for r in read_jsonl(p, SplitRow)]
        if not rows:
            raise FileNotFoundError(f"no split files in {splits_dir}; Rule 3 needs them")
        return cls(rows)

    def check(self, prompt: str, own_doc: str | None = None) -> list[str]:
        """Raise LeakError on any leak; return the query texts allowed as catalog overlaps."""
        found = set(_QUERY_ID.findall(prompt)) | (set(_TOKEN.findall(prompt)) & self.ids)
        if found:
            raise LeakError(f"generation prompt contains query IDs {sorted(found)[:5]} (Rule 3)")
        flat = " ".join(prompt.lower().split())
        own = " ".join(own_doc.lower().split()) if own_doc else ""
        overlaps = []
        for text in sorted(self.texts):
            if text in flat:
                if text in own and flat.count(text) == own.count(text):
                    overlaps.append(text)
                    continue
                raise LeakError(f"generation prompt contains query text {text[:60]!r} (Rule 3)")
        return overlaps


def render(template: str, **fields: str) -> str:
    """Fill `{name}` placeholders without `str.format`, so JSON braces in documents are safe."""
    for key, value in fields.items():
        template = template.replace("{" + key + "}", value)
    leftover = re.findall(r"\{(tool_document|n|failures|guidelines)\}", template)
    if leftover:
        raise ValueError(f"unfilled placeholders {leftover}")
    return template


def _strip_fences(raw: str) -> str:
    text = raw.strip()
    fence = re.fullmatch(r"```[\w-]*\n?(.*?)\n?```", text, flags=re.DOTALL)
    return (fence.group(1) if fence else text).strip()


def parse_example_queries(raw: str, n: int) -> list[str] | None:
    """A JSON array of at least `n` non-empty strings; the first `n` are kept."""
    try:
        value = json.loads(_strip_fences(raw))
    except json.JSONDecodeError:
        return None
    if not isinstance(value, list):
        return None
    queries = [q.strip() for q in value if isinstance(q, str) and q.strip()]
    return queries[:n] if len(queries) >= n else None


def parse_description(raw: str) -> str | None:
    text = _strip_fences(raw).strip().strip('"').strip()
    return text or None


def rewritten_doc(tool: ToolRow, description: str, keep_keys: Iterable[str]) -> str:
    """`dcon` / `d_errfb`: the tool's name, the new description, and its parameter keys from
    `d0`. Only descriptive text changes (FP2 §4.2)."""
    try:
        doc = json.loads(tool.d0_text)
    except json.JSONDecodeError:
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    out: dict[str, Any] = {"name": tool.name, "description": description}
    out |= {k: doc[k] for k in keep_keys if k in doc}
    return serialize_doc(out)


def view_text(view_id: str, tool: ToolRow, raw: str, gen_cfg: dict[str, Any]) -> str | None:
    """The view text for one generator output, or None if the output does not parse."""
    if view_id == "d0_queries":
        queries = parse_example_queries(raw, gen_cfg["n_example_queries"])
        return (
            None if queries is None else with_keys(tool, {gen_cfg["example_queries_key"]: queries})
        )
    if view_id in ("dcon", "d_errfb"):
        desc = parse_description(raw)
        return None if desc is None else rewritten_doc(tool, desc, gen_cfg["dcon_keep_keys"])
    raise ValueError(f"{view_id} is not a generated view")


def tool_prompt(template: str, tool: ToolRow, gen_cfg: dict[str, Any], **extra: str) -> str:
    """Rule 3: the only per-tool input is the tool's own documentation (plus, for `d_errfb`,
    the rewriting guidelines)."""
    return render(
        template, tool_document=tool.d0_text, n=str(gen_cfg["n_example_queries"]), **extra
    )


def _read_log(path: Path) -> dict[str, dict[str, Any]]:
    """Latest log entry per tool."""
    entries: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                entries[entry["tool_id"]] = entry
    return entries


def generate(
    view_id: str,
    tools: list[ToolRow],
    generator: Generator,
    template: str,
    log_path: Path,
    guard: LeakGuard,
    gen_cfg: dict[str, Any],
    *,
    concurrency: int = 1,
    retry_failed: bool = False,
    **extra: str,
) -> dict[str, int]:
    """One call per tool, appended to `log_path` with the prompt, raw output, generator and
    revision, tokens, and parse result.

    - Rule 3 first: every prompt is checked before any call, so one leak stops the whole run.
    - Resumable, with no retries (Rule 5): a tool already in the log is skipped, whether it
      worked or failed. `retry_failed` calls failed tools again, by explicit choice.
    - A failed call (error, prompt too long, output cut at `max_tokens`, unparseable output) is
      logged with `ok: false` and the run goes on. Thinking output, or
      `MAX_CONSECUTIVE_ERRORS` errors in a row, stops it (`GenerationAbort`).

    Returns counts: called, skipped, ok, failed."""
    logged = _read_log(log_path)
    skip = {k for k, e in logged.items() if e["ok"] or not retry_failed}
    todo = [t for t in tools if t.tool_id not in skip]
    prompts = {t.tool_id: tool_prompt(template, t, gen_cfg, **extra) for t in todo}
    overlaps = {t.tool_id: guard.check(prompts[t.tool_id], own_doc=t.d0_text) for t in todo}
    counts = {"called": 0, "skipped": len(tools) - len(todo), "ok": 0, "failed": 0}
    lock = threading.Lock()
    state = {"errors_in_a_row": 0, "stop": False}
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def one(tool: ToolRow, log: Any) -> None:
        if state["stop"]:
            return
        prompt = prompts[tool.tool_id]
        started = time.perf_counter()
        error = None
        raised = False
        result = GenResult(text="")
        try:
            out = generator.complete(prompt)
            result = out if isinstance(out, GenResult) else GenResult(text=out)
        except GenerationAbort:
            state["stop"] = True
            raise
        except Exception as exc:  # noqa: BLE001 - any failed call is logged, never retried (Rule 5)
            error = f"{type(exc).__name__}: {exc}"
            raised = True
        text = None
        if error is None and result.finish_reason == "length":
            error = "output cut at max_tokens"
        elif error is None:
            text = view_text(view_id, tool, result.text, gen_cfg)
            error = None if text is not None else "output did not parse"
        entry = {
            "tool_id": tool.tool_id,
            "view_id": view_id,
            "generator": generator.name,
            "generator_revision": getattr(generator, "revision", None),
            "timestamp": datetime.now(UTC).isoformat(),
            "latency_s": round(time.perf_counter() - started, 3),
            "prompt": prompt,
            "raw_output": result.text,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "finish_reason": result.finish_reason,
            "ok": text is not None,
            "text": text,
            "error": error,
            "rule3_catalog_overlaps": overlaps[tool.tool_id],
        }
        with lock:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            log.flush()
            counts["called"] += 1
            counts["ok" if text is not None else "failed"] += 1
            state["errors_in_a_row"] = state["errors_in_a_row"] + 1 if raised else 0
            if state["errors_in_a_row"] >= MAX_CONSECUTIVE_ERRORS:
                state["stop"] = True
                raise GenerationAbort(f"{MAX_CONSECUTIVE_ERRORS} calls in a row failed: {error}")

    with log_path.open("a", encoding="utf-8") as log:
        if concurrency <= 1:
            for tool in todo:
                one(tool, log)
        else:
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                for future in [pool.submit(one, t, log) for t in todo]:
                    future.result()
    return counts


def assemble(tools: list[ToolRow], log_path: Path) -> list[ViewRow]:
    """View rows for every tool whose latest log entry parsed, in catalog order."""
    entries = _read_log(log_path)
    return [
        _row(t, entries[t.tool_id]["text"]) for t in tools if entries.get(t.tool_id, {}).get("ok")
    ]
