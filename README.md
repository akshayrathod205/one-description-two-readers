# One Description, Two Readers

CS 6983 (Agentic AI), Group VII. Do tool-description edits that help an embedding retriever hurt the LLM that selects among the retrieved tools, and do separate index and prompt descriptions avoid the trade-off?

The technical spec, including the hypotheses, conditions and the rules every run follows, is `PLAN.md`. `TEAM.md` and `workstreams/` record how the four authors divided the work.

**Final results (FP5 paper):** every run record behind the paper is committed under `results/fp4/`, and every table can be rebuilt from those records without a GPU, data or API key. See [Reproduce the paper's results](#reproduce-the-papers-results).

## Repository structure

| Path | Contents |
|---|---|
| `src/odtr/` | The harness, one module per stage: `data.py` (processed data, splits), `views/` (the eight description views), `retrieval.py` (BM25, Qwen3-Embedding, Tool-Embed), `pools.py` (retrieved and oracle pools), `selection.py` (the selector runner), `agent.py` (the LangGraph agent), `analysis/` (scoring, paired bootstrap and McNemar tests, every study table), `cli.py` (the `odtr` command) |
| `configs/` | `base.yaml` (paths, view, retrieval and decoding settings; seed 6983), `models.yaml` (every model pinned to a revision), `matrix.yaml` (the run blocks), `FROZEN.json` (hashes of the frozen configs, prompts, runner and views) |
| `prompts/` | The selector system prompt, the candidate card template, and the view-generation prompts |
| `scripts/delta/` | Slurm jobs and helpers for NCSA Delta (embeddings, view generation, vLLM selector runs) |
| `scripts/paper/` | Paper-only analyses not in `odtr report analyze`: the RQ2 size interaction and Holm correction, and the agent table |
| `results/fp4/` | **Final experiments:** `runs/` (118 pipeline runs), `agent/` (11 agent runs), and the tables generated from them |
| `results/pilot/`, `results/ed1/` | The FP3 pilot (records, pools, generated views) and the dev-split power analysis |
| `docs/` | Data audit, decisions log, retrieval replication, serving and Delta notes, workstream status files |
| `tests/` | Unit and contract tests, toy fixtures, and the fixture pipeline run by CI |
| `PLAN.md`, `TEAM.md`, `workstreams/` | The technical spec and the team's division of work |

## Setup

### Requirements

- **Python 3.12 and [uv](https://docs.astral.sh/uv/).** uv downloads Python 3.12 itself if needed.
- **Core packages**, pinned in `pyproject.toml` and `uv.lock` and installed by `make setup`. These are enough for the tests, the fixture pipeline, the analysis (`make analyze`), and selector runs against an endpoint.
- **Retrieval packages (optional),** only to rebuild indexes and pools: FAISS, Pyserini and sentence-transformers. Install them with `uv sync --extra retrieval` in place of `make setup`; a later plain `uv sync` removes them again. BM25 (Pyserini) also needs **JDK 21** with `JAVA_HOME` set. The dense retriever doesn't need Java, and a GPU makes it much faster. The pilot pools are committed under `results/pilot/data/`, so rerunning the pilot doesn't need this step.
- **A selector endpoint (optional),** only to run conditions: an OpenAI-compatible server, either Ollama locally or vLLM on a GPU (`docs/serving.md`). The API model needs a Gemini API key, which goes in `.env`.

### Steps

1. Install uv: https://docs.astral.sh/uv/getting-started/installation/
2. Clone the repo and run:

   ```bash
   make setup               # creates .venv with Python 3.12 and installs the core packages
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

The data is never committed. Download the raw datasets once into `$ODTR_DATA_ROOT/raw/`, then rebuild the processed data and the views with `make` in a few seconds. Sources and hashes are in `docs/data_audit.md` §1.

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

`make freeze` records the frozen configuration. The authors ran it once, before any test-split run (`PLAN.md` §3, Rule 4), and it should not be rerun.

## Reproduce the paper's results

The final experiments ran on the 600-query `test` split for the Qwen3 selectors and on its 200-query `api_subset` for Gemini 3.5 Flash-Lite and the agent. The configs, prompts, runner and views were frozen before any test run (`configs/FROZEN.json`); every run's `manifest.json` records the resolved config, model revision, data and view hashes, seed, hardware and git commit.

### 1. Rebuild every table from the committed records (no GPU, data or key)

```bash
make setup
make analyze RUNS=results/fp4/runs OUT=results/fp4          # all pipeline tables
uv run python scripts/paper/size_interaction.py             # RQ2 size gap and Holm correction
uv run python scripts/paper/agent_table.py                  # agent table
```

This rewrites the committed tables in `results/fp4/` with identical content. Where each paper table comes from:

| Paper | File in `results/fp4/` |
|---|---|
| Oracle-pool selection (RQ1, RQ2) | `view_effects.md`, `size_effects.md`, `size_interaction.md`, `fixed_broken.md` |
| Length control, injected gold | `length_control.md`, `injected.md` |
| Split grid (RQ3) | `split_grid.md` |
| End-to-end decomposition, oracle vs. end-to-end gap, trend | `decomposition.md`, `gap.md`, `trend.md` |
| Unified conditions per selector, parse failures, tokens | `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`, `scores.csv` (the `pilot_` prefix is the analyzer's name for its per-run tables) |
| Agent | `agent.md` |
| Run list and completeness | `run_registry.csv` |

The retrieval table (Recall@10 over all 7,960 queries, paired bootstrap against `d0`, fixed/broken counts) is in `docs/replication.md` §5. It is computed from the retrieval caches, not from run records, so recomputing it needs step 2: `uv run odtr retrieval compare --help`.

The candidate pools every run read are committed too: `results/pilot/data/pools/retrieved/<retriever>/<view>/{dev,test}.jsonl` for all 7 views × 3 retrievers, and the frozen oracle pools in `results/pilot/data/pools/oracle/` (despite the folder name, these are the final pools, not only the pilot's). `make pilot-inputs` copies them into `$ODTR_DATA_ROOT`, so the selector runs in step 3 can be repeated without rebuilding retrieval.

**What is in the records.** Each run directory (`results/fp4/runs/<run_id>/`) holds `records.jsonl` (one line per query: the candidates in shown order, the retrieved list with gold ranks, the injection flag, raw and parsed output, `correct`, tokens, latency), `manifest.json` and `summary.json`. Run IDs read `<split>__<pool type>__<views>__[<retriever>__]<selector>__t0`. Agent runs (`results/fp4/agent/<run_id>/records.jsonl`) store each request's full trajectory: every search query, what it returned, and the final answer; print one with `uv run odtr agent show --help`.

**Runs not in the paper.** 85 of the 99 planned Qwen3 runs completed. Missing: the 8 Qwen3-4B oracle runs (the vLLM engine failed to start on the node) and 6 Qwen3-8B Tool-Embed unified runs (5 still queued at the deadline; 1 stopped at 353 of 600 queries, excluded).

### 2. Rebuild the inputs (data, views, retrieval, pools)

1. Set up `.env` and get the raw data (above), then `make data views` for the processed data, splits and the six static views (`d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `d0_pad`).
2. Generate the two LLM-written views, `d0_queries` and `dcon`, with Qwen3-8B on vLLM (temperature 0, pinned in `configs/models.yaml` under `generator`):

   ```bash
   uv run odtr views generate --view d0_queries --fallback-d0
   uv run odtr views generate --view dcon --fallback-d0
   uv run odtr views check --strict
   ```

   On Delta: `bash scripts/delta/submit.sh gen d0_queries` (and `dcon`). Generation is greedy but not bit-reproducible across hardware, so compare your view files against the hashes in `configs/FROZEN.json`.
3. Build the retrieval caches and the pools (needs `uv sync --extra retrieval`, JDK 21 for BM25, and a GPU for the dense retrievers; on Delta, `bash scripts/delta/submit.sh embed <retriever>`):

   ```bash
   uv run odtr retrieval build --retriever bm25 --retriever qwen3-emb --retriever tool-embed
   uv run odtr pools build-retrieved --split test
   uv run odtr pools build-oracle --split test     # frozen: refuses to overwrite existing oracle pools
   uv run odtr contracts check --data "$ODTR_DATA_ROOT"
   ```

### 3. Rerun the selector and agent experiments

The run blocks are in `configs/matrix.yaml`. Each selector gets 33 conditions: 21 unified (7 views × 3 retrievers), 8 prompt-only on the oracle pool, and 4 split cells.

- **Qwen3 (1.7B, 4B, 8B) on vLLM**, bf16, one A40 per job. Start the server as in `docs/serving.md`, then run the four blocks in order (`fp4_oracle`, `fp4_h3`, `fp4_rest_a`, `fp4_rest_b`):

  ```bash
  uv run odtr selection run-block --block fp4_oracle --selector qwen3-8b-vllm --concurrency 16 --runs-dir runs
  ```

  On Delta, `bash scripts/delta/submit.sh select fp4_oracle qwen3-8b-vllm` submits the block as a chain of jobs under one hour each.
- **Gemini 3.5 Flash-Lite** (set `GEMINI_BASE_URL` and `GEMINI_API_KEY` in `.env`):

  ```bash
  uv run odtr selection run-block --block fp4_api --selector gemini-3.5-flash-lite --runs-dir runs
  ```

- **Agent** (Gemini, BM25 search, 10 tools per search, at most 3 searches), once per view pair; the 11 pairs are the directory names under `results/fp4/agent/`:

  ```bash
  uv run odtr agent run --split api_subset --limit 200 --model gemini-3.5-flash-lite \
      --index-view d0 --prompt-view dcon --runs-dir runs/agent
  ```

Every run resumes where it stopped. Decoding is greedy (temperature 0), so each condition runs once. Then rebuild the tables as in step 1 with `RUNS=runs`.

## Reproduce the FP3 pilot

The pilot runs 22 conditions per selector on the 30 `pilot` queries (`configs/matrix.yaml`, block `pilot`). Its records are committed, so the metric summaries can be rebuilt without a GPU.

**Get the metric summaries from the committed records** (no data or model needed):

```bash
make analyze RUNS=results/pilot/runs OUT=results/pilot
```

This writes `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md` (accuracy, parse failures, Recall@10, tokens, latency and wall-clock per condition), `pilot_scores.csv`, `run_registry.csv`, and the metric-check sheet `metric_check.csv`. They match the committed copies exactly.

**Sample run records:** each of the 46 runs is a directory in `results/pilot/runs/<run_id>/`. It holds `records.jsonl` (one record per query: candidates, raw output, parsed tool, `correct`, tokens, latency), `manifest.json` (resolved config, model revisions, data and prompt hashes, hardware) and `summary.json`. Run IDs read `pilot__<block>__<views>__[<retriever>__]<selector>__t<trial>`.

**Run a condition yourself:**

1. Set up the repo (see Setup), get the raw data, and build it: `make data views`.
2. Copy the committed pilot pools and generated views into your data root: `make pilot-inputs`.
3. Start an endpoint for the selector and set `BASE_URL` and `API_KEY` in `.env` (`docs/serving.md`: Ollama locally, vLLM on a GPU; for Gemini, `GEMINI_BASE_URL` and `GEMINI_API_KEY`).
4. Write the block's run configs. A condition is one small YAML file with six keys: `index_view`, `prompt_view`, `retriever`, `pool_type`, `selector`, `split`.

   ```bash
   uv run odtr selection expand --block pilot --selector qwen3-8b-vllm --out runs/configs
   ```

5. Run one condition, or the whole block. Both resume where they stopped:

   ```bash
   make run RUN=runs/configs/qwen3-8b-vllm__oracle__d0.yaml        # one condition
   uv run odtr selection run-block --block pilot --selector qwen3-8b-vllm --concurrency 16
   uv run odtr selection plan --block pilot --selector qwen3-8b-vllm   # what is done or left, no model needed
   ```

6. Summarize: `make analyze RUNS=runs OUT=results/my_pilot`.

To try the pipeline without a model, set `selector: mock` in a run config. The mock is a deterministic stand-in, and its runs are never reported. Selector names come from `configs/models.yaml`: `qwen3-8b-vllm` and `qwen3-1.7b-vllm` (bf16 on vLLM, used for the pilot), `qwen3-8b` and `qwen3-1.7b` (4-bit on Ollama, for local development), and `gemini`.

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

This section is the authors' internal workflow during the project, kept for the record. You don't need it to reproduce the results.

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
