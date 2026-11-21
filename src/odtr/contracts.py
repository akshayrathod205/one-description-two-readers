"""Seam schemas S-1 to S-7 (TEAM.md §1). PROTECTED: changes need sign-off from all four members.

Each seam is a file on disk, written by one workstream and read by others. Every row model here
is the contract for one file; `SEAMS` lists where each file lives and who produces it.

Paths are relative to `$ODTR_DATA_ROOT` (S-1 to S-5), the runs directory (S-6), or the repo
(S-7). Parquet seams use the row model's fields as their columns.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import BaseModel, ConfigDict, Field, model_validator

from odtr.config import SPLIT_INDEX_VIEWS, SPLIT_PROMPT_VIEWS, ViewId, make_condition_id

NonEmpty = Annotated[str, Field(min_length=1)]
Category = Literal["web", "code", "customized"]
Split = Literal["dev", "test", "api_subset", "pilot"]
# api_subset runs read the test pools, filtered; pilot runs (FP3) read the dev pools, filtered.
PoolSplit = Literal["dev", "test"]
PoolType = Literal["retrieved", "oracle"]


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _distinct(values: Sequence[str], what: str) -> None:
    if len(set(values)) != len(values):
        raise ValueError(f"{what} must be distinct")


# --- S-1: processed data (producer WS-A) ---------------------------------------------------
# data/processed/{tools,toolrex,queries,tooleq}.parquet


class ToolRow(BaseModel):
    """`tools.parquet`. Raw ToolRet fields may be kept as extra columns."""

    model_config = ConfigDict(extra="allow")

    tool_id: NonEmpty
    name: NonEmpty
    category: Category
    d0_text: NonEmpty


class ToolRexRow(_Row):
    """`toolrex.parquet`. Fields may be missing for some tools; coverage is audited (Phase 1).
    `expanded_doc` is Tool-REX's released full document, if any (DEC-7)."""

    tool_id: NonEmpty
    function_desc: str | None
    tags: list[str] | None
    when_to_use: str | None
    limitations: str | None
    expanded_doc: str | None = None


class QueryRow(_Row):
    """`queries.parquet`: every ToolRet query. Single-tool queries have one gold tool."""

    query_id: NonEmpty
    text: NonEmpty
    category: Category
    gold_tool_ids: list[NonEmpty] = Field(min_length=1)


class ToolEqRow(_Row):
    """`tooleq.parquet`: one row per query ToolEQ covers. An empty list means "covered, no
    equivalents"; a query with no row is not covered."""

    query_id: NonEmpty
    equivalent_tool_ids: list[NonEmpty]


# --- S-2: splits and gold sets (producer WS-A) ---------------------------------------------
# data/splits/{dev,test,api_subset,pilot}.jsonl + data/splits/MANIFEST.json


class SplitRow(_Row):
    """One single-tool query in a split. `gold_ids` is G(q) = labeled tool + ToolEQ equivalents."""

    query_id: NonEmpty
    split: Split
    category: Category
    text: NonEmpty
    labeled_tool_id: NonEmpty
    gold_ids: list[NonEmpty] = Field(min_length=1)
    tooleq_covered: bool

    @model_validator(mode="after")
    def _check(self) -> SplitRow:
        _distinct(self.gold_ids, "gold_ids")
        if self.labeled_tool_id not in self.gold_ids:
            raise ValueError("labeled_tool_id must be in gold_ids")
        return self


# --- S-3: description views (producer WS-A) ------------------------------------------------
# data/views/{view_id}.parquet. Identical tool_id/name sets across all nine views (Rule 8).


class ViewRow(_Row):
    tool_id: NonEmpty
    name: NonEmpty
    text: NonEmpty
    n_words: int = Field(ge=1)

    @model_validator(mode="after")
    def _check(self) -> ViewRow:
        if self.n_words != len(self.text.split()):
            raise ValueError("n_words must equal len(text.split())")
        return self


# --- S-4: retrieval cache (producer WS-B) --------------------------------------------------
# data/cache/{retriever}/{index_view}.parquet. Top 100 per query, all ToolRet queries.


class CacheRow(_Row):
    query_id: NonEmpty
    rank: int = Field(ge=1)  # 1 = best
    tool_id: NonEmpty
    score: float


# --- S-5: candidate pools (producer WS-B) --------------------------------------------------
# data/pools/retrieved/{retriever}/{index_view}/{dev,test}.jsonl
# data/pools/oracle/{dev,test}.jsonl + data/pools/oracle/MANIFEST.json (frozen, Rule 2)


