"""`odtr views ...` commands. See `odtr.views` for what each view is."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.config import REPO_ROOT, VIEW_IDS, data_path, load_base
from odtr.contracts import ToolRexRow, ToolRow, ViewRow, read_parquet, write_parquet
from odtr.data import BUILD_INFO
from odtr.views.files import export_view, read_tool_ids, samples_markdown
from odtr.views.generation import LeakGuard, MockGenerator, assemble, build_generator, generate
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


GENERATABLE = ("d0_queries", "dcon")
ViewOpt = Annotated[str, typer.Option(help="d0_queries or dcon.")]
ToolIdsOpt = Annotated[
    Path | None,
    typer.Option(
        help="Tools to generate: WS-B's results/pilot/pilot_tools.json (a `tool_ids` list), a "
        "JSON list, or one ID per line. Default: the whole catalog."
    ),
]


def _check_view(view: str) -> None:
    if view not in GENERATABLE:
        raise typer.BadParameter(
            f"--view must be one of {GENERATABLE}; d_errfb needs the DEC-6 run"
        )


def _select(tools: list[ToolRow], tool_ids: Path | None) -> list[ToolRow]:
    if tool_ids is None:
        return tools
    wanted = read_tool_ids(tool_ids)
    by_id = {t.tool_id: t for t in tools}
    unknown = [t for t in wanted if t not in by_id]
    if unknown:
        raise typer.BadParameter(f"{len(unknown)} tool IDs are not in the catalog: {unknown[:5]}")
    return [by_id[t] for t in wanted]


@app.command("generate")
def generate_cmd(
    view: ViewOpt,
    tool_ids: ToolIdsOpt = None,
    generator: Annotated[
        str | None,
        typer.Option(
            help="Key in the generator group of configs/models.yaml (default: views.generation.generator in base.yaml)."
        ),
    ] = None,
    concurrency: Annotated[int, typer.Option(min=1, help="Parallel calls (vLLM: 16).")] = 1,
    retry_failed: Annotated[
        bool, typer.Option(help="Call tools whose earlier attempt failed again.")
    ] = False,
    mock: Annotated[bool, typer.Option(help="Fake replies, written under views/_mock/.")] = False,
) -> None:
    """Generate a view with the pinned generator, then write $ODTR_DATA_ROOT/views/{view}.parquet
    from the log in views/logs/{view}.jsonl. Resumable: rerun the same command after a stop, or
    with a longer tool list to top up. The endpoint comes from BASE_URL / API_KEY (or the
    entry's base_url_env / api_key_env), as in docs/serving.md."""
    _check_view(view)
    gen_cfg = _views_cfg()["generation"]
    tools, _, _ = _load_processed()
    chosen = _select(tools, tool_ids)
    if mock:
        fake = json.dumps([f"example request {i}" for i in range(gen_cfg["n_example_queries"])])
        client: Any = MockGenerator(
            reply=lambda _: fake if view == "d0_queries" else "A mock description."
        )
        out = data_path("views") / "_mock"
    else:
        client = build_generator(generator or gen_cfg["generator"], gen_cfg)
        out = data_path("views")
        typer.echo(
            f"generator {client.name}: {client.model_id} @ {client.revision}, {client.backend}"
        )
    template = (REPO_ROOT / gen_cfg["prompts"][view]).read_text(encoding="utf-8")
    guard = LeakGuard.from_splits_dir(data_path("splits"))
    log_path = out / "logs" / f"{view}.jsonl"
    counts = generate(
        view,
        chosen,
        client,
        template,
        log_path,
        guard,
        gen_cfg,
        concurrency=concurrency,
        retry_failed=retry_failed,
    )
    rows = assemble(tools, log_path)
    if rows:
        write_parquet(out / f"{view}.parquet", rows)
    done = {r.tool_id for r in rows}
    missing = [t.tool_id for t in chosen if t.tool_id not in done]
    typer.echo(f"{view}: {counts}; {len(rows)} tools in {out / f'{view}.parquet'}")
    if missing:
        typer.echo(
            f"{len(missing)} listed tools have no text yet (failed: see the log), e.g. "
            f"{missing[:5]}. Rerun with --retry-failed to call them again."
        )


@app.command("export")
def export_cmd(
    view: ViewOpt,
    tool_ids: Annotated[
        Path,
        typer.Option(help="The tool list the pilot needs, e.g. results/pilot/pilot_tools.json."),
    ],
    to: Annotated[Path, typer.Option(help="Pilot folder in the repo.")] = REPO_ROOT
    / "results"
    / "pilot",
    allow_failed: Annotated[
        bool,
        typer.Option(
            help="Export even if some listed tools have a failed call in the log: they are "
            "left out and listed. Never-called tools still refuse."
        ),
    ] = False,
) -> None:
    """Copy a generated view into results/pilot/data/views/ (what `make pilot-inputs` copies)
    and its log into results/pilot/logs/views/, for committing. Refuses unless every listed tool
    has generated text (or, with --allow-failed, a logged failure)."""
    _check_view(view)
    tools, _, _ = _load_processed()
    info = export_view(
        view, data_path("views"), tools, read_tool_ids(tool_ids), to, allow_failed=allow_failed
    )
    for key in ("view_file", "log_file"):
        typer.echo(
            f"{key.split('_')[0]}: {info[key]}  sha256:{info[key.replace('file', 'sha256')]}"
        )
    if info["failed"]:
        typer.echo(
            f"{view}: {info['tools']} tools; {len(info['failed'])} of {info['listed']} listed "
            f"failed and are not in the view: {info['failed']}"
        )
    else:
        typer.echo(f"{view}: {info['tools']} tools, covering all {info['listed']} listed")


@app.command("samples")
def samples_cmd(
    view: ViewOpt,
    n: Annotated[int, typer.Option(help="How many tools.")] = 30,
) -> None:
    """Print `n` seeded random generated texts as a Markdown table for docs/data_audit.md §9."""
    _check_view(view)
    out = data_path("views")
    generated = read_parquet(out / f"{view}.parquet", ViewRow)
    d0 = (
        {r.tool_id: r for r in read_parquet(out / "d0.parquet", ViewRow)}
        if (out / "d0.parquet").exists()
        else {}
    )
    typer.echo(samples_markdown(view, generated, d0, n=n, seed=load_base()["global_seed"]))
