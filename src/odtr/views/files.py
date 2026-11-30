"""Reading tool lists, exporting generated views for the pilot, and drawing review samples.
See `odtr.views`."""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from pathlib import Path
from typing import Any

from odtr.contracts import ToolRow, ViewRow, read_parquet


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
    last: dict[str, bool] = {}
    with Path(log).open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                record = json.loads(line)
                last[record["tool_id"]] = bool(record.get("ok"))
    return {tool for tool, ok in last.items() if not ok}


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
