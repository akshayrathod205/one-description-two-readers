"""Config loading and the run-config whitelist (PLAN.md §3, Rules 1 and 6).

Every run inherits `configs/base.yaml`. A run config is a YAML mapping that may set only the
keys in `RUN_KEYS`; anything else is rejected. The resolved config (base + run) is hashed into
`config_hash`, which every run record carries.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Literal

import typer
import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_CONFIG_PATH = REPO_ROOT / "configs" / "base.yaml"
MODELS_CONFIG_PATH = REPO_ROOT / "configs" / "models.yaml"

# PLAN.md §2: the nine description views.
VIEW_IDS: tuple[str, ...] = (
    "d0",
    "d0_func",
    "d0_tags",
    "d0_whenlim",
    "d0_queries",
    "dfull",
    "dcon",
    "d_errfb",
    "d0_pad",
)
# PLAN.md §2 (RQ3): the 2x3 grid. Retrieved runs with index_view != prompt_view must fall in it.
SPLIT_INDEX_VIEWS: tuple[str, ...] = ("d0", "dfull")
SPLIT_PROMPT_VIEWS: tuple[str, ...] = ("d0", "dfull", "dcon")

# Rule 1: the only keys a run config may set.
RUN_KEYS: frozenset[str] = frozenset(
    {"index_view", "prompt_view", "retriever", "pool_type", "selector", "split"}
)

# Rule 6: model pins.
MODEL_GROUPS: tuple[str, ...] = ("selectors", "api", "embedders", "generator")
_REQUIRED_MODEL_FIELDS = ("model_id", "backend", "backend_version", "precision")
_UNPINNED = frozenset({"main", "master", "latest", "head", ""})
_HF_COMMIT = re.compile(r"^[0-9a-f]{40}$")

ViewId = Literal[
    "d0", "d0_func", "d0_tags", "d0_whenlim", "d0_queries", "dfull", "dcon", "d_errfb", "d0_pad"
]


class ConfigError(ValueError):
    """A config file is malformed or violates Rule 1 or Rule 6."""


class RunConfig(BaseModel):
    """The six keys a run may vary (Rule 1). Oracle runs have no retriever and no index view:
    the oracle pool is fixed, built once from the `d0` ranking (PLAN.md Phase 5)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    index_view: ViewId | None = None
    prompt_view: ViewId
    retriever: str | None = None
    pool_type: Literal["retrieved", "oracle"]
    selector: str
    split: Literal["dev", "test", "api_subset", "pilot"]

    @model_validator(mode="after")
    def _check_consistency(self) -> RunConfig:
        if self.pool_type == "oracle":
            if self.retriever is not None or self.index_view is not None:
                raise ValueError("oracle runs must not set retriever or index_view")
        else:
            if not self.retriever or self.index_view is None:
                raise ValueError("retrieved runs must set both retriever and index_view")
            if self.index_view != self.prompt_view and not (
                self.index_view in SPLIT_INDEX_VIEWS and self.prompt_view in SPLIT_PROMPT_VIEWS
            ):
                raise ValueError(
                    f"split condition index={self.index_view}, prompt={self.prompt_view} "
                    f"is outside the 2x3 grid {SPLIT_INDEX_VIEWS} x {SPLIT_PROMPT_VIEWS}"
                )
        if not self.selector.strip():
            raise ValueError("selector must be non-empty")
        return self

    @property
    def condition_id(self) -> str:
        return make_condition_id(self.pool_type, self.index_view, self.prompt_view, self.retriever)


def make_condition_id(
    pool_type: str, index_view: str | None, prompt_view: str, retriever: str | None
) -> str:
    """Readable condition label: `unified/dfull/bm25`, `oracle/d0_pad`, `split/d0+dcon/bm25`."""
    if pool_type == "oracle":
        return f"oracle/{prompt_view}"
    if index_view == prompt_view:
        return f"unified/{prompt_view}/{retriever}"
    return f"split/{index_view}+{prompt_view}/{retriever}"


