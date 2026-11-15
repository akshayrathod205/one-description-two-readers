"""End-to-end fixture pipeline and the runner invariants the real runner must keep."""

import json
import shutil

import pytest
from conftest import FIXTURES
from fixtures.pipeline import check, run_pipeline

from odtr.contracts import RunManifest, RunRecord, RunSummary, read_json, read_jsonl
from odtr.manifest import FreezeError, ManifestError
from odtr.selection import MOCK_ERROR_QUERY_IDS, run

ORACLE_D0 = FIXTURES / "run_configs" / "oracle_d0.yaml"


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    return run_pipeline(tmp_path_factory.mktemp("pipeline"))


def test_pipeline_outputs_satisfy_every_contract(pipeline):
    assert "seam files valid" in check(pipeline)


def test_every_run_completes_with_one_record_per_query(pipeline):
    dev = sum(1 for _ in (pipeline["data"] / "splits" / "dev.jsonl").open())
    run_dirs = sorted(p for p in pipeline["runs"].iterdir() if p.is_dir())
    assert len(run_dirs) == len(list((FIXTURES / "run_configs").glob("*.yaml")))
    for d in run_dirs:
        assert read_json(d / "manifest.json", RunManifest).status == "complete"
        records = read_jsonl(d / "records.jsonl", RunRecord)
        assert len(records) == dev
        assert len({r.query_id for r in records}) == dev


def test_mock_error_becomes_a_failure_record(pipeline):
    for d in sorted(p for p in pipeline["runs"].iterdir() if p.is_dir()):
        records = {r.query_id: r for r in read_jsonl(d / "records.jsonl", RunRecord)}
        for qid in MOCK_ERROR_QUERY_IDS:
            r = records[qid]  # never skipped
            assert r.error is not None and r.error.type == "MockSelectorError"
            assert r.correct is False and r.raw_output is None
        summary = read_json(d / "summary.json", RunSummary)
        assert summary.n_failures == len(MOCK_ERROR_QUERY_IDS)
        assert summary.n_records == len(records)


def test_scores_count_failures_as_incorrect(pipeline):
    import csv

    rows = list(csv.DictReader((pipeline["results"] / "scores.csv").open()))
    failure_rates = [float(r["value"]) for r in rows if r["metric"] == "failure_rate"]
    assert failure_rates and all(v > 0 for v in failure_rates)
    for r in rows:
        assert int(r["n"]) == 6  # error records stay in the denominator


@pytest.fixture
def data_root_copy(pipeline, tmp_path, monkeypatch):
    root = tmp_path / "data"
    shutil.copytree(pipeline["data"], root)
    monkeypatch.setenv("ODTR_DATA_ROOT", str(root))
    return root


def test_resume_after_kill_has_no_duplicates(data_root_copy, tmp_path):
    runs = tmp_path / "runs"
    run_dir = run(ORACLE_D0, runs, limit=2)  # "killed" after two calls
    manifest = read_json(run_dir / "manifest.json", RunManifest)
    assert manifest.status == "running"
    assert not (run_dir / "summary.json").exists()
    assert len(read_jsonl(run_dir / "records.jsonl", RunRecord)) == 2

    run(ORACLE_D0, runs)  # restart
    records = read_jsonl(run_dir / "records.jsonl", RunRecord)
    assert len(records) == manifest.n_expected
    assert len({r.query_id for r in records}) == len(records)
    assert read_json(run_dir / "manifest.json", RunManifest).status == "complete"

    run(ORACLE_D0, runs)  # a complete run is a no-op, failures are not retried
    assert len(read_jsonl(run_dir / "records.jsonl", RunRecord)) == len(records)


def test_resume_refuses_changed_config(data_root_copy, tmp_path):
    runs = tmp_path / "runs"
    run_dir = run(ORACLE_D0, runs, limit=1)
    m = json.loads((run_dir / "manifest.json").read_text())
    m["config_hash"] = "something-else"
    (run_dir / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(RuntimeError, match="config hash"):
        run(ORACLE_D0, runs)


def test_tampered_oracle_pool_refuses_to_run(data_root_copy, tmp_path):
    pool = data_root_copy / "pools" / "oracle" / "dev.jsonl"
    lines = pool.read_text().splitlines()
    pool.write_text("\n".join(reversed(lines)) + "\n")
    with pytest.raises(ManifestError, match="changed: dev.jsonl"):
        run(ORACLE_D0, tmp_path / "runs")


@pytest.mark.parametrize("split", ["test", "api_subset"])
def test_locked_split_refused_before_freeze(data_root_copy, tmp_path, split):
    cfg = tmp_path / "run.yaml"
    cfg.write_text(f"prompt_view: d0\npool_type: oracle\nselector: mock\nsplit: {split}\n")
    with pytest.raises(FreezeError):
        run(cfg, tmp_path / "runs")


def test_forbidden_override_refused(data_root_copy, tmp_path):
    from odtr.config import ConfigError

    cfg = tmp_path / "run.yaml"
    cfg.write_text(ORACLE_D0.read_text() + "k: 5\n")
    with pytest.raises(ConfigError, match="Rule 1"):
        run(cfg, tmp_path / "runs")


def test_oracle_pools_cannot_be_rebuilt(data_root_copy):
    from typer.testing import CliRunner

    from odtr.cli import app

    result = CliRunner().invoke(app, ["pools", "build"])
    assert result.exit_code != 0
    assert "Rule 2" in str(result.exception)
