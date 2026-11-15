# WS-0 — Bootstrap (integration owner, before the team joins)

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

Set up the repository so that, on the day the team joins, every member can clone it, run the whole pipeline on fixtures, and start replacing one stub with real code without touching anyone else's files. Nothing in this workstream uses real data or GPUs.

**Files you own**: `docs/status/WS-0.md` and everything listed as shared infrastructure in `TEAM.md` §2. After onboarding, the stage modules pass to their workstream owners; the shared infrastructure stays with you.

## Part 1 — The skeleton (done: the starter repo)

Already in the repo, nothing to build:
- `pyproject.toml`: Python 3.12, a small core (pydantic, pyyaml, typer), plus pytest and ruff for development. Libraries are added only when a phase needs them (`PLAN.md` §6, Phase 0).
- `uv.lock` (created by `make setup`; commit it), `.gitignore`, `Makefile` (`setup`, `test`, `lint`, `format`).
- `.github/workflows/ci.yml`: install, ruff, pytest. `tests/test_smoke.py` so CI has a test to run.
- `CLAUDE.md`, `.claude/settings.json` (blocks git writes and `gh`).
- `README.md`, `.github/pull_request_template.md`, `.github/CODEOWNERS` (handles commented out).
- `docs/decisions.md` (DEC-1 to DEC-11, open), `docs/status/WS-0.md` … `WS-D.md`.

Your checks: `make setup test lint` pass locally; the first push gives a green CI run; Claude Code refuses when asked to commit.

## Part 2 — Shared code, contracts, and stubs (Claude Code)

Do these in order. Stop for review after step 3 and again after step 5.

1. **Configs.** `configs/base.yaml`: `k: 10`, `global_seed`, `temperature: 0`, `max_tokens` (selection; small, e.g. 64, confirm in DEC-9), card template path, system prompt path, data paths relative to `$ODTR_DATA_ROOT`, and empty `views` and `retrieval` sections. `configs/models.yaml` as an empty skeleton.
2. **`config.py` and `manifest.py`.** `config.py` loads `base.yaml`, applies a run config, and rejects any override outside the Rule 1 whitelist. `manifest.py` computes SHA-256 over files and directories, writes and verifies `MANIFEST.json`, and builds and verifies `configs/FROZEN.json`. Tests: a forbidden override raises; a tampered file fails verification.
3. **`cli.py`.** A typer entry point that registers every stage module's command group (`app = typer.Typer()` in each module), so adding a command never requires editing `cli.py`. Add `[project.scripts] odtr = "odtr.cli:app"` to `pyproject.toml`. Test that a new command appears without editing `cli.py`.
4. **`contracts.py` and fixtures.** Draft schemas for every seam S-1 to S-7 in `TEAM.md` §1, including the full run record from `PLAN.md` Phase 7, each marked with its producer. One fixture per seam in `tests/fixtures/`: about 20 tools across three categories, 10 queries, toy Tool-REX fields, toy ToolEQ labels, and enough fake records for analysis.
5. **Stubs and the fixture pipeline.** One stub per stage module (`data.py`, `views.py`, `retrieval.py`, `pools.py`, `selection.py`, `analysis/`) that reads its fixture inputs and writes outputs that validate against the contract; the selection stub uses a deterministic mock selector. Add `Makefile` targets `pipeline-fixtures`, `freeze`, and one per stage (`data`, `views`, `retrieve`, `pools`, `run`, `analyze`), each calling the CLI. Add `make pipeline-fixtures` to CI.

Add only the libraries these steps need (pydantic, pyyaml, and typer are already there).

## Part 3 — By hand (you)

- After the first green CI run: protect `main` (pull requests required, one approval, the `check` status must pass, code-owner review once `CODEOWNERS` has real handles).
- Fill in `CODEOWNERS` with GitHub usernames and uncomment the lines.
- File one GitHub issue per handoff HO-0 to HO-14 (`TEAM.md` §7), labeled with the producing workstream. Each member creates their own task issues.
- DEC-1 notes for WS-C in `docs/decisions.md`: how to request university cluster access and how long it takes; free notebook GPUs; hosted OpenAI-compatible endpoints serving Qwen3 (price per million tokens, stated precision).
- Data-source notes for WS-A in a stub `docs/data_audit.md`: where ToolRet, Tool-REX, and ToolEQ live (repo or dataset IDs, licenses, sizes). Don't download or audit them.
- DEC-11: email the instructor asking whether the single-decision selector satisfies FP3's "agentic AI system" requirement.

## Deferred (not part of bootstrap)

- Pyserini and the JDK in CI: when WS-B starts Phase 4.
- `configs/matrix.yaml`: WS-C, Phase 6.
- The artifact store (HO-1): a private Hugging Face dataset repo with `make pull` and `make push`, before M3, when real data first moves between members.

## Done when

- A clean clone passes `make setup test lint pipeline-fixtures` on CPU, locally and in CI.
- Every seam has a schema, a fixture, and a producer.
- The handoff issues are filed; DEC-1 and data-source notes are ready to hand over.

## Then: onboarding (M1)

Invite the team, walk them through the repo, assign roles, and have each producer review their seams in `contracts.py`. Apply the requested changes, freeze the contracts, and list HO-0 under Delivered in `docs/status/WS-0.md`. Each member then runs their kickoff prompt.

## Kickoff prompt for Claude Code

> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-0_bootstrap.md. You are working on WS-0. Part 1 is already done; do Part 2 in order. Stop for my review after step 3 and again after step 5. Do not use real data or GPUs. Create files only when they have content. Update docs/status/WS-0.md and end with a summary and a suggested commit message; I will review and commit.
