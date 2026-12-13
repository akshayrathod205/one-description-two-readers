"""Hashing, data manifests, and the test-split freeze (PLAN.md §3, Rules 2 and 4).

- A data manifest (`MANIFEST.json`) records the SHA-256 of every file in a directory. It is
  written once and never overwritten: frozen artifacts such as the oracle pools are never
  rebuilt by code (Rule 2). `verify_manifest` fails on any changed, missing, or extra file.
- `configs/FROZEN.json` hashes the prompts, `configs/base.yaml`, `configs/models.yaml`, the
  view files (all nine views except those cut from FP4), and `src/odtr/selection.py`. Runs on locked splits refuse to start unless
  it exists and matches (Rule 4). Freezing is a human action (`make freeze`).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import typer

from odtr.config import REPO_ROOT, VIEW_IDS, data_path

MANIFEST_NAME = "MANIFEST.json"
FROZEN_PATH = REPO_ROOT / "configs" / "FROZEN.json"
# Rule 4 locks test; api_subset is drawn from test, so it is locked too.
LOCKED_SPLITS: frozenset[str] = frozenset({"test", "api_subset"})
# Repo-relative inputs to the freeze, besides the view files.
FROZEN_REPO_FILES: tuple[str, ...] = (
    "configs/base.yaml",
    "configs/models.yaml",
    "src/odtr/selection.py",
)
FROZEN_REPO_DIRS: tuple[str, ...] = ("prompts",)
# Views cut from FP4 (DEC-15, 2026-12-13: d_errfb's generation could not finish in the Delta
# queue). They have no view file, so the freeze neither needs nor hashes them.
CUT_VIEWS: frozenset[str] = frozenset({"d_errfb"})
FROZEN_VIEW_IDS: tuple[str, ...] = tuple(v for v in VIEW_IDS if v not in CUT_VIEWS)
# OS and tool clutter that must not change a directory's hash.
_IGNORED_NAMES = frozenset({".DS_Store", "__pycache__", ".ipynb_checkpoints"})
_CHUNK = 1 << 20


class ManifestError(RuntimeError):
    """A data manifest is missing or does not match the files on disk."""


class FreezeError(RuntimeError):
    """The freeze file is missing, incomplete, or does not match the current files."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        while chunk := f.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def hash_tree(root: Path, exclude: frozenset[str] = frozenset()) -> dict[str, str]:
    """SHA-256 of every file under `root`, keyed by POSIX path relative to `root`, sorted."""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"not a directory: {root}")
    hashes: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in _IGNORED_NAMES for part in rel.parts) or not p.is_file():
            continue
        key = rel.as_posix()
        if key in exclude:
            continue
        hashes[key] = sha256_file(p)
    return hashes