class RankedTool(_Row):
    tool_id: NonEmpty
    score: float
    rank: int = Field(ge=1)


class PoolRow(_Row):
    """One query's candidate pool. `candidates` is the shown order (shuffled once with
    `shuffle_seed`); `retrieved_list` is the top-k ranking it came from, before shuffling.
    Oracle pools come from the `d0` ranking of the DEC-3 retriever, with the labeled gold tool
    replacing rank k when no tool in G(q) was retrieved (`gold_injected`)."""

    query_id: NonEmpty
    split: PoolSplit
    pool_type: PoolType
    source_retriever: NonEmpty
    source_index_view: ViewId
    candidates: list[NonEmpty] = Field(min_length=1)
    retrieved_list: list[RankedTool] = Field(min_length=1)
    gold_ids: list[NonEmpty] = Field(min_length=1)
    gold_injected: bool | None
    shuffle_seed: int

    @model_validator(mode="after")
    def _check(self) -> PoolRow:
        _distinct(self.candidates, "candidates")
        if len(self.candidates) != len(self.retrieved_list):
            raise ValueError("candidates and retrieved_list must have the same length")
        ranked = [t.tool_id for t in sorted(self.retrieved_list, key=lambda t: t.rank)]
        if self.pool_type == "retrieved":
            if self.gold_injected is not None:
                raise ValueError("gold_injected is only set on oracle pools")
            if set(self.candidates) != set(ranked):
                raise ValueError("retrieved pool candidates must be the retrieved_list tools")
            return self
        if self.gold_injected is None:
            raise ValueError("oracle pools must set gold_injected")
        if self.source_index_view != "d0":
            raise ValueError("oracle pools are built from the d0 ranking")
        if not set(self.candidates) & set(self.gold_ids):
            raise ValueError("oracle pool must contain at least one gold tool")
        if not self.gold_injected:
            if set(self.candidates) != set(ranked):
                raise ValueError("oracle pool candidates must be the retrieved_list tools")
            return self
        # Injected: retrieved_list is the original d0 top k (no gold); rank k is replaced.
        if set(ranked) & set(self.gold_ids):
            raise ValueError("gold_injected is true but a gold tool was retrieved")
        added = set(self.candidates) - set(ranked[:-1])
        if len(added) != 1 or not added <= set(self.gold_ids):
            raise ValueError("an injected oracle pool replaces the rank-k tool with a gold tool")
        return self


def validate_pools(rows: Iterable[PoolRow], k: int) -> int:
    """Pool-level checks that need k: every pool has exactly k candidates, one row per query."""
    seen: set[tuple[str, str]] = set()
    n = 0
    for row in rows:
        if len(row.candidates) != k:
            raise ValueError(f"{row.query_id}: pool has {len(row.candidates)} tools, expected {k}")
        key = (row.split, row.query_id)
        if key in seen:
            raise ValueError(f"{row.query_id}: duplicate pool row")
        seen.add(key)
        n += 1
    return n


# --- S-6: run records, manifest, summary (producer WS-C runner; schema co-owned with WS-D) ---
# runs/<run_id>/records.jsonl   one RunRecord per selector call (Rule 7)
# runs/<run_id>/manifest.json   one RunManifest
# runs/<run_id>/summary.json    one RunSummary, written when the run completes


class ErrorInfo(_Row):
    """An exception raised by the selector call. The record is kept and scored incorrect."""

    type: NonEmpty
    message: str


