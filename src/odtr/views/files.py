"""Reading tool lists, exporting generated views for the pilot, and drawing review samples.
See `odtr.views`."""

from __future__ import annotations

import hashlib
import json
import random
import re
import shutil
import statistics
from pathlib import Path
from typing import Any

from odtr.contracts import ToolRow, ViewRow, read_parquet
from odtr.views.generation import _read_log, falls_back_to_d0


def read_tool_ids(path: Path) -> list[str]:
    """Tool IDs from WS-B's pilot tool list (`results/pilot/pilot_tools.json`: a JSON object
    with a `tool_ids` list), from a bare JSON list, or from a text file with one ID per line.
    Order is kept; duplicates are dropped."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        value: Any = json.loads(text)
    except json.JSONDecodeError:
        value = [line.strip() for line in text.splitlines() if line.strip()]
    if isinstance(value, dict):
        if "tool_ids" not in value:
            raise ValueError(f"{path}: JSON object has no 'tool_ids' list")
        value = value["tool_ids"]
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ValueError(f"{path}: expected a list of tool ID strings")
    return list(dict.fromkeys(value))


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def export_view(
    view_id: str,
    views_dir: Path,
    tools: list[ToolRow],
    wanted: list[str],
    dest: Path,
    allow_failed: bool = False,
) -> dict[str, Any]:
    """Copy a generated view and its generation log into the committed pilot folder:
    `dest/data/views/{view}.parquet`, which `make pilot-inputs` copies into `$ODTR_DATA_ROOT`,
    and `dest/logs/views/{view}.jsonl`, the record of prompts and outputs (kept out of
    `data/` so `pilot-inputs` doesn't copy it). Refuses if any wanted tool is missing, since
    the runner refuses a pool tool missing from its prompt view (Rule 8 pilot check), or if a
    row's tool ID or name is not the catalog's (Rule 8).

    With `allow_failed`, a listed tool may be missing if its last logged call failed (Rule 5: no
    retries); the export then lists those tools under `failed`. A listed tool that was never
    called still refuses. Use it only when no run needs the failed tools in its prompt view: the
    runner's own Rule 8 check still refuses any run whose pool holds one."""
    src = views_dir / f"{view_id}.parquet"
    log = views_dir / "logs" / f"{view_id}.jsonl"
    if not src.exists() or not log.exists():
        raise FileNotFoundError(f"no generated {view_id} in {views_dir}; run `odtr views generate`")
    rows = read_parquet(src, ViewRow)
    catalog = {t.tool_id: t.name for t in tools}
    renamed = [r.tool_id for r in rows if catalog.get(r.tool_id) != r.name]
    if renamed:
        raise ValueError(f"{view_id}: tool IDs or names not in the catalog (Rule 8): {renamed[:5]}")
    missing = [t for t in wanted if t not in {r.tool_id for r in rows}]
    logged_failures = _failed_in_log(log) if allow_failed and missing else set()
    failed = [t for t in missing if t in logged_failures]
    missing = [t for t in missing if t not in failed]
    if missing:
        raise ValueError(
            f"{view_id}: {len(missing)} of {len(wanted)} listed tools have no generated text, "
            f"e.g. {missing[:5]}. Rerun `odtr views generate` (add --retry-failed for failures"
            ", or export with --allow-failed to record logged failures)."
        )
    out_view = dest / "data" / "views" / f"{view_id}.parquet"
    out_log = dest / "logs" / "views" / f"{view_id}.jsonl"
    out_view.parent.mkdir(parents=True, exist_ok=True)
    out_log.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, out_view)
    shutil.copyfile(log, out_log)
    return {
        "view": view_id,
        "tools": len(rows),
        "listed": len(wanted),
        "view_file": str(out_view),
        "view_sha256": sha256(out_view),
        "log_file": str(out_log),
        "log_sha256": sha256(out_log),
        "failed": failed,
    }


def _failed_in_log(log: Path) -> set[str]:
    """Tools whose last record in a generation log is a failure."""
    return {tool for tool, entry in _read_log(Path(log)).items() if not entry.get("ok")}


def _cell(text: str, limit: int = 300) -> str:
    flat = " ".join(text.split()).replace("|", "\\|")
    return flat if len(flat) <= limit else flat[: limit - 1] + "…"


def samples_markdown(
    view_id: str, generated: list[ViewRow], d0: dict[str, ViewRow], n: int = 30, seed: int = 6983
) -> str:
    """`n` seeded random tools as a Markdown table for the generated-samples section of
    `docs/data_audit.md` (§9), with a blank column for the reviewer's verdict."""
    rows = sorted(generated, key=lambda r: r.tool_id)
    chosen = sorted(
        random.Random(f"{seed}:{view_id}").sample(rows, min(n, len(rows))), key=lambda r: r.tool_id
    )
    lines = [
        f"#### `{view_id}`: {len(chosen)} of {len(rows)} tools (seed {seed})",
        "",
        "| # | Tool | `d0` (start) | Generated | OK? |",
        "|---|---|---|---|---|",
    ]
    for i, row in enumerate(chosen, 1):
        base = d0.get(row.tool_id)
        added = _generated_part(view_id, row.text)
        lines.append(
            f"| {i} | `{row.tool_id}` | {_cell(base.text if base else '', 200)} | {_cell(added)} | |"
        )
    return "\n".join(lines)


