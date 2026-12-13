"""Rule 2 (data manifests) and Rule 4 (freeze and test-split lock)."""

import json
from pathlib import Path

import pytest

from odtr.config import VIEW_IDS
from odtr.manifest import (
    CUT_VIEWS,
    FreezeError,
    ManifestError,
    assert_split_allowed,
    combined_digest,
    hash_tree,
    read_manifest,
    sha256_file,
    verify_freeze,
    verify_manifest,
    write_freeze,
    write_manifest,
)


@pytest.fixture
def pool_dir(tmp_path) -> Path:
    d = tmp_path / "pools" / "oracle"
    d.mkdir(parents=True)
    (d / "dev.jsonl").write_text('{"query_id": "q1"}\n', encoding="utf-8")
    (d / "test.jsonl").write_text('{"query_id": "q2"}\n', encoding="utf-8")
    return d


def test_sha256_known_value(tmp_path):
    p = tmp_path / "f.txt"
    p.write_bytes(b"abc")
    assert sha256_file(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_hash_tree_ignores_os_clutter_and_order(pool_dir):
    before = hash_tree(pool_dir)
    (pool_dir / ".DS_Store").write_bytes(b"junk")
    assert hash_tree(pool_dir) == before
    assert combined_digest(before) == combined_digest(dict(reversed(before.items())))


def test_manifest_round_trip(pool_dir):
    digest = write_manifest(pool_dir)
    assert verify_manifest(pool_dir) == digest
    assert set(read_manifest(pool_dir)["files"]) == {"dev.jsonl", "test.jsonl"}


def test_tampered_file_fails_verification(pool_dir):
    write_manifest(pool_dir)
    (pool_dir / "dev.jsonl").write_text('{"query_id": "q9"}\n', encoding="utf-8")
    with pytest.raises(ManifestError, match="changed: dev.jsonl"):
        verify_manifest(pool_dir)


def test_missing_and_extra_files_fail_verification(pool_dir):
    write_manifest(pool_dir)
    (pool_dir / "test.jsonl").unlink()
    (pool_dir / "extra.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ManifestError) as e:
        verify_manifest(pool_dir)
    assert "missing: test.jsonl" in str(e.value)
    assert "unexpected: extra.jsonl" in str(e.value)


def test_manifest_is_never_overwritten(pool_dir):
    write_manifest(pool_dir)
    with pytest.raises(ManifestError, match="refusing to overwrite"):
        write_manifest(pool_dir)


def test_missing_manifest_fails(pool_dir):
    with pytest.raises(ManifestError, match="no manifest"):
        verify_manifest(pool_dir)


# --- Freeze ------------------------------------------------------------------------------


@pytest.fixture
def frozen_inputs(tmp_path):
    repo, views = tmp_path / "repo", tmp_path / "data" / "views"
    (repo / "configs").mkdir(parents=True)
    (repo / "prompts").mkdir()
    (repo / "src" / "odtr").mkdir(parents=True)
    views.mkdir(parents=True)
    (repo / "configs" / "base.yaml").write_text("k: 10\n")
    (repo / "configs" / "models.yaml").write_text("selectors: {}\n")
    (repo / "prompts" / "selector_system.txt").write_text("Pick one tool.\n")
    (repo / "src" / "odtr" / "selection.py").write_text("# parser\n")
    for v in VIEW_IDS:
        if v not in CUT_VIEWS:
            (views / f"{v}.parquet").write_bytes(v.encode())
    return repo, views, repo / "configs" / "FROZEN.json"


def test_freeze_round_trip(frozen_inputs):
    repo, views, frozen = frozen_inputs
    digest = write_freeze(repo, views, frozen)
    assert verify_freeze(repo, views, frozen) == digest


def test_freeze_skips_cut_views(frozen_inputs):
    # DEC-15: d_errfb was cut from FP4 and has no view file; the freeze neither needs nor hashes it.
    repo, views, frozen = frozen_inputs
    assert "d_errfb" in CUT_VIEWS
    write_freeze(repo, views, frozen)
    files = json.loads(frozen.read_text())["files"]
    assert "views/d_errfb.parquet" not in files
    assert {f"views/{v}.parquet" for v in VIEW_IDS if v not in CUT_VIEWS} <= set(files)


def test_freeze_still_needs_every_kept_view(frozen_inputs):
    repo, views, frozen = frozen_inputs
    (views / "dcon.parquet").unlink()
    with pytest.raises(FreezeError, match="views/dcon.parquet"):
        write_freeze(repo, views, frozen)


@pytest.mark.parametrize(
    "rel",
    [
        "configs/base.yaml",
        "configs/models.yaml",
        "prompts/selector_system.txt",
        "src/odtr/selection.py",
    ],
)
def test_changed_repo_file_breaks_freeze(frozen_inputs, rel):
    repo, views, frozen = frozen_inputs
    write_freeze(repo, views, frozen)
    (repo / rel).write_text("edited after freeze\n")
    with pytest.raises(FreezeError, match=f"changed: {rel}"):
        verify_freeze(repo, views, frozen)


def test_changed_view_breaks_freeze(frozen_inputs):
    repo, views, frozen = frozen_inputs
    write_freeze(repo, views, frozen)
    (views / "dcon.parquet").write_bytes(b"regenerated")
    with pytest.raises(FreezeError, match="changed: views/dcon.parquet"):
        verify_freeze(repo, views, frozen)


def test_new_prompt_file_breaks_freeze(frozen_inputs):
    repo, views, frozen = frozen_inputs
    write_freeze(repo, views, frozen)
    (repo / "prompts" / "new.txt").write_text("x")
    with pytest.raises(FreezeError, match="unexpected: prompts/new.txt"):
        verify_freeze(repo, views, frozen)


@pytest.mark.parametrize("split", ["test", "api_subset"])
def test_locked_split_refused_without_freeze(frozen_inputs, split):
    repo, views, frozen = frozen_inputs
    with pytest.raises(FreezeError, match="not frozen"):
        assert_split_allowed(split, repo_root=repo, views_dir=views, frozen_path=frozen)


def test_locked_split_allowed_on_matching_freeze(frozen_inputs):
    repo, views, frozen = frozen_inputs
    write_freeze(repo, views, frozen)
    assert_split_allowed("test", repo_root=repo, views_dir=views, frozen_path=frozen)
    (repo / "configs" / "base.yaml").write_text("k: 20\n")
    with pytest.raises(FreezeError):
        assert_split_allowed("test", repo_root=repo, views_dir=views, frozen_path=frozen)


def test_dev_split_never_needs_freeze(tmp_path):
    assert_split_allowed("dev", repo_root=tmp_path, views_dir=tmp_path, frozen_path=tmp_path / "x")
