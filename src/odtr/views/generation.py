"""Generated views (PLAN.md Phase 3b): generation with the Rule 3 guard, and the `d_errfb`
guideline summarizer. See `odtr.views`."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from odtr.contracts import RunRecord, SplitRow, ToolRow, ViewRow, read_jsonl
from odtr.data import serialize_doc
from odtr.views.static import _row, with_keys

# --- Generation (Phase 3b) --------------------------------------------------------------------


class Generator(Protocol):
    """An LLM client for generation. The real one comes from WS-C's OpenAI-compatible client
    (HO-4); `name` is the generator's key in `configs/models.yaml`."""

    name: str

    def complete(self, prompt: str) -> str: ...


@dataclass
class MockGenerator:
    """Deterministic stand-in for tests and dry runs."""

    reply: Callable[[str], str]
    name: str = "mock"

    def complete(self, prompt: str) -> str:
        return self.reply(prompt)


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
    **extra: str,
) -> dict[str, int]:
    """One call per tool, appended to `log_path` (prompt, raw output, generator, parse result).
    Resumable: tools whose latest entry parsed are skipped; failed ones are retried on the next
    run. Returns counts of calls made, skipped, and failed parses."""
    done = {k for k, e in _read_log(log_path).items() if e["ok"]}
    counts = {"called": 0, "skipped": 0, "failed": 0}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log:
        for tool in tools:
            if tool.tool_id in done:
                counts["skipped"] += 1
                continue
            prompt = tool_prompt(template, tool, gen_cfg, **extra)
            overlaps = guard.check(prompt, own_doc=tool.d0_text)
            raw = generator.complete(prompt)
            text = view_text(view_id, tool, raw, gen_cfg)
            entry = {
                "tool_id": tool.tool_id,
                "view_id": view_id,
                "generator": generator.name,
                "timestamp": datetime.now(UTC).isoformat(),
                "prompt": prompt,
                "raw_output": raw,
                "ok": text is not None,
                "text": text,
                "rule3_catalog_overlaps": overlaps,
            }
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            log.flush()
            counts["called"] += 1
            counts["failed"] += text is None
    return counts


def assemble(tools: list[ToolRow], log_path: Path) -> list[ViewRow]:
    """View rows for every tool whose latest log entry parsed, in catalog order."""
    entries = _read_log(log_path)
    return [
        _row(t, entries[t.tool_id]["text"]) for t in tools if entries.get(t.tool_id, {}).get("ok")
    ]


# --- Error-feedback guidelines (Phase 3b, d_errfb) --------------------------------------------


def failure_cases(
    records: list[RunRecord], dev: list[SplitRow], d0: dict[str, ViewRow], locked_ids: set[str]
) -> list[dict[str, str]]:
    """The DEC-6 run's failures, as (request, chosen tool, correct tool) cases. Rule 3: only dev
    records from the `d0` prompt view on the oracle pool; refuses any test or api_subset query."""
    texts = {r.query_id: r.text for r in dev}
    cases = []
    for rec in records:
        if rec.split != "dev" or rec.query_id in locked_ids or rec.query_id not in texts:
            raise LeakError(f"{rec.query_id} is not a dev query; d_errfb reads dev only (Rule 3)")
        if rec.prompt_view != "d0" or rec.pool_type != "oracle":
            raise ValueError(f"{rec.run_id}: DEC-6 failures come from d0 on the oracle pool")
        if rec.correct:
            continue
        chosen = d0.get(rec.parsed_tool_id) if rec.parsed_tool_id else None
        gold = d0[rec.gold_ids[0]]
        cases.append(
            {
                "request": texts[rec.query_id],
                "chosen": chosen.text if chosen else "(no valid tool chosen)",
                "correct": gold.text,
            }
        )
    return cases


def guidelines_prompt(template: str, cases: list[dict[str, str]], max_cases: int = 50) -> str:
    """The one step that reads queries (Rule 3): dev failures only, capped at `max_cases`."""
    blocks = [
        f"Case {i}\nRequest: {c['request']}\nPicked: {c['chosen']}\nCorrect: {c['correct']}"
        for i, c in enumerate(cases[:max_cases], 1)
    ]
    return render(template, failures="\n\n".join(blocks))
