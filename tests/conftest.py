"""Shared pytest fixtures.

`fixture_data_root` builds a complete `$ODTR_DATA_ROOT` (S-1 to S-5) from the static fixtures in
`tests/fixtures/`, converting the JSONL copies of parquet seams back to parquet, and points
`ODTR_DATA_ROOT` at it. Each workstream can test against it without running upstream stages.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from odtr.contracts import (
    CacheRow,
    QueryRow,
    ToolEqRow,
    ToolRexRow,
    ToolRow,
    ViewRow,
    read_jsonl,
    write_parquet,
)

FIXTURES = Path(__file__).parent / "fixtures"
PROCESSED_MODELS = {
    "tools": ToolRow,
    "toolrex": ToolRexRow,
    "queries": QueryRow,
    "tooleq": ToolEqRow,
}


def build_data_root(root: Path) -> Path:
    for name, model in PROCESSED_MODELS.items():
        rows = read_jsonl(FIXTURES / "processed" / f"{name}.jsonl", model)
        write_parquet(root / "processed" / f"{name}.parquet", rows)
    for path in sorted((FIXTURES / "views").glob("*.jsonl")):
        write_parquet(root / "views" / f"{path.stem}.parquet", read_jsonl(path, ViewRow))
    for path in sorted((FIXTURES / "cache").glob("*/*.jsonl")):
        out = root / "cache" / path.parent.name / f"{path.stem}.parquet"
        write_parquet(out, read_jsonl(path, CacheRow))
    shutil.copytree(FIXTURES / "splits", root / "splits")
    shutil.copytree(FIXTURES / "pools", root / "pools")
    return root


@pytest.fixture
def fixture_data_root(tmp_path, monkeypatch) -> Path:
    root = build_data_root(tmp_path / "data")
    monkeypatch.setenv("ODTR_DATA_ROOT", str(root))
    return root


@pytest.fixture
def fixture_runs_dir() -> Path:
    """Static S-6 run logs (read-only; copy before modifying)."""
    return FIXTURES / "runs"
