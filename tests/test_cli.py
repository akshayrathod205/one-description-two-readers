"""CLI auto-registration: a new module's commands appear without editing cli.py."""

import sys
import textwrap

import pytest
from typer.testing import CliRunner

from odtr import cli

runner = CliRunner()


@pytest.fixture
def fake_package(tmp_path, monkeypatch):
    """A throwaway package standing in for `odtr`, so tests never touch the real tree."""
    pkg = tmp_path / "fakepkg"
    (pkg / "analysis").mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "analysis" / "__init__.py").write_text("")
    (pkg / "helpers.py").write_text("X = 1\n")  # no `app`: not registered
    (pkg / "new_stage.py").write_text(
        textwrap.dedent(
            """
            import typer
            app = typer.Typer()

            @app.command()
            def hello(name: str = "world"):
                typer.echo(f"hello {name}")

            @app.command()
            def bye():
                typer.echo("bye")
            """
        )
    )
    (pkg / "analysis" / "scoring.py").write_text(
        "import typer\napp = typer.Typer()\n\n@app.command()\ndef score():\n    typer.echo('ok')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "fakepkg"
    for mod in [m for m in sys.modules if m == "fakepkg" or m.startswith("fakepkg.")]:
        del sys.modules[mod]


def test_new_module_is_registered_without_editing_cli(fake_package):
    app = cli.build_app(fake_package)
    result = runner.invoke(app, ["new-stage", "hello", "--name", "odtr"])
    assert result.exit_code == 0, result.output
    assert "hello odtr" in result.output


def test_subpackage_modules_are_registered(fake_package):
    app = cli.build_app(fake_package)
    result = runner.invoke(app, ["scoring", "score"])
    assert result.exit_code == 0, result.output
    assert "ok" in result.output


def test_modules_without_app_are_skipped(fake_package):
    assert set(cli.discover(fake_package)) == {"new-stage", "scoring"}


def test_duplicate_group_names_raise(fake_package, tmp_path):
    (tmp_path / "fakepkg" / "scoring.py").write_text("import typer\napp = typer.Typer()\n")
    with pytest.raises(RuntimeError, match="scoring"):
        cli.discover(fake_package)


def test_real_cli_registers_shared_modules():
    groups = cli.discover()
    assert {"config", "manifest"} <= set(groups)
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0
    assert "manifest" in result.output


def test_real_cli_resolves_a_run_config(tmp_path):
    path = tmp_path / "run.yaml"
    path.write_text(
        "prompt_view: d0\npool_type: oracle\nselector: qwen3-1.7b\nsplit: dev\n", encoding="utf-8"
    )
    result = runner.invoke(cli.app, ["config", "resolve", str(path)])
    assert result.exit_code == 0, result.output
    assert '"condition_id": "oracle/d0"' in result.output


def test_real_cli_rejects_forbidden_override(tmp_path):
    path = tmp_path / "run.yaml"
    path.write_text(
        "prompt_view: d0\npool_type: oracle\nselector: q\nsplit: dev\nk: 5\n", encoding="utf-8"
    )
    result = runner.invoke(cli.app, ["config", "resolve", str(path)])
    assert result.exit_code != 0