class RunRecord(_Row):
    """One selector call. A call that raised has `error` set: it counts as a failure, is scored
    incorrect, and is never dropped or retried (Rule 5). Resume skips (query_id, trial_id)
    pairs already present in `records.jsonl`, including failures."""

    run_id: NonEmpty
    trial_id: int = Field(default=0, ge=0)
    condition_id: NonEmpty
    git_commit: NonEmpty
    config_hash: NonEmpty
    timestamp: datetime  # when the record was written
    started_at: datetime  # just before the call
    finished_at: datetime  # when the call returned or raised

    query_id: NonEmpty
    category: Category
    split: Split

    selector: NonEmpty
    selector_revision: NonEmpty

    retriever: str | None  # null for oracle
    index_view: ViewId | None  # null for oracle
    prompt_view: ViewId
    pool_type: PoolType

    candidates: list[NonEmpty] = Field(min_length=1)  # shown order
    retrieved_list: list[RankedTool] | None  # top k, retrieved pools only
    gold_ids: list[NonEmpty] = Field(min_length=1)
    gold_ranks: list[int | None] | None  # rank of each gold tool in retrieved_list; null for oracle
    gold_injected: bool | None  # oracle only

    raw_output: str | None  # null only when the call raised
    parsed_name: str | None
    parsed_tool_id: str | None
    parse_failure: bool
    correct: bool  # parsed_tool_id in gold_ids; false on error or parse failure

    prompt_tokens: int | None = Field(default=None, ge=0)  # null only when the call raised
    completion_tokens: int | None = Field(default=None, ge=0)
    latency_s: float | None = Field(default=None, ge=0)
    # The backend's stop reason ("stop", "length", ...); "length" means the output hit
    # max_tokens. Null when the call raised or the backend gave none.
    finish_reason: str | None = None

    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def _check(self) -> RunRecord:
        _distinct(self.candidates, "candidates")
        if self.finished_at < self.started_at:
            raise ValueError("finished_at is before started_at")
        expected = make_condition_id(
            self.pool_type, self.index_view, self.prompt_view, self.retriever
        )
        if self.condition_id != expected:
            raise ValueError(f"condition_id {self.condition_id!r} should be {expected!r}")
        self._check_pool_fields()
        if self.error is not None:
            if self.parsed_name or self.parsed_tool_id or self.parse_failure or self.correct:
                raise ValueError("an error record has no parse result and is scored incorrect")
            if self.finish_reason is not None:
                raise ValueError("an error record has no finish_reason")
            return self
        if self.raw_output is None:
            raise ValueError("raw_output is required unless the call raised")
        if None in (self.prompt_tokens, self.completion_tokens, self.latency_s):
            raise ValueError("token counts and latency are required unless the call raised")
        if self.parse_failure != (self.parsed_tool_id is None):
            raise ValueError("parse_failure must be true exactly when parsed_tool_id is null")
        if self.parsed_tool_id is not None and self.parsed_tool_id not in self.candidates:
            raise ValueError("parsed_tool_id must be one of the candidates")
        if self.correct != (self.parsed_tool_id in self.gold_ids):
            raise ValueError("correct must equal parsed_tool_id in gold_ids")
        return self

    def _check_pool_fields(self) -> None:
        if self.pool_type == "oracle":
            if self.retriever is not None or self.index_view is not None:
                raise ValueError("oracle records have null retriever and index_view")
            if self.retrieved_list is not None or self.gold_ranks is not None:
                raise ValueError("oracle records have null retrieved_list and gold_ranks")
            if self.gold_injected is None:
                raise ValueError("oracle records must set gold_injected")
            return
        if not self.retriever or self.index_view is None:
            raise ValueError("retrieved records must set retriever and index_view")
        if self.index_view != self.prompt_view and not (
            self.index_view in SPLIT_INDEX_VIEWS and self.prompt_view in SPLIT_PROMPT_VIEWS
        ):
            raise ValueError("split condition outside the 2x3 grid")
        if self.retrieved_list is None or self.gold_ranks is None:
            raise ValueError("retrieved records must set retrieved_list and gold_ranks")
        if self.gold_injected is not None:
            raise ValueError("gold_injected is only set on oracle records")
        if len(self.gold_ranks) != len(self.gold_ids):
            raise ValueError("gold_ranks must align with gold_ids")
        ranks = {t.tool_id: t.rank for t in self.retrieved_list}
        if self.gold_ranks != [ranks.get(g) for g in self.gold_ids]:
            raise ValueError("gold_ranks must match the ranks in retrieved_list")


class RunManifest(_Row):
    """Written at run start (`status: running`) and rewritten when every expected record exists
    (`status: complete`). Analysis reads only complete runs."""

    run_id: NonEmpty
    condition_id: NonEmpty
    trial_id: int = Field(default=0, ge=0)
    status: Literal["running", "complete"]
    owner: NonEmpty
    git_commit: NonEmpty
    config_hash: NonEmpty
    config: dict[str, Any]  # resolved: {"base": ..., "run": ...}
    selector: NonEmpty
    selector_revision: NonEmpty
    backend: NonEmpty  # inference backend, version, and precision (Rule 6)
    models: dict[str, Any]  # the models.yaml entries used
    data_hashes: dict[str, str]  # data-root-relative path -> sha256 of every input read
    # Repo-relative path -> sha256 of the system prompt and card template. base.yaml (and so
    # config_hash) holds only their paths; resume refuses if these change.
    prompt_hashes: dict[str, str]
    git_dirty: bool  # tracked files had uncommitted changes when the run started
    seeds: dict[str, int]
    hardware: dict[str, str]
    n_expected: int = Field(ge=0)
    created_at: datetime
    completed_at: datetime | None = None

    @model_validator(mode="after")
    def _check(self) -> RunManifest:
        if (self.status == "complete") != (self.completed_at is not None):
            raise ValueError("completed_at is set exactly when status is complete")
        return self


