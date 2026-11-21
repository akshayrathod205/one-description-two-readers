"""Static views (PLAN.md Phase 3a), Rule 8 validation, and view statistics. See `odtr.views`."""

from __future__ import annotations

import json
import statistics
from collections.abc import Iterable
from typing import Any

from odtr.config import VIEW_IDS, load_base
from odtr.contracts import ToolRexRow, ToolRow, ViewRow
from odtr.data import serialize_doc

STATIC_VIEWS = ("d0", "d0_func", "d0_tags", "d0_whenlim", "dfull", "d0_pad")
GENERATED_VIEWS = ("d0_queries", "dcon", "d_errfb")
# Tool-REX's profile keys in its own order, and the S-1 column each one is stored in.
PROFILE_KEYS = {
    "function": "function_desc",
    "tags": "tags",
    "when_to_use": "when_to_use",
    "limitation": "limitations",
}


def n_words(text: str) -> int:
    return len(text.split())


def _row(tool: ToolRow, text: str) -> ViewRow:
    return ViewRow(tool_id=tool.tool_id, name=tool.name, text=text, n_words=n_words(text))


def _views_cfg(base: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = (load_base() if base is None else base).get("views") or {}
    for key in ("profile_fields", "padding", "generation"):
        if key not in cfg:
            raise ValueError(f"configs/base.yaml views.{key} is missing")
    return cfg


# --- Static views (Phase 3a) ------------------------------------------------------------------


def with_keys(tool: ToolRow, extra: dict[str, Any]) -> str:
    """`d0` plus `extra` keys at the end. Real `d0` texts are JSON objects; a plain-text `d0`
    (the test fixtures) gets the keys appended as a JSON object."""
    try:
        doc = json.loads(tool.d0_text)
    except json.JSONDecodeError:
        doc = None
    if isinstance(doc, dict):
        return serialize_doc(doc | extra)
    return f"{tool.d0_text} {serialize_doc(extra)}"


def released_profile(rex: ToolRexRow | None) -> dict[str, Any]:
    """The tool's `tool_profile` exactly as Tool-REX released it (values and key order), taken
    from `expanded_doc`; built from the S-1 columns when there is no released document (the
    test fixtures). Using the released values keeps `dfull` byte-identical to Tool-REX's document
    (DEC-7); the S-1 columns are cleaned (stripped, empty values as null) and differ for 8 tools."""
    if rex is None:
        return {}
    if rex.expanded_doc is not None:
        return json.loads(rex.expanded_doc).get("tool_profile") or {}
    out = {}
    for key, column in PROFILE_KEYS.items():
        value = getattr(rex, column)
        if value is not None:
            out[key] = value
    return out


def profile(rex: ToolRexRow | None, fields: Iterable[str]) -> dict[str, Any]:
    """The released profile restricted to `fields`, in Tool-REX's key order."""
    wanted = set(fields)
    unknown = wanted - set(PROFILE_KEYS)
    if unknown:
        raise ValueError(f"unknown profile fields {sorted(unknown)}; known: {list(PROFILE_KEYS)}")
    return {k: v for k, v in released_profile(rex).items() if k in wanted}


def filler(words: list[str], n: int) -> str:
    return " ".join(words[i % len(words)] for i in range(n))


def pad_to(tool: ToolRow, target: int, key: str, filler_text: str) -> str:
    """DEC-8: `d0` plus a `key` holding neutral filler, exactly `target` words long. Each filler
    word adds one word, so one probe gives the count. Returns `d0` when `target` is not longer
    than `d0` plus the smallest possible padding."""
    words = filler_text.split()
    one = n_words(with_keys(tool, {key: filler(words, 1)}))
    n = target - one + 1
    if n < 1:
        return tool.d0_text
    text = with_keys(tool, {key: filler(words, n)})
    if n_words(text) != target:  # pragma: no cover - guards the one-probe arithmetic
        raise ValueError(f"{tool.tool_id}: padding reached {n_words(text)} words, not {target}")
    return text


def build_static_views(
    tools: list[ToolRow], toolrex: list[ToolRexRow], cfg: dict[str, Any] | None = None
) -> dict[str, list[ViewRow]]:
    cfg = _views_cfg() if cfg is None else cfg
    rex = {r.tool_id: r for r in toolrex}
    fields_by_view: dict[str, list[str]] = cfg["profile_fields"]
    pad = cfg["padding"]
    views: dict[str, list[ViewRow]] = {v: [] for v in STATIC_VIEWS}
    texts: dict[str, dict[str, str]] = {}
    for tool in tools:
        per_view = {"d0": tool.d0_text}
        for view_id, fields in fields_by_view.items():
            prof = profile(rex.get(tool.tool_id), fields)
            per_view[view_id] = with_keys(tool, {"tool_profile": prof}) if prof else tool.d0_text
        target = n_words(per_view[pad["match_view"]])
        per_view["d0_pad"] = pad_to(tool, target, pad["key"], pad["filler"])
        texts[tool.tool_id] = per_view
    for view_id in STATIC_VIEWS:
        views[view_id] = [_row(t, texts[t.tool_id][view_id]) for t in tools]
    return views


def placeholder_generated_views(tools: list[ToolRow]) -> dict[str, list[ViewRow]]:
    """Fake text for the three generated views, for fixture data only."""
    out = {}
    for view_id in GENERATED_VIEWS:
        out[view_id] = [_row(t, f"{t.d0_text} [placeholder {view_id}]") for t in tools]
    return out


def build_views(tools: list[ToolRow], toolrex: list[ToolRexRow]) -> dict[str, list[ViewRow]]:
    """All nine views, generated ones as placeholders: for fixtures and tests only."""
    views = build_static_views(tools, toolrex) | placeholder_generated_views(tools)
    check_same_tools(views)
    return {v: views[v] for v in VIEW_IDS}


# --- Validation (Rule 8) ----------------------------------------------------------------------


def check_views(views: dict[str, list[ViewRow]], partial: Iterable[str] = ()) -> dict[str, int]:
    """Rule 8: every view has the same (tool_id, name) set, and no empty text. Views named in
    `partial` (generated views under the pilot exception) may cover a subset, with the same
    names. Returns the number of tools in each view."""
    partial = set(partial)
    full = [v for v in views if v not in partial]
    if not full:
        raise ValueError("need at least one view that covers the whole catalog")
    reference: set[tuple[str, str]] | None = None
    coverage = {}
    for view_id in full + sorted(partial & set(views)):
        rows = views[view_id]
        pairs = {(r.tool_id, r.name) for r in rows}
        if len(pairs) != len(rows):
            raise ValueError(f"{view_id}: duplicate tools")
        if any(not r.text.strip() for r in rows):
            raise ValueError(f"{view_id}: empty text")
        if reference is None:
            reference = pairs
        elif view_id in partial:
            if not pairs <= reference:
                raise ValueError(f"{view_id}: tools or names not in the catalog (Rule 8)")
        elif pairs != reference:
            raise ValueError(f"{view_id}: tool IDs or names differ from other views (Rule 8)")
        coverage[view_id] = len(rows)
    return coverage


def check_same_tools(views: dict[str, list[ViewRow]]) -> None:
    """Rule 8 with no exception: every view covers the whole catalog."""
    check_views(views)


def view_stats(rows: list[ViewRow]) -> dict[str, float]:
    lengths = sorted(r.n_words for r in rows)
    return {
        "tools": len(lengths),
        "min": lengths[0],
        "median": statistics.median(lengths),
        "mean": round(statistics.fmean(lengths), 1),
        "p95": lengths[min(len(lengths) - 1, int(0.95 * len(lengths)))],
        "max": lengths[-1],
    }


def stats_table(views: dict[str, list[ViewRow]]) -> str:
    """Markdown table of words per view, for `docs/data_audit.md`."""
    lines = ["| View | Tools | min | median | mean | p95 | max |", "|---|---|---|---|---|---|---|"]
    for view_id in [v for v in VIEW_IDS if v in views]:
        s = view_stats(views[view_id])
        lines.append(
            f"| `{view_id}` | {s['tools']:,} | {s['min']} | {s['median']:g} | {s['mean']} "
            f"| {s['p95']} | {s['max']:,} |"
        )
    return "\n".join(lines)
