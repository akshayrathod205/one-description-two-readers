"""`odtr views ...` commands. See `odtr.views` for what each view is."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.config import REPO_ROOT, VIEW_IDS, data_path
from odtr.contracts import ToolRexRow, ToolRow, ViewRow, read_parquet, write_parquet
from odtr.data import BUILD_INFO
from odtr.views.generation import LeakGuard, MockGenerator, assemble, generate
from odtr.views.static import (
    GENERATED_VIEWS,
    _views_cfg,
    build_static_views,
    check_views,
    placeholder_generated_views,
    stats_table,
)

app = typer.Typer(help="Description views (S-3).", no_args_is_help=True)


def _load_processed() -> tuple[list[ToolRow], list[ToolRexRow], dict[str, Any]]:
    processed = data_path("processed")
    tools = read_parquet(processed / "tools.parquet", ToolRow)
    toolrex = read_parquet(processed / "toolrex.parquet", ToolRexRow)
    info_path = processed / BUILD_INFO
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
    return tools, toolrex, info


def _existing(out: Path, view_ids: Iterable[str]) -> dict[str, list[ViewRow]]:
    return {
        v: read_parquet(out / f"{v}.parquet", ViewRow)
        for v in view_ids
        if (out / f"{v}.parquet").exists()
    }


@app.command("build")
def build() -> None:
    """Write data/views/{view_id}.parquet for the six static views. Existing generated views
    are validated against them (Rule 8, with the pilot exception)."""
    tools, toolrex, info = _load_processed()
    out = data_path("views")
    views = build_static_views(tools, toolrex)
    if info.get("source") == "fixtures":
        views |= placeholder_generated_views(tools)
        typer.echo("fixture data: writing placeholder generated views")
    for view_id, rows in views.items():
        write_parquet(out / f"{view_id}.parquet", rows)
    generated = _existing(out, [v for v in GENERATED_VIEWS if v not in views])
    coverage = check_views(views | generated, partial=GENERATED_VIEWS)
    typer.echo(f"views: {len(views)} built for {len(tools)} tools; coverage {coverage}")
    typer.echo(stats_table(views | generated))


@app.command("check")
def check_cmd(
    strict: Annotated[
        bool, typer.Option(help="No pilot exception: all nine, full catalog.")
    ] = False,
) -> None:
    """Validate every view file under data/views (Rule 8) and print view statistics."""
    out = data_path("views")
    views = _existing(out, VIEW_IDS)
    missing = [v for v in VIEW_IDS if v not in views]
    if strict and missing:
        raise typer.BadParameter(f"missing views {missing}")
    coverage = check_views(views, partial=() if strict else GENERATED_VIEWS)
    typer.echo(f"Rule 8 OK; coverage {coverage}; missing {missing}")
    typer.echo(stats_table(views))


@app.command("generate")
def generate_cmd(
    view: Annotated[str, typer.Option(help="d0_queries or dcon.")],
    tool_ids: Annotated[
        Path | None, typer.Option(help="File with one tool ID per line (default: all tools).")
    ] = None,
    mock: Annotated[bool, typer.Option(help="Use a fixed fake reply (dry run).")] = False,
) -> None:
    """Generate a view for some or all tools, then write data/views/{view}.parquet from the log
    in data/views/logs/{view}.jsonl. Resumable. `--mock` writes under data/views/_mock/ so fake
    text never reaches a real view file."""
    if view not in ("d0_queries", "dcon"):
        raise typer.BadParameter("generate d0_queries or dcon; d_errfb needs the DEC-6 run")
    if not mock:
        raise typer.BadParameter(
            "no generator client yet: it comes with HO-4 (WS-C, docs/serving.md). Use --mock."
        )
    gen_cfg = _views_cfg()["generation"]
    tools, _, _ = _load_processed()
    if tool_ids is not None:
        wanted = {line.strip() for line in tool_ids.read_text().splitlines() if line.strip()}
        unknown = wanted - {t.tool_id for t in tools}
        if unknown:
            raise typer.BadParameter(f"unknown tool IDs {sorted(unknown)[:5]}")
        tools = [t for t in tools if t.tool_id in wanted]
    fake = json.dumps([f"example request {i}" for i in range(gen_cfg["n_example_queries"])])
    generator = MockGenerator(
        reply=lambda _: fake if view == "d0_queries" else "A mock description.", name="mock"
    )
    template = (REPO_ROOT / gen_cfg["prompts"][view]).read_text(encoding="utf-8")
    guard = LeakGuard.from_splits_dir(data_path("splits"))
    out = data_path("views") / "_mock" if mock else data_path("views")
    log_path = out / "logs" / f"{view}.jsonl"
    counts = generate(view, tools, generator, template, log_path, guard, gen_cfg)
    all_tools, _, _ = _load_processed()
    rows = assemble(all_tools, log_path)
    if rows:
        write_parquet(out / f"{view}.parquet", rows)
    typer.echo(f"{view}: {counts}; {len(rows)} tools in {out / f'{view}.parquet'}")