class RunSummary(_Row):
    """One per run. `n_failures` counts records whose call raised (`error` set);
    `n_parse_failures` counts unparseable outputs. Both are scored incorrect."""

    run_id: NonEmpty
    condition_id: NonEmpty
    trial_id: int = Field(default=0, ge=0)
    selector: NonEmpty
    selector_revision: NonEmpty
    backend: NonEmpty
    n_records: int = Field(ge=0)
    n_failures: int = Field(ge=0)
    n_parse_failures: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    wall_clock_s: float = Field(ge=0)  # first started_at to last finished_at

    @model_validator(mode="after")
    def _check(self) -> RunSummary:
        if self.n_failures + self.n_parse_failures > self.n_records:
            raise ValueError("more failures than records")
        if self.total_tokens != self.prompt_tokens + self.completion_tokens:
            raise ValueError("total_tokens must equal prompt_tokens + completion_tokens")
        return self

    @classmethod
    def from_records(cls, records: Sequence[RunRecord], backend: str) -> RunSummary:
        if not records:
            raise ValueError("cannot summarize a run with no records")
        first = records[0]
        keys = {(r.run_id, r.condition_id, r.trial_id, r.selector) for r in records}
        if len(keys) != 1:
            raise ValueError("records come from more than one run")
        prompt = sum(r.prompt_tokens or 0 for r in records)
        completion = sum(r.completion_tokens or 0 for r in records)
        start = min(r.started_at for r in records)
        end = max(r.finished_at for r in records)
        return cls(
            run_id=first.run_id,
            condition_id=first.condition_id,
            trial_id=first.trial_id,
            selector=first.selector,
            selector_revision=first.selector_revision,
            backend=backend,
            n_records=len(records),
            n_failures=sum(r.error is not None for r in records),
            n_parse_failures=sum(r.parse_failure for r in records),
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion,
            wall_clock_s=(end - start).total_seconds(),
        )


# --- S-7: results (producer WS-D) ------------------------------------------------------------
# results/<table>.csv (long format, ResultRow columns), results/run_registry.csv,
# results/figures/<name>.{png,pdf}


class ResultRow(_Row):
    """One number in a results table. Every table CSV uses these columns."""

    table: NonEmpty  # e.g. scores, view_effects, size_effects, split_grid, fixed_broken
    selector: str | None
    condition_id: str | None
    metric: NonEmpty  # e.g. acc, parse_failure_rate, failure_rate, mean_prompt_tokens
    value: float
    ci_low: float | None = None
    ci_high: float | None = None
    p_value: float | None = None
    n: int = Field(ge=0)


class RegistryRow(_Row):
    """`results/run_registry.csv`, generated from runs/*/manifest.json, never edited by hand."""

    run_id: NonEmpty
    owner: NonEmpty
    condition_id: NonEmpty
    trial_id: int = Field(ge=0)
    selector: NonEmpty
    split: Split
    config_hash: NonEmpty
    status: Literal["running", "complete"]
    n_records: int = Field(ge=0)


# --- Seam registry ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Seam:
    id: str
    producer: str
    root: Literal["data", "runs", "results"]
    pattern: str  # glob under root
    model: type[BaseModel]
    fmt: Literal["parquet", "jsonl", "json", "csv"]


SEAMS: tuple[Seam, ...] = (
    Seam("S-1", "WS-A", "data", "processed/tools.parquet", ToolRow, "parquet"),
    Seam("S-1", "WS-A", "data", "processed/toolrex.parquet", ToolRexRow, "parquet"),
    Seam("S-1", "WS-A", "data", "processed/queries.parquet", QueryRow, "parquet"),
    Seam("S-1", "WS-A", "data", "processed/tooleq.parquet", ToolEqRow, "parquet"),
    Seam("S-2", "WS-A", "data", "splits/*.jsonl", SplitRow, "jsonl"),
    Seam("S-3", "WS-A", "data", "views/*.parquet", ViewRow, "parquet"),
    Seam("S-4", "WS-B", "data", "cache/*/*.parquet", CacheRow, "parquet"),
    Seam("S-5", "WS-B", "data", "pools/retrieved/*/*/*.jsonl", PoolRow, "jsonl"),
    Seam("S-5", "WS-B", "data", "pools/oracle/*.jsonl", PoolRow, "jsonl"),
    Seam("S-6", "WS-C", "runs", "*/records.jsonl", RunRecord, "jsonl"),
    Seam("S-6", "WS-C", "runs", "*/manifest.json", RunManifest, "json"),
    Seam("S-6", "WS-C", "runs", "*/summary.json", RunSummary, "json"),
    Seam("S-7", "WS-D", "results", "run_registry.csv", RegistryRow, "csv"),
    Seam("S-7", "WS-D", "results", "scores.csv", ResultRow, "csv"),
)


