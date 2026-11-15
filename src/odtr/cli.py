"""Single entry point for every command: `odtr <module> <command>`.

Every module in the `odtr` package (including subpackages such as `odtr.analysis`) that defines
a module-level `app = typer.Typer()` is registered automatically under its own name, with
underscores turned into hyphens (`odtr.analysis.scoring` -> `odtr scoring`). Adding a command
never requires editing this file.

Convention for stage modules: import heavy libraries (pyserini, faiss, openai, ...) inside the
command functions, not at module top level, so `odtr --help` and CI work without them.
Import errors are not swallowed: a module that fails to import breaks the CLI loudly.
"""

from __future__ import annotations

import importlib
import pkgutil

import typer

PACKAGE = "odtr"
_SELF = f"{PACKAGE}.cli"


def discover(package: str = PACKAGE) -> dict[str, typer.Typer]:
    """Map command-group name -> Typer app for every module in `package` that defines `app`."""
    pkg = importlib.import_module(package)
    groups: dict[str, typer.Typer] = {}
    sources: dict[str, str] = {}
    for info in sorted(pkgutil.walk_packages(pkg.__path__, prefix=f"{package}."), key=_name):
        if info.name == _SELF or info.ispkg:
            continue
        module = importlib.import_module(info.name)
        sub = getattr(module, "app", None)
        if not isinstance(sub, typer.Typer):
            continue
        name = info.name.rsplit(".", 1)[-1].replace("_", "-")
        if name in groups:
            raise RuntimeError(
                f"command group {name!r} defined by both {sources[name]} and {info.name}"
            )
        groups[name] = sub
        sources[name] = info.name
    return groups


def _name(info: pkgutil.ModuleInfo) -> str:
    return info.name


def build_app(package: str = PACKAGE) -> typer.Typer:
    root = typer.Typer(
        help="One Description, Two Readers: experiment harness.", no_args_is_help=True
    )
    for name, sub in discover(package).items():
        root.add_typer(sub, name=name)
    return root


app = build_app()
