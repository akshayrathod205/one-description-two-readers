"""Regenerate the static seam fixtures (S-2 to S-7) from the S-1 fixtures by running the stub
pipeline. Integration owner only: after a stage is replaced by real code, its static fixture is
maintained by hand (or by its owner), not regenerated.

Parquet seams are stored as JSONL so they stay reviewable; `tests/conftest.py` converts them
back to parquet in a temporary data root. Machine-specific fields in run logs are replaced
with fixed values.

Usage: uv run python tests/fixtures/regenerate.py
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from pipeline import FIXTURES, invoke, run_pipeline

from odtr.contracts import (
    CacheRow,
    RunManifest,
    RunRecord,
    ViewRow,
    read_json,
    read_jsonl,
    read_parquet,
    write_json,
    write_jsonl,
)

# Static fixtures keep two index views; the stub pipeline itself builds all eight.
KEEP_INDEX_VIEWS = ("d0", "dfull")
GENERATED = ("splits", "views", "cache", "pools", "runs", "results")


def _parquet_dir_to_jsonl(src: Path, dst: Path, model: type, keep: tuple[str, ...] | None) -> None:
    for path in sorted(src.glob("*.parquet")):
        if keep is None or path.stem in keep:
            write_jsonl(dst / f"{path.stem}.jsonl", read_parquet(path, model))


def _sanitize_runs(runs: Path) -> None:
    for run_dir in sorted(p for p in runs.iterdir() if p.is_dir()):
        m = read_json(run_dir / "manifest.json", RunManifest)
        write_json(
            run_dir / "manifest.json",
            m.model_copy(
                update={
                    "owner": "fixture",
                    "git_commit": "fixture",
                    "git_dirty": False,
                    "hardware": {"cpu": "fixture"},
                }
            ),
        )
        records = read_jsonl(run_dir / "records.jsonl", RunRecord)
        write_jsonl(
            run_dir / "records.jsonl",
            [r.model_copy(update={"git_commit": "fixture"}) for r in records],
        )


def main() -> None:
    for name in GENERATED:
        shutil.rmtree(FIXTURES / name, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        paths = run_pipeline(Path(tmp))
        data = paths["data"]
        shutil.copytree(data / "splits", FIXTURES / "splits")
        _parquet_dir_to_jsonl(data / "views", FIXTURES / "views", ViewRow, None)
        for retriever_dir in sorted((data / "cache").iterdir()):
            dst = FIXTURES / "cache" / retriever_dir.name
            _parquet_dir_to_jsonl(retriever_dir, dst, CacheRow, KEEP_INDEX_VIEWS)
        shutil.copytree(data / "pools" / "oracle", FIXTURES / "pools" / "oracle")
        for retriever_dir in sorted((data / "pools" / "retrieved").iterdir()):
            for view in KEEP_INDEX_VIEWS:
                dst = FIXTURES / "pools" / "retrieved" / retriever_dir.name / view
                shutil.copytree(retriever_dir / view, dst)
        shutil.copytree(paths["runs"], FIXTURES / "runs")
        _sanitize_runs(FIXTURES / "runs")
        runs, results = FIXTURES / "runs", FIXTURES / "results"
        invoke(["report", "analyze", "--runs", runs, "--out", results], data)
    print(f"static fixtures regenerated under {FIXTURES}")


if __name__ == "__main__":
    main()