class ResolvedConfig(BaseModel):
    """Base config plus one run config."""

    model_config = ConfigDict(frozen=True)

    base: dict[str, Any]
    run: RunConfig

    @property
    def condition_id(self) -> str:
        return self.run.condition_id

    @property
    def config_hash(self) -> str:
        payload = {"base": self.base, "run": self.run.model_dump(mode="json")}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_yaml_mapping(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ConfigError(f"config file not found: {path}") from e
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a YAML mapping")
    return data


def load_base(path: Path = BASE_CONFIG_PATH) -> dict[str, Any]:
    return _read_yaml_mapping(path)


def parse_run_config(overrides: dict[str, Any]) -> RunConfig:
    """Validate a run config mapping. Rejects any key outside the Rule 1 whitelist."""
    forbidden = sorted(set(overrides) - RUN_KEYS)
    if forbidden:
        raise ConfigError(
            f"run config may set only {sorted(RUN_KEYS)} (Rule 1); forbidden keys: {forbidden}"
        )
    try:
        return RunConfig(**overrides)
    except ValidationError as e:
        raise ConfigError(f"invalid run config: {e}") from e


def resolve(overrides: dict[str, Any], base_path: Path = BASE_CONFIG_PATH) -> ResolvedConfig:
    return ResolvedConfig(base=load_base(base_path), run=parse_run_config(overrides))


def load_run_config(path: Path, base_path: Path = BASE_CONFIG_PATH) -> ResolvedConfig:
    return resolve(_read_yaml_mapping(path), base_path=base_path)


def load_models(path: Path = MODELS_CONFIG_PATH) -> dict[str, dict[str, dict[str, Any]]]:
    """Load `configs/models.yaml` and check every entry is pinned (Rule 6)."""
    data = _read_yaml_mapping(path)
    unknown = sorted(set(data) - set(MODEL_GROUPS))
    if unknown:
        raise ConfigError(f"unknown model groups {unknown}; expected {list(MODEL_GROUPS)}")
    models: dict[str, dict[str, dict[str, Any]]] = {}
    for group in MODEL_GROUPS:
        entries = data.get(group) or {}
        if not isinstance(entries, dict):
            raise ConfigError(f"models.yaml: `{group}` must be a mapping")
        for name, entry in entries.items():
            _check_model_entry(f"{group}.{name}", entry)
        models[group] = entries
    return models


def _check_model_entry(where: str, entry: Any) -> None:
    if not isinstance(entry, dict):
        raise ConfigError(f"models.yaml: {where} must be a mapping")
    missing = [f for f in _REQUIRED_MODEL_FIELDS if not str(entry.get(f, "")).strip()]
    if missing:
        raise ConfigError(f"models.yaml: {where} is missing {missing}")
    revision, snapshot = entry.get("revision"), entry.get("snapshot")
    if (revision is None) == (snapshot is None):
        raise ConfigError(f"models.yaml: {where} needs exactly one of `revision` or `snapshot`")
    if revision is not None and not _HF_COMMIT.match(str(revision)):
        raise ConfigError(f"models.yaml: {where} revision must be a 40-character commit hash")
    if snapshot is not None:
        s = str(snapshot).strip().lower()
        if s in _UNPINNED or s.endswith((":latest", "-latest")):
            raise ConfigError(f"models.yaml: {where} snapshot {snapshot!r} is not pinned")
    for field, value in entry.items():
        if str(value).strip().lower() in {"main", "latest"}:
            raise ConfigError(f"models.yaml: {where}.{field} is {value!r}; pin it (Rule 6)")


def data_root() -> Path:
    """`$ODTR_DATA_ROOT`. Each member points it at a local directory (TEAM.md §5)."""
    value = os.environ.get("ODTR_DATA_ROOT")
    if not value:
        raise ConfigError("ODTR_DATA_ROOT is not set; see .env.example")
    return Path(value).expanduser()


def data_path(name: str, base: dict[str, Any] | None = None) -> Path:
    """Absolute path of a `data_paths` entry in base.yaml, e.g. `data_path("views")`."""
    base = load_base() if base is None else base
    paths = base.get("data_paths") or {}
    if name not in paths:
        raise ConfigError(f"unknown data path {name!r}; known: {sorted(paths)}")
    return data_root() / paths[name]


app = typer.Typer(help="Inspect configs.", no_args_is_help=True)


@app.command("resolve")
def resolve_cmd(run_config: Path) -> None:
    """Validate a run config against the Rule 1 whitelist and print the resolved config."""
    cfg = load_run_config(run_config)
    out = {
        "condition_id": cfg.condition_id,
        "config_hash": cfg.config_hash,
        "run": cfg.run.model_dump(mode="json"),
        "base": cfg.base,
    }
    typer.echo(json.dumps(out, indent=2, sort_keys=True))


@app.command("check-models")
def check_models_cmd() -> None:
    """Check that every entry in configs/models.yaml is pinned (Rule 6)."""
    models = load_models()
    n = sum(len(v) for v in models.values())
    typer.echo(f"models.yaml OK: {n} pinned entries")