def _generated_part(view_id: str, text: str) -> str:
    """The part of a generated view the reviewer needs to read."""
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return text
    if view_id == "d0_queries":
        queries = doc.get("example_queries") or []
        return " / ".join(f"{i}. {q}" for i, q in enumerate(queries, 1))
    return str(doc.get("description", text))


def sample_tools(tools: list[ToolRow], n: int, seed: int) -> list[str]:
    """`n` tool IDs stratified by category with equal shares, seeded. A category with fewer
    tools than its share gives the remainder to the others. Sorted by category, then tool ID."""
    by_cat: dict[str, list[str]] = {}
    for tool in sorted(tools, key=lambda t: t.tool_id):
        by_cat.setdefault(tool.category, []).append(tool.tool_id)
    if n > len(tools):
        raise ValueError(f"asked for {n} tools; the catalog has {len(tools)}")
    quota = dict.fromkeys(by_cat, 0)
    left = n
    while left:
        open_cats = sorted(c for c in by_cat if quota[c] < len(by_cat[c]))
        share = max(1, left // len(open_cats))
        for cat in open_cats:
            take = min(share, len(by_cat[cat]) - quota[cat], left)
            quota[cat] += take
            left -= take
            if not left:
                break
    chosen = []
    for cat in sorted(by_cat):
        chosen += sorted(random.Random(f"{seed}:{cat}").sample(by_cat[cat], quota[cat]))
    return chosen


# A "should not be used" sentence, as counted in docs/data_audit.md §9 (a heuristic for review).
NOT_USE = re.compile(
    r"\b(?:should|must|can)\s*not\s+be\s+used\b|\bnot\s+(?:be\s+)?(?:suitable|intended|recommended|designed|meant)\b"
    r"|\bnot\s+(?:for|to\s+be\s+used)\b|\bdo(?:es)?\s+not\s+use\b|\bavoid\b"
    r"|\buse\s+(?:(?:it|this\s+tool)\s+)?only\s+(?:when|if|for)\b",
    flags=re.IGNORECASE,
)


def generation_report(view_id: str, views_dir: Path, tools: list[ToolRow]) -> dict[str, Any]:
    """What a generated view holds, for checking a handoff (HO-7, HO-11) and for §9: tools
    logged, ok, failed by error, fallen back to `d0`, never called; completion tokens; the
    share of descriptions with a not-use sentence; and both file hashes."""
    log = views_dir / "logs" / f"{view_id}.jsonl"
    view = views_dir / f"{view_id}.parquet"
    entries = _read_log(log) if log.exists() else {}
    catalog = {t.tool_id: t for t in tools}
    rows = {r.tool_id: r for r in read_parquet(view, ViewRow)} if view.exists() else {}
    errors: dict[str, int] = {}
    for e in entries.values():
        if not e.get("ok"):
            key = str(e.get("error") or "unknown").split(":")[0]
            errors[key] = errors.get(key, 0) + 1
    fell_back = sorted(
        t
        for t, e in entries.items()
        if not e.get("ok") and falls_back_to_d0(e.get("error")) and t in rows
    )
    generated = [rows[t] for t in rows if entries.get(t, {}).get("ok")]
    tokens = sorted(
        int(e["completion_tokens"]) for e in entries.values() if e.get("completion_tokens")
    )
    report: dict[str, Any] = {
        "view": view_id,
        "catalog": len(catalog),
        "logged": len(entries),
        "ok": sum(bool(e.get("ok")) for e in entries.values()),
        "failed_by_error": errors,
        "in_view": len(rows),
        "fell_back_to_d0": len(fell_back),
        "fallback_tools": fell_back,
        "never_called": len(set(catalog) - set(entries)),
        "max_tokens": sorted({e.get("max_tokens") for e in entries.values()}, key=str),
        "generators": sorted(
            {f"{e.get('generator')}@{e.get('generator_revision')}" for e in entries.values()}
        ),
        "view_sha256": sha256(view) if view.exists() else None,
        "log_sha256": sha256(log) if log.exists() else None,
    }
    if tokens:
        report["completion_tokens"] = {
            "median": statistics.median(tokens),
            "p99": tokens[min(len(tokens) - 1, int(0.99 * len(tokens)))],
            "max": tokens[-1],
        }
    if view_id in ("dcon", "d_errfb") and generated:
        with_clause = sum(bool(NOT_USE.search(_generated_part(view_id, r.text))) for r in generated)
        report["not_use_sentence"] = f"{with_clause}/{len(generated)}"
        in_d0 = sum(bool(NOT_USE.search(catalog[r.tool_id].d0_text)) for r in generated)
        report["not_use_in_source_d0"] = f"{in_d0}/{len(generated)}"
    return report
