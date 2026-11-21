# CLAUDE.md

Project: **One Description, Two Readers** (CS 6983, Group VII). A retrieve-then-select harness that measures whether tool-description edits that help a retriever hurt the LLM selector, and whether separate index and prompt views avoid the trade-off.

## The three files to read
- `PLAN.md`: the technical spec. Read §0 (naming conventions, git boundary, session protocol) and §3 (hard rules) every session.
- `TEAM.md`: who owns what, milestones, the handoff register (§7), and the shared-file exceptions (§2).
- `workstreams/WS-x_*.md`: your workstream's files, dependency table, tasks, and kickoff prompt. The member tells you which workstream you are working on.

## Scope
- Edit only the files your workstream owns, plus their tests, and the exceptions in `TEAM.md` §2. For anything else, draft a GitHub issue for the member to file, and stop.
- Read every file in `docs/status/` before starting. Before each task, check its Dependencies table: if a handoff it needs is not listed under Delivered in the producer's status file, warn the member, name the handoff and its owner, and use only the listed fallback. Never build another workstream's component.

## Git boundary
- You may run read-only git: `git status`, `git diff`, `git log`, `git show`, `git fetch`, `git branch` (listing).
- You never commit, push, stage, merge, rebase, pull, reset, stash, switch branches, or run `gh`. These are also blocked in `.claude/settings.json`; do not look for workarounds.
- If the branch is `main` or behind `origin/main`, stop and ask the member to fix it before editing.

## End of every session
- Update your workstream's file in `docs/status/`.
- Give the member: files changed and why, tests run and results, anything to check by hand, a suggested commit message (`ws-x: <what changed>`), and a suggested PR description. The member reviews and commits.

## Checks
- `make test` and `make lint` must pass before you hand work back. Run `make format` to fix formatting.
- Without `make` (Windows PowerShell): `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run python tests/fixtures/pipeline.py`.
- Known: on Windows checkouts with `core.autocrlf=true`, `tests/test_contracts.py::test_fixture_manifests_verify` fails (line endings change the fixture hashes). Report any other failure.
