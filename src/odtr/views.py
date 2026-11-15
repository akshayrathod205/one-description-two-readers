"""STUB (WS-0 bootstrap). Owner: WS-A. Replace with the real view builder (PLAN.md Phase 3):
templates from the `views` section of configs/base.yaml (DEC-7), padding per DEC-8, and
generated views from the DEC-5 generator.

What the stub does: builds all nine views from S-1 with placeholder templates. The three
generated views (`d0_queries`, `dcon`, `d_errfb`) are fake text so downstream code has files to
read. It does enforce Rule 8 (identical tool IDs and names across views).
"""

from __future__ import annotations

import typer

from odtr.config import VIEW_IDS, data_path
from odtr.contracts import ToolRexRow, ToolRow, ViewRow, read_parquet, write_parquet

app = typer.Typer(help="Description views (S-3). STUB.", no_args_is_help=True)

PAD_WORD = "pad"


def _field_lines(rex: ToolRexRow | None, fields: tuple[str, ...]) -> list[str]:
    if rex is None:
        return []
    lines = []
    for field in fields:
        value = getattr(rex, field)
        if isinstance(value, list):
            value = ", ".join(value)
        if value:
            lines.append(f"{field}: {value}")
    return lines


def build_views(tools: list[ToolRow], toolrex: list[ToolRexRow]) -> dict[str, list[ViewRow]]:
    rex = {r.tool_id: r for r in toolrex}
    all_fields = ("function_desc", "tags", "when_to_use", "limitations")
    texts: dict[str, dict[str, str]] = {v: {} for v in VIEW_IDS}
    for t in tools:
        r = rex.get(t.tool_id)

        def join(*fields: str, _d0: str = t.d0_text, _r: ToolRexRow | None = r) -> str:
            return "\n".join([_d0, *_field_lines(_r, fields)])

        texts["d0"][t.tool_id] = t.d0_text
        texts["d0_func"][t.tool_id] = join("function_desc")
        texts["d0_tags"][t.tool_id] = join("tags")
        texts["d0_whenlim"][t.tool_id] = join("when_to_use", "limitations")
        texts["dfull"][t.tool_id] = join(*all_fields)
        texts["d0_queries"][t.tool_id] = f"{t.d0_text}\nExample queries: (stub) use {t.name}."
        texts["dcon"][t.tool_id] = t.d0_text.split(". ")[0].rstrip(".") + "."
        texts["d_errfb"][t.tool_id] = f"{t.d0_text} (stub rewrite)"
        gap = len(texts["dfull"][t.tool_id].split()) - len(t.d0_text.split())
        texts["d0_pad"][t.tool_id] = " ".join([t.d0_text, *([PAD_WORD] * max(gap, 0))])
    views = {
        v: [
            ViewRow(tool_id=t.tool_id, name=t.name, text=s, n_words=len(s.split()))
            for t in tools
            for s in [texts[v][t.tool_id]]
        ]
        for v in VIEW_IDS
    }
    check_same_tools(views)
    return views


def check_same_tools(views: dict[str, list[ViewRow]]) -> None:
    """Rule 8: every view has the same (tool_id, name) set."""
    reference = None
    for view_id, rows in views.items():
        pairs = {(r.tool_id, r.name) for r in rows}
        if len(pairs) != len(rows):
            raise ValueError(f"{view_id}: duplicate tools")
        if reference is None:
            reference = pairs
        elif pairs != reference:
            raise ValueError(f"{view_id}: tool IDs or names differ from other views (Rule 8)")


@app.command("build")
def build() -> None:
    """Write data/views/{view_id}.parquet for all nine views."""
    processed = data_path("processed")
    tools = read_parquet(processed / "tools.parquet", ToolRow)
    toolrex = read_parquet(processed / "toolrex.parquet", ToolRexRow)
    out = data_path("views")
    for view_id, rows in build_views(tools, toolrex).items():
        write_parquet(out / f"{view_id}.parquet", rows)
    typer.echo(f"views: {len(VIEW_IDS)} views x {len(tools)} tools")
