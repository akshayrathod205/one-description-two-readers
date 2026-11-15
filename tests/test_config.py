"""Rule 1 (run-config whitelist) and Rule 6 (model pins)."""

from pathlib import Path

import pytest
import yaml

from odtr import config
from odtr.config import ConfigError, load_models, load_run_config, parse_run_config, resolve

UNIFIED = {
    "index_view": "dfull",
    "prompt_view": "dfull",
    "retriever": "bm25",
    "pool_type": "retrieved",
    "selector": "qwen3-1.7b",
    "split": "dev",
}
ORACLE = {"prompt_view": "d0_pad", "pool_type": "oracle", "selector": "qwen3-8b", "split": "dev"}


def write_yaml(path: Path, data) -> Path:
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_base_config_loads_with_fixed_settings():
    base = config.load_base()
    assert base["k"] == 10
    assert base["selection"]["temperature"] == 0
    assert isinstance(base["global_seed"], int)


def test_valid_run_configs_resolve():
    assert resolve(UNIFIED).condition_id == "unified/dfull/bm25"
    assert resolve(ORACLE).condition_id == "oracle/d0_pad"
    split = {**UNIFIED, "index_view": "d0", "prompt_view": "dcon"}
    assert resolve(split).condition_id == "split/d0+dcon/bm25"


@pytest.mark.parametrize("key", ["k", "temperature", "global_seed", "selection", "max_tokens"])
def test_forbidden_override_raises(key):
    with pytest.raises(ConfigError, match="Rule 1"):
        parse_run_config({**UNIFIED, key: 1})


def test_forbidden_override_in_file_raises(tmp_path):
    path = write_yaml(tmp_path / "run.yaml", {**UNIFIED, "selection": {"temperature": 0.7}})
    with pytest.raises(ConfigError, match="Rule 1"):
        load_run_config(path)


@pytest.mark.parametrize(
    "bad",
    [
        {**UNIFIED, "prompt_view": "d9"},  # unknown view
        {**UNIFIED, "split": "train"},  # unknown split
        {**UNIFIED, "retriever": None},  # retrieved pool without retriever
        {**ORACLE, "retriever": "bm25"},  # oracle pool with retriever
        {**ORACLE, "index_view": "d0"},  # oracle pool with index view
        {**UNIFIED, "index_view": "d0_tags", "prompt_view": "dcon"},  # outside the 2x3 grid
        {k: v for k, v in UNIFIED.items() if k != "selector"},  # missing selector
    ],
)
def test_invalid_run_config_raises(bad):
    with pytest.raises(ConfigError):
        parse_run_config(bad)


def test_config_hash_is_stable_and_sensitive():
    assert resolve(UNIFIED).config_hash == resolve(dict(UNIFIED)).config_hash
    assert resolve(UNIFIED).config_hash != resolve({**UNIFIED, "split": "test"}).config_hash


def test_config_hash_changes_with_base(tmp_path):
    base = config.load_base()
    alt = write_yaml(tmp_path / "base.yaml", {**base, "global_seed": base["global_seed"] + 1})
    assert resolve(UNIFIED, base_path=alt).config_hash != resolve(UNIFIED).config_hash


def test_data_root_requires_env(monkeypatch, tmp_path):
    monkeypatch.delenv("ODTR_DATA_ROOT", raising=False)
    with pytest.raises(ConfigError, match="ODTR_DATA_ROOT"):
        config.data_root()
    monkeypatch.setenv("ODTR_DATA_ROOT", str(tmp_path))
    assert config.data_path("views") == tmp_path / "views"


# --- Rule 6 ------------------------------------------------------------------------------

PINNED = {
    "model_id": "org/model",
    "revision": "0123456789abcdef0123456789abcdef01234567",
    "backend": "vllm",
    "backend_version": "0.0.0",
    "precision": "bf16",
}


def test_repo_models_yaml_is_valid():
    load_models()


def test_pinned_entry_accepted(tmp_path):
    path = write_yaml(tmp_path / "m.yaml", {"selectors": {"x": PINNED}})
    assert load_models(path)["selectors"]["x"]["revision"] == PINNED["revision"]


@pytest.mark.parametrize(
    "entry",
    [
        {**PINNED, "revision": "main"},
        {**PINNED, "revision": "abc123"},  # not a full commit hash
        {k: v for k, v in PINNED.items() if k != "revision"},  # no revision or snapshot
        {**PINNED, "snapshot": "model-2026-01-01"},  # both revision and snapshot
        {**{k: v for k, v in PINNED.items() if k != "revision"}, "snapshot": "latest"},
        {**{k: v for k, v in PINNED.items() if k != "revision"}, "snapshot": "gpt-x-latest"},
        {k: v for k, v in PINNED.items() if k != "precision"},
    ],
)
def test_unpinned_entry_rejected(tmp_path, entry):
    path = write_yaml(tmp_path / "m.yaml", {"selectors": {"x": entry}})
    with pytest.raises(ConfigError):
        load_models(path)


def test_unknown_model_group_rejected(tmp_path):
    path = write_yaml(tmp_path / "m.yaml", {"rerankers": {}})
    with pytest.raises(ConfigError, match="unknown model groups"):
        load_models(path)
