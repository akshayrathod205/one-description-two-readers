# One Description, Two Readers

CS 6983 (Agentic AI), Group VII. Do tool-description edits that help an embedding retriever hurt the LLM that selects among the retrieved tools, and do separate index and prompt descriptions avoid the trade-off?

The technical spec is `PLAN.md`. Who owns what, the milestones, and the handoffs are in `TEAM.md`. Your own tasks are in `workstreams/WS-x_*.md`.

## Setup

1. Install uv: https://docs.astral.sh/uv/getting-started/installation/
2. Clone the repo and run:

   ```bash
   make setup               # creates .venv with Python 3.12 and installs everything
   make test                # runs the tests
   make lint                # checks style
   make pipeline-fixtures   # runs the whole pipeline on toy fixtures (CPU, no network, seconds)
   ```

   uv downloads Python 3.12 itself if you don't have it.

3. Create your local settings file:

   ```bash
   cp .env.example .env
   ```

   Set `ODTR_DATA_ROOT` to a directory on your machine where data will live (it can be outside the repo). Fill in `BASE_URL`, `API_KEY`, and `MODEL_ID` only when you need an inference endpoint. `.env` is gitignored: never commit it, and never put a real key in any other file. `make` reads `.env` automatically.

## Commands

Every command goes through the `odtr` CLI. The `Makefile` wraps the common ones:

| Command | What it does |
|---|---|
| `make test`, `make lint`, `make format` | tests, style check, auto-format |
| `make pipeline-fixtures` | the whole pipeline on fixtures; CI runs it on every PR |
| `make data`, `make views`, `make retrieve`, `make pools` | one pipeline stage each; pass options with `ARGS="..."` |
| `make pilot-inputs` | copies the committed pilot pools and generated views from `results/pilot/data/` into `$ODTR_DATA_ROOT` |
| `make run RUN=<run config>` | one selector run; logs go to `runs/` |
| `make analyze RUNS=<dir>` | tables from run logs into `results/` |
| `uv run odtr --help` | every command, including ones without a make target |

`make freeze` is for the team only, after the all-member sign-off (`PLAN.md` §3, Rule 4).

## How we work

### One branch per task

1. Start from an up-to-date `main`:

   ```bash
   git switch main
   git pull
   ```

2. Create a short-lived branch named for your workstream:

   ```bash
   git switch -c ws-b/bm25-index      # ws-a/…, ws-b/…, ws-c/…, ws-d/…; ws-0/… for shared infrastructure
   ```

3. Do the work, with or without Claude Code. Claude Code edits files but never commits, pushes, or opens PRs; you do.
4. Before committing, run `make test`, `make lint` (or `make format` if lint complains), and `make pipeline-fixtures`.
5. Update your file in `docs/status/` in the same commit.
6. Review `git diff`, then commit and push:

   ```bash
   git add -A
   git commit -m "ws-b: <what changed>"
   git push -u origin ws-b/bm25-index
   ```

7. Open a PR on GitHub. Someone from a different workstream reviews it (`TEAM.md` §4). CI must be green.

### After your PR is merged

Don't keep working on a merged branch. Go back to `main`, pull, and start a new branch for the next task:

```bash
git switch main
git pull
git branch -d ws-b/bm25-index      # delete the merged local branch
git switch -c ws-b/next-task
```

### If `main` moves while your PR is open

Bring the new `main` into your branch, fix any conflicts, rerun the checks, and push:

```bash
git switch ws-b/bm25-index
git pull origin main
make test lint pipeline-fixtures
git push
```

### Rules of thumb

- Never push to `main` directly. Everything goes through a PR.
- Keep PRs small, and merge at least every few days so integration problems show up early.
- Edit only your workstream's files (listed in your workstream file). For anything else, open an issue for the owner.
- Changes to `src/odtr/contracts.py` or `configs/FROZEN.json` need approval from all four workstreams (checklist in the PR template).

## Adding a dependency

`uv add <package>`, then commit both `pyproject.toml` and `uv.lock` in a PR labeled `infra`.