def combined_digest(hashes: dict[str, str]) -> str:
    """One SHA-256 over a {path: hash} mapping; independent of insertion order."""
    h = hashlib.sha256()
    for key in sorted(hashes):
        h.update(f"{key}\0{hashes[key]}\n".encode())
    return h.hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _diff(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    problems = [f"missing: {k}" for k in sorted(set(expected) - set(actual))]
    problems += [f"unexpected: {k}" for k in sorted(set(actual) - set(expected))]
    problems += [
        f"changed: {k}" for k in sorted(set(expected) & set(actual)) if expected[k] != actual[k]
    ]
    return problems


# --- Data manifests (Rule 2) -------------------------------------------------------------


def write_manifest(directory: Path) -> str:
    """Hash every file in `directory` into `directory/MANIFEST.json`; return the digest.

    Refuses if a manifest already exists: frozen artifacts are never rebuilt by code. To redo
    one before anything depends on it, a person deletes the manifest by hand.
    """
    directory = Path(directory)
    target = directory / MANIFEST_NAME
    if target.exists():
        raise ManifestError(f"{target} already exists; refusing to overwrite a frozen manifest")
    files = hash_tree(directory, exclude=frozenset({MANIFEST_NAME}))
    if not files:
        raise ManifestError(f"{directory} has no files to hash")
    digest = combined_digest(files)
    payload = {"algorithm": "sha256", "created_at": _now(), "digest": digest, "files": files}
    target.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return digest


def read_manifest(directory: Path) -> dict:
    target = Path(directory) / MANIFEST_NAME
    if not target.is_file():
        raise ManifestError(f"no manifest at {target}")
    return json.loads(target.read_text(encoding="utf-8"))


def verify_manifest(directory: Path) -> str:
    """Check every file in `directory` against its manifest; return the digest or raise."""
    manifest = read_manifest(directory)
    actual = hash_tree(Path(directory), exclude=frozenset({MANIFEST_NAME}))
    problems = _diff(manifest["files"], actual)
    if combined_digest(manifest["files"]) != manifest["digest"]:
        problems.append("manifest digest does not match its own file list")
    if problems:
        raise ManifestError(f"{directory} does not match {MANIFEST_NAME}: " + "; ".join(problems))
    return manifest["digest"]


# --- Freeze (Rule 4) ---------------------------------------------------------------------


def freeze_hashes(repo_root: Path, views_dir: Path) -> dict[str, str]:
    """Current hashes of every frozen input. Raises if any input is missing."""
    repo_root, views_dir = Path(repo_root), Path(views_dir)
    hashes: dict[str, str] = {}
    missing: list[str] = []
    for rel in FROZEN_REPO_FILES:
        p = repo_root / rel
        if p.is_file():
            hashes[rel] = sha256_file(p)
        else:
            missing.append(rel)
    for rel_dir in FROZEN_REPO_DIRS:
        d = repo_root / rel_dir
        if d.is_dir():
            hashes.update({f"{rel_dir}/{k}": v for k, v in hash_tree(d).items()})
        else:
            missing.append(f"{rel_dir}/")
    for view_id in FROZEN_VIEW_IDS:
        p = views_dir / f"{view_id}.parquet"
        if p.is_file():
            hashes[f"views/{view_id}.parquet"] = sha256_file(p)
        else:
            missing.append(f"views/{view_id}.parquet")
    if missing:
        raise FreezeError(f"cannot freeze; missing inputs: {missing}")
    return hashes


def write_freeze(repo_root: Path, views_dir: Path, frozen_path: Path) -> str:
    """Write the freeze file. Only `make freeze`, run by a person, should call this."""
    hashes = freeze_hashes(repo_root, views_dir)
    digest = combined_digest(hashes)
    payload = {"algorithm": "sha256", "created_at": _now(), "digest": digest, "files": hashes}
    Path(frozen_path).write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return digest


def verify_freeze(repo_root: Path, views_dir: Path, frozen_path: Path) -> str:
    """Check the freeze file against the current files; return its digest or raise."""
    frozen_path = Path(frozen_path)
    if not frozen_path.is_file():
        raise FreezeError(f"{frozen_path} does not exist; the harness is not frozen")
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    try:
        current = freeze_hashes(repo_root, views_dir)
    except FreezeError as e:
        raise FreezeError(f"frozen inputs are missing: {e}") from e
    problems = _diff(frozen["files"], current)
    if problems:
        raise FreezeError("frozen files changed since the freeze: " + "; ".join(problems))
    return frozen["digest"]


def assert_split_allowed(
    split: str,
    repo_root: Path = REPO_ROOT,
    views_dir: Path | None = None,
    frozen_path: Path = FROZEN_PATH,
) -> None:
    """Runner guard: locked splits run only on a matching freeze (Rule 4)."""
    if split not in LOCKED_SPLITS:
        return
    views_dir = data_path("views") if views_dir is None else views_dir
    verify_freeze(repo_root, views_dir, frozen_path)


# --- CLI ---------------------------------------------------------------------------------

app = typer.Typer(help="Data manifests and the freeze.", no_args_is_help=True)


@app.command("write")
def write_cmd(directory: Path) -> None:
    """Write MANIFEST.json for a directory (refuses if one exists)."""
    typer.echo(write_manifest(directory))


@app.command("verify")
def verify_cmd(directory: Path) -> None:
    """Verify a directory against its MANIFEST.json."""
    typer.echo(verify_manifest(directory))


@app.command("freeze")
def freeze_cmd() -> None:
    """Write configs/FROZEN.json. Human action only, after the all-member sign-off."""
    typer.echo(write_freeze(REPO_ROOT, data_path("views"), FROZEN_PATH))


@app.command("check-freeze")
def check_freeze_cmd() -> None:
    """Verify configs/FROZEN.json against the current files."""
    typer.echo(verify_freeze(REPO_ROOT, data_path("views"), FROZEN_PATH))
