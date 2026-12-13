"""`odtr views ...` commands. See `odtr.views` for what each view is."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from odtr.config import REPO_ROOT, VIEW_IDS, data_path, load_base
from odtr.contracts import (
    RunRecord,
    SplitRow,
    ToolRexRow,
    ToolRow,
    ViewRow,
    read_jsonl,
    read_parquet,
    write_parquet,
)
from odtr.data import BUILD_INFO
from odtr.manifest import CUT_VIEWS
from odtr.selection import cap_card_text
from odtr.views.errfb import balanced_cases, failure_cases, guidelines_prompt
from odtr.views.files import (
    export_view,
    generation_report,
    read_tool_ids,
    sample_tools,
    samples_markdown,
)
from odtr.views.generation import (
    GenResult,
    LeakGuard,
    MockGenerator,
    assemble,
    build_generator,
    d0_fallbacks,
    generate,
)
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
        bool, typer.Option(help="No pilot exception: every FP4 view, full catalog.")
    ] = False,
) -> None:
    """Validate every view file under data/views (Rule 8) and print view statistics. With
    --strict (the freeze, and the end of the pilot exception), every view not cut from FP4
    (`manifest.CUT_VIEWS`, DEC-15: all but `d_errfb`) must exist and cover every tool in
    processed/tools.parquet; a cut view is not checked, as the freeze does not hash it."""
    out = data_path("views")
    ids = [v for v in VIEW_IDS if v not in CUT_VIEWS] if strict else list(VIEW_IDS)
    views = _existing(out, ids)
    missing = [v for v in ids if v not in views]
    if strict and missing:
        raise typer.BadParameter(f"missing views {missing}")
    coverage = check_views(views, partial=() if strict else GENERATED_VIEWS)
    if strict:
        tools, _, _ = _load_processed()
        short = {v: n for v, n in coverage.items() if n != len(tools)}
        if short:
            raise typer.BadParameter(
                f"views do not cover all {len(tools)} catalog tools (Rule 8): {short}"
            )
    typer.echo(f"Rule 8 OK; coverage {coverage}; missing {missing}")
    typer.echo(stats_table(views))


GENERATABLE = ("d0_queries", "dcon", "d_errfb")
ViewOpt = Annotated[str, typer.Option(help="d0_queries, dcon or d_errfb.")]
GUIDELINES_FILE = "d_errfb_guidelines.json"  # under views/logs/, next to the generation logs
ToolIdsOpt = Annotated[
    Path | None,
    typer.Option(
        help="Tools to generate: WS-B's results/pilot/pilot_tools.json (a `tool_ids` list), a "
        "JSON list, or one ID per line. Default: the whole catalog."
    ),
]


def _check_view(view: str) -> None:
    if view not in GENERATABLE:
        raise typer.BadParameter(f"--view must be one of {GENERATABLE}")


def _views_out(mock: bool) -> Path:
    return data_path("views") / "_mock" if mock else data_path("views")


def _client(generator: str | None, gen_cfg: dict[str, Any], mock_reply: str | None) -> Any:
    """The pinned generator, or with `mock_reply` a fake that always gives that reply."""
    if mock_reply is not None:
        return MockGenerator(reply=lambda _: mock_reply)
    client = build_generator(generator or gen_cfg["generator"], gen_cfg)
    typer.echo(f"generator {client.name}: {client.model_id} @ {client.revision}, {client.backend}")
    return client


def _guidelines(out: Path) -> str:
    path = out / "logs" / GUIDELINES_FILE
    if not path.exists():
        raise typer.BadParameter(
            f"no {path}; write the guidelines first with `odtr views errfb-guidelines`"
        )
    return str(json.loads(path.read_text(encoding="utf-8"))["guidelines"])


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
    fallback_d0: Annotated[
        bool,
        typer.Option(
            help="DEC-5 (full catalog): tools whose output was cut at max_tokens or did not "
            "parse get their d0 text, so the view covers the catalog. Listed when written."
        ),
    ] = False,
) -> None:
    """Generate a view with the pinned generator, then write $ODTR_DATA_ROOT/views/{view}.parquet
    from the log in views/logs/{view}.jsonl. Resumable: rerun the same command after a stop
    (a job time limit), or with a longer tool list to top up. The endpoint comes from BASE_URL /
    API_KEY (or the entry's base_url_env / api_key_env), as in docs/serving.md. d_errfb reads
    the guidelines written by `odtr views errfb-guidelines`."""
    _check_view(view)
    gen_cfg = _views_cfg()["generation"]
    tools, _, _ = _load_processed()
    chosen = _select(tools, tool_ids)
    out = _views_out(mock)
    fake = json.dumps([f"example request {i}" for i in range(gen_cfg["n_example_queries"])])
    reply = (fake if view == "d0_queries" else "A mock description.") if mock else None
    extra = {"guidelines": _guidelines(out)} if view == "d_errfb" else {}
    client = _client(generator, gen_cfg, reply)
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
        **extra,
    )
    rows = assemble(tools, log_path, fallback_d0=fallback_d0)
    if rows:
        write_parquet(out / f"{view}.parquet", rows)
    done = {r.tool_id for r in rows}
    missing = [t.tool_id for t in chosen if t.tool_id not in done]
    typer.echo(f"{view}: {counts}; {len(rows)} tools in {out / f'{view}.parquet'}")
    if fallback_d0:
        fell_back = d0_fallbacks(tools, log_path)
        typer.echo(f"{len(fell_back)} tools fell back to d0 (DEC-5): {fell_back}")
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


@app.command("errfb-guidelines")
def errfb_guidelines_cmd(
    records: Annotated[
        Path,
        typer.Option(
            help="The DEC-6 run's records.jsonl (WS-C, HO-10): the d0 prompt view on the dev "
            "oracle pool."
        ),
    ],
    generator: Annotated[
        str | None, typer.Option(help="Key in the generator group of configs/models.yaml.")
    ] = None,
    max_cases: Annotated[int, typer.Option(min=1, help="Failures shown to the model.")] = 50,
    mock: Annotated[bool, typer.Option(help="Fake guidelines, under views/_mock/.")] = False,
) -> None:
    """d_errfb step 1 (PLAN.md Phase 3b): turn the DEC-6 run's dev failures into general
    description guidelines, with one call to the pinned generator. Writes
    views/logs/d_errfb_guidelines.json (prompt, output, generator, records hash), which
    `odtr views generate --view d_errfb` then applies to every tool.

    Rule 3: only dev records are read (test and api_subset queries are refused), and the
    guidelines are refused if they quote any query. Refuses to overwrite existing guidelines:
    new guidelines mean a new d_errfb log."""
    gen_cfg = _views_cfg()["generation"]
    out = _views_out(mock)
    path = out / "logs" / GUIDELINES_FILE
    if path.exists():
        raise typer.BadParameter(f"{path} exists; delete it and the d_errfb log to start over")
    splits = data_path("splits")
    dev = read_jsonl(splits / "dev.jsonl", SplitRow)
    locked = {
        r.query_id
        for name in ("test", "api_subset")
        for r in read_jsonl(splits / f"{name}.jsonl", SplitRow)
    }
    # The tools' text as the selector saw it: cut like its cards (DEC-9 step 5), which also keeps
    # the prompt inside the context window.
    max_chars = load_base()["selection"].get("card_max_chars")
    d0_rows = read_parquet(data_path("views") / "d0.parquet", ViewRow)
    d0 = {r.tool_id: r for r in cap_card_text(d0_rows, max_chars)}
    recs = sorted(read_jsonl(records, RunRecord), key=lambda r: (r.query_id, r.trial_id))
    cases = failure_cases(recs, dev, d0, locked)
    if not cases:
        raise typer.BadParameter(f"{records}: no failures to learn from")
    template = (REPO_ROOT / gen_cfg["prompts"]["d_errfb_guidelines"]).read_text(encoding="utf-8")
    prompt = guidelines_prompt(template, cases, max_cases=max_cases)
    client = _client(generator, gen_cfg, "1. A mock guideline." if mock else None)
    raw = client.complete(prompt)
    result = raw if isinstance(raw, GenResult) else GenResult(text=raw)
    if result.finish_reason == "length":
        raise typer.BadParameter("guidelines were cut at max_tokens; nothing written")
    guidelines = result.text.strip()
    if not guidelines:
        raise typer.BadParameter("the generator returned no guidelines; nothing written")
    LeakGuard.from_splits_dir(splits).check(guidelines)  # Rule 3: no query text in them
    entry = {
        "generator": client.name,
        "generator_revision": getattr(client, "revision", None),
        "timestamp": datetime.now(UTC).isoformat(),
        "records": str(records),
        "records_sha256": hashlib.sha256(Path(records).read_bytes()).hexdigest(),
        "n_records": len(recs),
        "n_failures": len(cases),
        "cases_shown": min(len(cases), max_cases),
        "cases_shown_by_category": dict(
            sorted(Counter(c["category"] for c in balanced_cases(cases, max_cases)).items())
        ),
        "card_max_chars": max_chars,
        "max_tokens": gen_cfg["max_tokens"],
        "prompt": prompt,
        "raw_output": result.text,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "guidelines": guidelines,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    typer.echo(
        f"{len(cases)} failures of {len(recs)} records; {entry['cases_shown']} shown "
        f"{entry['cases_shown_by_category']}"
    )
    typer.echo(f"guidelines written to {path}:\n{guidelines}")


@app.command("sample-tools")
def sample_tools_cmd(
    out: Annotated[Path, typer.Option(help="Where to write the tool list (JSON).")],
    n: Annotated[int, typer.Option(min=1, help="How many tools.")] = 200,
) -> None:
    """The generation pilot's tool list (E-A1 Part 1): `n` tools stratified by category, equal
    shares (a category with too few tools gives the rest to the others), seeded with
    `global_seed`. Writes {"tool_ids": [...]} for `odtr views generate --tool-ids`."""
    tools, _, _ = _load_processed()
    ids = sample_tools(tools, n, seed=load_base()["global_seed"])
    out.parent.mkdir(parents=True, exist_ok=True)
    body = {"n": len(ids), "seed": load_base()["global_seed"], "tool_ids": ids}
    out.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"{len(ids)} tools written to {out}")


@app.command("report")
def report_cmd(
    view: ViewOpt,
    mock: Annotated[bool, typer.Option(help="Report on views/_mock/.")] = False,
) -> None:
    """Check a generated view (HO-7, HO-11): counts, failures by error, d0 fallbacks, tools
    never called, completion tokens, the not-use sentence rate (dcon, d_errfb), and the
    SHA-256 of the view and its log, to record in docs/status/WS-A.md. Prints JSON."""
    _check_view(view)
    tools, _, _ = _load_processed()
    typer.echo(json.dumps(generation_report(view, _views_out(mock), tools), indent=2))
