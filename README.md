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

## Get the raw data (once per machine)

The data is never committed. Each member downloads the raw datasets once into `$ODTR_DATA_ROOT/raw/`, then rebuilds the processed data and the views with `make` in a few seconds. Sources and hashes are in `docs/data_audit.md` §1.

You need [Git LFS](https://git-lfs.com) (`git lfs install`, once). Each clone is pinned to the exact revision we audited:

```bash
cd "$ODTR_DATA_ROOT"
git clone https://huggingface.co/datasets/mangopy/ToolRet-Tools raw/toolret/tools
git -C raw/toolret/tools checkout e06c38c75612b6536bd959e08cdd345894aba6a7
git clone https://huggingface.co/datasets/mangopy/ToolRet-Queries raw/toolret/queries
git -C raw/toolret/queries checkout b8c76ad3349ff17497b6bdb28bb5b8f61a0f6445
git clone https://huggingface.co/datasets/Lux1997/Tool-REX-Tools raw/toolrex/tools
git -C raw/toolrex/tools checkout 89a6d1eb463976a12febbbda0c4df6377d1bc067
```

If a parquet file is only about 130 bytes, Git LFS did not download it: run `git -C <that folder> lfs pull`. (Tool-REX also publishes `Lux1997/Tool-REX-Queries`; it is byte-identical to ToolRet-Queries, so you don't need it.) ToolEQ is not publicly released; the code runs without it.

Then build everything that depends on the raw data:

```bash
make data     # processed data (S-1) and splits (S-2): 44,453 tools, 7,960 queries; dev 300, test 600, api_subset 200
make views    # the six static views (S-3), whole catalog
uv run odtr contracts check --data "$ODTR_DATA_ROOT"   # every file matches its contract
```

`make data` refuses to overwrite existing splits. To rebuild them, delete `$ODTR_DATA_ROOT/splits/` first. The splits are seeded, so a rebuild gives the same files (manifest `sha256:a206f565…`).

## Commands

Every command goes through the `odtr` CLI. The `Makefile` wraps the common ones:

| Command | What it does |
|---|---|
| `make test`, `make lint`, `make format` | tests, style check, auto-format |
| `make pipeline-fixtures` | the whole pipeline on fixtures; CI runs it on every PR |
| `make data`, `make views`, `make retrieve`, `make pools` | one pipeline stage each; pass options with `ARGS="..."` |
| `uv run odtr views check` | validates every view file (Rule 8) and prints words per view |
| `uv run odtr views generate --view dcon --tool-ids ids.txt` | generates `d0_queries` or `dcon` for the listed tools (resumable, logged). Add `--mock` for a dry run, which writes to `$ODTR_DATA_ROOT/views/_mock/` |
| `uv run odtr contracts check --data "$ODTR_DATA_ROOT"` | checks every data file against its contract in `src/odtr/contracts.py` |
| `uv run pytest tests/test_views.py`, `uv run pytest -k padding` | one test file, or the tests whose names match a word |
| `make pilot-inputs` | copies the committed pilot pools and generated views from `results/pilot/data/` into `$ODTR_DATA_ROOT` |
| `make run RUN=<run config>` | one selector run; logs go to `runs/` |
| `make analyze RUNS=<dir>` | tables from run logs into `results/` |
| `uv run odtr --help` | every command, including ones without a make target |

`make freeze` is for the team only, after the all-member sign-off (`PLAN.md` §3, Rule 4).

### On Windows (PowerShell)

PowerShell has no `make` unless you install one, and it does not read `.env`. Set the data root in each new window, then use the commands `make` wraps:

```powershell
$env:ODTR_DATA_ROOT = "C:/path/to/odtr-data"
uv sync                                  # make setup
uv run pytest                            # make test
uv run ruff check .; uv run ruff format --check .   # make lint
uv run ruff format .; uv run ruff check --fix .     # make format
uv run python tests/fixtures/pipeline.py # make pipeline-fixtures
uv run odtr data build                   # make data
uv run odtr views build                  # make views
```

Known issue: with Git's default Windows setting `core.autocrlf=true`, `tests/test_contracts.py::test_fixture_manifests_verify` fails, because line endings change the fixture files' hashes. Every other test should pass. A fix (`.gitattributes`) is pending with WS-0.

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
