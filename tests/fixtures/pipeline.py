"""The whole pipeline on fixtures, CPU only, no network:
data -> views -> retrieval -> pools -> mock selector -> scoring -> contract check.

One implementation, used by `make pipeline-fixtures`, tests/test_pipeline.py, and
tests/fixtures/regenerate.py. Every step goes through the `odtr` CLI.

Usage: uv run python tests/fixtures/pipeline.py [WORK_DIR]   (default: a temporary directory)
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

from typer.testing import CliRunner

from odtr.cli import app

FIXTURES = Path(__file__).resolve().parent
RUN_CONFIGS = FIXTURES / "run_configs"
# Fixture split sizes: 3 single-tool queries per category -> 2 dev + 1 test (+1 api_subset), and
# 1 pilot query drawn from dev.
SPLIT_SIZES = [
    "--dev-per-category",
    "2",
    "--test-per-category",
    "1",
    "--api-per-category",
    "1",
    "--pilot-per-category",
    "1",
]


def invoke(args: list[str], data_root: Path) -> str:
    result = CliRunner().invoke(app, [str(a) for a in args], env={"ODTR_DATA_ROOT": str(data_root)})
    if result.exit_code != 0:
        raise RuntimeError(f"`odtr {' '.join(map(str, args))}` failed:\n{result.output}") from (
            result.exception
        )
    return result.output


def run_pipeline(work: Path) -> dict[str, Path]:
    work = Path(work)
    paths = {"data": work / "data", "runs": work / "runs", "results": work / "results"}
    data = paths["data"]
    invoke(["data", "build", "--source", FIXTURES / "processed", *SPLIT_SIZES], data)
    invoke(["views", "build"], data)
    invoke(["retrieval", "build"], data)
    invoke(["pools", "build"], data)
    for cfg in sorted(RUN_CONFIGS.glob("*.yaml")):
        invoke(["selection", "run", cfg, "--runs-dir", paths["runs"]], data)
    invoke(["report", "analyze", "--runs", paths["runs"], "--out", paths["results"]], data)
    return paths


def check(paths: dict[str, Path]) -> str:
    args = ["contracts", "check"]
    for key in ("data", "runs", "results"):
        args += [f"--{key}", paths[key]]
    return invoke(args, paths["data"])


def main() -> None:
    start = time.perf_counter()
    if len(sys.argv) > 1:
        paths = run_pipeline(Path(sys.argv[1]))
        out = check(paths)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            paths = run_pipeline(Path(tmp))
            out = check(paths)
    print(out.strip().splitlines()[-1])
    print(f"fixture pipeline OK in {time.perf_counter() - start:.1f}s")


if __name__ == "__main__":
    main()