# --- Reading and writing seam files ------------------------------------------------------


def _dump(row: BaseModel) -> dict[str, Any]:
    return row.model_dump(mode="json")


def write_jsonl(path: Path, rows: Iterable[BaseModel]) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(_dump(row), sort_keys=True, ensure_ascii=False) + "\n")
            n += 1
    return n


def append_jsonl(path: Path, row: BaseModel) -> None:
    """Append one validated row and flush, so a killed run loses at most the current call."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(_dump(row), sort_keys=True, ensure_ascii=False) + "\n")
        f.flush()


def read_jsonl[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    with Path(path).open(encoding="utf-8") as f:
        return [model.model_validate_json(line) for line in f if line.strip()]


def write_json(path: Path, row: BaseModel) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(_dump(row), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def read_json[M: BaseModel](path: Path, model: type[M]) -> M:
    return model.model_validate_json(Path(path).read_text(encoding="utf-8"))


def write_parquet(path: Path, rows: Iterable[BaseModel]) -> int:
    import pyarrow as pa
    import pyarrow.parquet as pq

    records = [row.model_dump(mode="python") for row in rows]
    if not records:
        raise ValueError(f"refusing to write an empty parquet seam: {path}")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(records), path)
    return len(records)


def read_parquet[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    import pyarrow.parquet as pq

    table = pq.read_table(path)
    required = {n for n, f in model.model_fields.items() if f.is_required()}
    missing = required - set(table.column_names)
    if missing:
        raise ValueError(f"{path} is missing columns {sorted(missing)}")
    return [model.model_validate(r) for r in table.to_pylist()]


def write_csv(path: Path, rows: Iterable[BaseModel], model: type[BaseModel]) -> int:
    import csv

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(model.model_fields)
    n = 0
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in rows:
            d = row.model_dump(mode="json")
            w.writerow({c: "" if d[c] is None else d[c] for c in cols})
            n += 1
    return n


def read_csv[M: BaseModel](path: Path, model: type[M]) -> list[M]:
    import csv

    with Path(path).open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return [model.model_validate({k: (v if v != "" else None) for k, v in r.items()}) for r in rows]


def read_seam_file(path: Path, seam: Seam) -> list[BaseModel]:
    if seam.fmt == "parquet":
        return list(read_parquet(path, seam.model))
    if seam.fmt == "jsonl":
        return list(read_jsonl(path, seam.model))
    if seam.fmt == "json":
        return [read_json(path, seam.model)]
    return list(read_csv(path, seam.model))


def check_tree(roots: dict[str, Path]) -> dict[str, int]:
    """Validate every seam file found under the given roots ({"data"|"runs"|"results": dir}).
    Returns {relative path: row count}. Raises on the first invalid file."""
    counts: dict[str, int] = {}
    for seam in SEAMS:
        root = roots.get(seam.root)
        if root is None:
            continue
        for path in sorted(Path(root).glob(seam.pattern)):
            try:
                rows = read_seam_file(path, seam)
            except Exception as e:
                raise ValueError(f"{seam.id} ({seam.producer}) {path}: {e}") from e
            counts[f"{seam.root}/{path.relative_to(root).as_posix()}"] = len(rows)
    return counts


app = typer.Typer(help="Seam contracts (S-1 to S-7).", no_args_is_help=True)


@app.command("check")
def check_cmd(
    data: Annotated[Path | None, typer.Option(help="Data root (S-1 to S-5).")] = None,
    runs: Annotated[Path | None, typer.Option(help="Runs directory (S-6).")] = None,
    results: Annotated[Path | None, typer.Option(help="Results directory (S-7).")] = None,
) -> None:
    """Validate every seam file found under the given directories."""
    roots = {k: v for k, v in {"data": data, "runs": runs, "results": results}.items() if v}
    if not roots:
        raise typer.BadParameter("pass at least one of --data, --runs, --results")
    counts = check_tree(roots)
    for rel, n in counts.items():
        typer.echo(f"ok  {n:6d}  {rel}")
    typer.echo(f"{len(counts)} seam files valid")
