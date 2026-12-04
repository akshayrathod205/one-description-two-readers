# PLAN.md — One Description, Two Readers (CS 6983, Group VII)

Technical spec for the experiment harness described in FP2. Written to be read by Claude Code, alongside `TEAM.md` and one workstream file. Do not skip gates.

---

## 0. How to use this file (instructions to Claude Code)

**FP4 comes first.** FP3 was submitted on November 30, 2026 (the pilot, Phase 9). FP4, the paper and the repository that reproduces it, is due Wednesday, December 16, and the team aims to finish by Friday, December 11: code complete by Sunday, December 6, then views, pools, tuning and the freeze, the full runs (Phase 10), and the analysis. Every session works from the **FP4 sprint** section at the top of its workstream file; `TEAM.md` §3 lists the sprint dates, handoffs, compute budget and cut order. Other model families (DEC-14) and the agent loop (DEC-11) come after the core runs.

This is the technical spec. It is built by four people working in parallel, so it is not executed top to bottom. `TEAM.md` says who builds what and when. The repo is bootstrapped first by the integration owner alone (`workstreams/WS-0_bootstrap.md`); after that, each member works from their own workstream file in `workstreams/`. Every Claude Code session reads three files: this one, `TEAM.md`, and one workstream file.

1. Read this whole file, `TEAM.md`, and your workstream file before writing any code.
2. `PLAN.md` §6 describes each component and its acceptance check. Your workstream file says which components are yours and in which milestone. Build only those.
3. Edit only the files your workstream owns, plus their tests. Four exceptions need no issue, and each goes in a PR reviewed by the integration owner: adding a dependency to `pyproject.toml` and `uv.lock` (labeled `infra`); editing your own section of `configs/base.yaml` before the freeze; adding pinned revisions to `configs/models.yaml` for the models your workstream uses; and writing the entries in `docs/decisions.md` for decisions your workstream owns. For any other change outside your files (another workstream's module, `src/odtr/contracts.py`, shared infrastructure, a protected prompt), draft a GitHub issue (title and body) for the member to file, and stop.
4. Until an upstream workstream delivers what you need, build and test against the fixtures in `tests/fixtures/` (see the session protocol below). Never wait idle, and never build another workstream's component to unblock yourself.
5. Work happens on short-lived branches named for your workstream (`ws-a/…`, `ws-b/…`, `ws-c/…`, `ws-d/…`, or `ws-0/…` for shared infrastructure), created and switched by the member. Keep each session's changes small enough to review as one PR. Keep your issues on the GitHub Project board current.
6. When a task says **GATE**, stop and report to the human.
7. When a task depends on an item in `PLAN.md` §5 ("Open decisions"), and that decision is not yet recorded in `docs/decisions.md`, stop and ask. Do not pick a default silently.
8. Never invent dataset paths, Hugging Face repo IDs, model revisions, or reported numbers from papers. Locate them, show the source, and record them in `docs/`. If something cannot be found, say so and stop.
9. Follow the naming conventions, the git boundary, and the session protocol below in every session.
10. Never commit, push, or open a PR. See the git boundary below.

### Naming conventions (copy into CLAUDE.md)

Every identifier in these documents has one prefix, so no two kinds can be confused. Use them exactly as shown, in code comments, commit messages, issues, and status files too.

| Kind | Format | Example | Defined in |
|---|---|---|---|
| Workstream | `WS-0`, `WS-A` … `WS-D` | WS-B | `TEAM.md` §2. WS-0 is the integration owner. Never write a bare letter for a workstream |
| Experiment | `E-` + workstream letter + number | E-B1, E-D2 | the owning workstream file. Parts are written "E-B1 Part 1" |
| Decision | `DEC-` + number | DEC-3 | `PLAN.md` §5. The dev run defined by DEC-6 is "the DEC-6 run" |
| Handoff | `HO-` + number | HO-6 | `TEAM.md` §7 (handoff register) |
| Seam (hand-off file format) | `S-` + number | S-5 | `TEAM.md` §1 |
| Milestone | `M` + number | M3 | `TEAM.md` §3: the FP4 sprint (current priority; the FP3 sprint is done), then M0 bootstrap, M1 onboarding, M2 components on fixtures, M3 integration, M4 error-feedback view and freeze, M5 full runs, M6 analysis and paper |
| Component | "Phase" + number, always spelled out | Phase 3b | `PLAN.md` §6. A phase is a piece of the system, not a point in time |
| Hard rule | "Rule" + number | Rule 4 | `PLAN.md` §3 |
| Section reference | file name + `§` + number | `TEAM.md` §5 | always name the file, even inside the same file |
| Description view | the view ID in backticks | `d0`, `dfull`, `dcon` | `PLAN.md` §2. FP2's D0 / Dfull / Dcon notation is used only in the paper |
| Research question, hypothesis | `RQ` + number, `H` + number | RQ2, H1 | FP2. `H` alone is always a hypothesis; handoffs always have `HO-` |
| Course deliverable | `FP` + number | FP3 | the course |
| Split | `dev`, `test`, `api_subset` | dev | `PLAN.md` §2 |

Derived names follow the workstream ID: workstream files `workstreams/WS-B_retrieval_pools.md`, status files `docs/status/WS-B.md`, branches `ws-b/…` (and `ws-0/…` for shared infrastructure), and issue labels `ws-b`. The separate label `infra` marks a dependency change from any workstream.

### Git boundary (copy into CLAUDE.md)

Claude Code never changes git history or anything on GitHub. It edits files in the working tree; a team member reviews the diff, commits, pushes, and opens the PR. Every commit in the repo is made by a person.

**Claude Code may run** read-only git commands: `git status`, `git diff`, `git log`, `git show`, `git fetch`, and `git branch` (listing only).

**Claude Code never runs**:
- anything that records or publishes work: `git add`, `git commit`, `git push`, `git tag`;
- anything that rewrites or moves history or discards changes: `git rebase`, `git merge`, `git pull`, `git reset`, `git revert`, `git cherry-pick`, `git stash`, `git checkout`, `git switch`, `git restore`, `git clean`;
- the GitHub CLI (`gh`) for anything: no PRs, issues, comments, or API calls;
- `make freeze` (Rule 4 makes freezing a human action).

Where these documents say a change "goes in a PR" or "becomes an issue", Claude Code prepares it and the member carries it out. When a task needs one of the commands above, Claude Code stops and asks the member to run it.

This is enforced, not just requested: `.claude/settings.json` denies these commands (see `workstreams/WS-0_bootstrap.md`), branch protection rejects pushes to `main`, and every PR needs a review. If a denied command is blocked, Claude Code does not look for another way to run it.

### Session protocol (copy into CLAUDE.md)

Every Claude Code session follows this, every time.

**At the start of a session**
1. Run `git fetch` and `git status`. If the current branch is behind `origin/main`, or is `main` itself, stop and ask the member to update or switch branches before you edit anything.
2. Read every file in `docs/status/`. These record what each workstream has delivered, what is in progress, and what is blocked.
3. Before starting a task, find it in your workstream file's **Dependencies** table. For each handoff it needs, check that the producer's status file lists that handoff under **Delivered**. If any is missing:
   - tell the human which handoff is missing, which workstream owns it, and what it blocks;
   - continue only with the fallback listed in your Dependencies table (fixtures or a mock);
   - never write the missing component yourself, not even a temporary or simplified version, and never edit files outside your workstream to make your code work.
4. If another status file lists in-progress work on a file you are about to touch (a shared file, `contracts.py`, a config), stop and tell the human before editing it.

**At the end of a session**
5. Update your own workstream's status file, and only that file. Record what you finished, what you delivered (with paths and manifest hashes for data artifacts), what is in progress (with branch and files touched), what is blocked and on which handoff, and notes for the next session.
6. Do not commit. Give the member a handoff summary: the files you changed and why, the tests you ran and their results, anything the member should check by hand in the diff, a suggested commit message (`ws-b: <what changed>`, naming any HO-, DEC-, or S- IDs involved), and a suggested PR description. Any small output that belongs in `results/pilot/` (`TEAM.md` §5) is listed for the member to commit. The member reviews `git diff`, commits the work and the status update together, and opens the PR. A handoff counts as delivered only once that PR is merged to `main`.
7. Never edit another workstream's status file. If it looks wrong, tell the human.

---

## 1. What we are building

A retrieve-then-select harness. For each query, a retriever returns the top-10 tools from the ToolRet catalog (44,453 tools), an LLM selector reads the 10 candidates as name-plus-description cards and returns one tool name, and the harness scores and logs the result. No tool is executed. There is no agent framework and no multi-step loop.

The experimental manipulation: every tool has two independently controlled texts.

- **Index view**: the text the retriever indexes.
- **Prompt view**: the text the selector reads on the card.

Tools, tool names, queries, retrievers, selectors, prompts, k, decoding, seeds, and model revisions are fixed. Only the index view and the prompt view change between conditions.

Three research questions (from FP2):

- **RQ1 (Conflict)**: do views that raise Recall@10 lower oracle selection accuracy (Acc_orc), or the reverse?
- **RQ2 (Model scale)**: is the Acc_orc penalty largest for Qwen3-1.7B and smallest for Qwen3-8B and the API model?
- **RQ3 (Decoupled views)**: in the 2×3 grid (index ∈ {`d0`, `dfull`} × prompt ∈ {`d0`, `dfull`, `dcon`}), do split conditions reach Acc_ret at least as high as every unified condition while using fewer prompt tokens than unified `dfull`?

---

## 2. Standing context (copy into CLAUDE.md)

### Data
- **Catalog and queries**: ToolRet (Shi et al., ACL Findings 2025), Hugging Face datasets `mangopy/ToolRet-Tools` and `mangopy/ToolRet-Queries`. The released data has 44,453 tools and 7,961 queries (7,960 used: one has empty text); the paper reports 43,215 and 7,615. Categories Web, Code, Customized. Raw tool documents (JSON) are view `d0`. Sources, revisions, and hashes: `docs/data_audit.md` §1.
- **Expanded profiles**: Tool-REX (Lu et al., ICLR 2026; repo `github.com/EIT-NLP/Tool-DE`; data `Lux1997/Tool-REX-Tools`). Four LLM-generated fields per tool, in a `tool_profile` object added to each ToolRet document: `function`, `tags`, `when_to_use`, `limitation`.
- **Equivalence labels**: ToolEQ (Zhu et al., 2026, arXiv 2609.08327). Functionally equivalent tools per query. Gold set G(q) = labeled tool ∪ ToolEQ equivalents. *ToolEQ is not publicly released (audit Q4). Until it is, G(q) is the labeled tool alone and `tooleq.parquet` is empty.*

### Models
- **Selectors**: Qwen/Qwen3-1.7B, Qwen/Qwen3-4B, Qwen/Qwen3-8B, thinking mode disabled, served through an OpenAI-compatible endpoint on the backend chosen in DEC-1 (vLLM on a GPU, or a hosted endpoint). Local quantized serving is for development and the FP3 pilot only (Rule 6). One API reference model (see decision DEC-2), run on a fixed 200-query subset of test.
- **Retrievers**: BM25 (Pyserini, default parameters); Qwen/Qwen3-Embedding-0.6B (general dense); Lux1997/Tool-Embed-0.6B (tool-specialized dense). Dense retrieval uses a FAISS inner-product index over L2-normalized embeddings.

### Splits
- Single-tool queries only for selection. Stratified by category.
- **Dev**: 300 queries (100 per category). Used only for prompt tuning and the error-feedback rewrite.
- **Test**: 600 queries (200 per category), disjoint from dev. All reported results.
- **API subset**: fixed 200 queries drawn from test.
- **Pilot**: 30 queries drawn from dev (10 per category, seeded with `global_seed`), used only for the FP3 pilot (Phase 9). Runs on `pilot` read the dev pools, filtered, the same way `api_subset` runs read the test pools.
- Retrieval metrics are computed over all ToolRet queries.

### The nine description views
| ID | View | Built from |
|---|---|---|
| `d0` | original ToolRet document | ToolRet |
| `d0_func` | `d0` + function description | Tool-REX |
| `d0_tags` | `d0` + tags | Tool-REX |
| `d0_whenlim` | `d0` + when-to-use + limitations | Tool-REX |
| `d0_queries` | `d0` + LLM-generated example queries | generator LLM (Re-Invoke style) |
| `dfull` | full expansion | Tool-REX (see DEC-7) |
| `dcon` | concise, disambiguating rewrite | generator LLM |
| `d_errfb` | one-shot error-feedback rewrite | generator LLM + dev failures |
| `d0_pad` | `d0` padded with neutral text to the length of `dfull` | deterministic (see DEC-8) |

### Conditions
- **Unified** (index = prompt): all views except `d0_pad`, on the retrieved pool, for each of the 3 retrievers, k=10.
- **Prompt-only**: all nine views, on the frozen oracle pool.
- **Split**: the remaining cells of index ∈ {d0, dfull} × prompt ∈ {d0, dfull, dcon}, on the chosen dense retriever's pool (DEC-3), for all selectors.

### Metrics
- Retrieval: Recall@10 (hit rate for single-tool queries), MRR, nDCG@10 (binary relevance over G(q)).
- Selection: Acc_orc (oracle pool), Acc_ret (retrieved pool = end-to-end), parse-failure rate.
- Cost: mean selector prompt tokens per query, counted with each model's tokenizer.
- Analyses: per-view deltas vs `d0` with McNemar tests and 95% paired-bootstrap CIs; fixed/broken query counts at each stage; Spearman trend over (view, retriever, selector) points; exact decomposition ΔAcc_ret = ΔR·A_hit(d0) + R(d0)·ΔA_hit + ΔR·ΔA_hit; the gap Acc_orc − Acc_ret; the 2×3 table with token costs.

---

## 3. Hard rules (copy into CLAUDE.md)

These protect the validity of the study. Code must enforce them, not just follow them.

1. **Only the index view and prompt view vary.** Every run config inherits `configs/base.yaml`. A run config may set only `index_view`, `prompt_view`, `retriever`, `pool_type`, `selector`, and `split`. The config loader rejects any other override.
2. **Oracle pools are frozen before any selector run.** They are built once, written to `data/pools/oracle/`, and recorded in `data/pools/oracle/MANIFEST.json` with a SHA-256 hash. The selection runner verifies the hash on startup and refuses to run on mismatch. No code path rebuilds them after freezing.
3. **Generated text never sees test queries.** Per-tool generation receives tool documentation only (plus, for `d_errfb`, the rewriting guidelines), and asserts that its inputs contain no query IDs or query text from any split. The only step that reads queries is the `d_errfb` guideline summarizer, which reads dev-split failures and asserts that none of its inputs are test or API-subset query IDs.
4. **Test split is locked.** The runner refuses `split=test` unless `configs/FROZEN.json` exists and its hashes (over `prompts/`, `configs/base.yaml`, `configs/models.yaml`, all view files, and `src/odtr/selection.py`, which contains the parser) match the current files. Any change to these after the freeze, including a runner bug fix, requires a re-freeze through the all-member sign-off checklist. Freezing is a human action (`make freeze`).
5. **Decoding is fixed.** Temperature 0, greedy, fixed `max_tokens`, no sampling, no retries. An unparseable output is logged as a parse failure and scored incorrect.
6. **Everything pinned.** Every model (selector, embedder, generator) is pinned by Hugging Face commit hash or exact API snapshot ID in `configs/models.yaml`. No `main`, no `latest`. The inference backend, its version, and the weight precision or quantization are part of the pin. Every reported run of a given model uses the same backend and precision; runs on a local development backend are never reported or compared with them. *FP3 exception:* the pilot (Phase 9) runs on local Ollama with 4-bit weights, pinned in the `snapshot` field by Ollama tag and digest. Those records are reported in FP3 as a pilot only, and never compared with FP4 runs.
7. **One call, one record.** Every selector call writes exactly one JSONL record (schema in Phase 7). All metrics and analyses are computed from these logs and the retrieval cache, never from in-memory state.
8. **Tool names never change.** The view builder asserts that the set of tool IDs and names is identical across all nine views. *FP3 exception:* for the pilot, `d0_queries` and `dcon` may cover only the tools that appear in some pool of a `pilot` query. They are used only as prompt views (oracle pool and split cells, never as index views). The runner refuses a run whose pool holds a tool missing from its prompt view, and the FP3 report says so. Before the freeze, every view covers the whole catalog.
9. **No invented facts.** Do not hard-code numbers from papers, repo IDs, or file paths you have not verified. Record sources in `docs/`.
10. **Large artifacts stay out of git.** Data, indexes, caches, and raw traces go under `data/` and `runs/`, which are gitignored. See DEC-10 for how traces are released for FP4. *Exception:* small outputs that are slow to rebuild are committed under `results/pilot/` (`TEAM.md` §5): the pilot pools, the pilot's generated views, and the pilot records. FP3 requires sample records in the repo.

---

## 4. Repository layout

```
one-description-two-readers/
├── CLAUDE.md
├── PLAN.md                     # this file
├── TEAM.md
├── workstreams/                # WS-0 (bootstrap), WS-A … WS-D
├── README.md                   # setup and reproduce-everything steps
├── pyproject.toml              # uv; Python 3.12; small core, libraries added per phase
├── uv.lock
├── Makefile                    # thin wrapper over the CLI
├── .claude/
│   └── settings.json           # denies git writes and gh for Claude Code; protected
├── .github/
│   ├── workflows/ci.yml        # ruff + pytest on fixtures, CPU only
│   ├── CODEOWNERS              # integration owner on shared files, contracts, configs, prompts
│   └── pull_request_template.md  # includes the all-member sign-off checklist for contracts and freeze
├── configs/
│   ├── base.yaml               # fixed settings, view templates, retriever settings
│   ├── models.yaml             # pinned revisions
│   ├── matrix.yaml             # condition grid; expanded into runs at launch
│   └── FROZEN.json             # written by `make freeze`
├── prompts/
│   ├── selector_system.txt
│   ├── card_template.txt
│   ├── gen_example_queries.txt
│   ├── gen_dcon.txt
│   └── gen_error_feedback.txt
├── src/odtr/
│   ├── cli.py                  # single entry point for every command
│   ├── contracts.py            # every seam schema (S-1 to S-7), including the run record; protected
│   ├── config.py               # loader + override whitelist (Rule 1)
│   ├── manifest.py             # hashing, oracle manifest, freeze check (Rules 2, 4)
│   ├── data.py                 # loaders, splits, gold sets
│   ├── views/                  # static views, generation, padding, validation (package)
│   ├── retrieval.py            # BM25, dense, cache, metrics
│   ├── pools.py                # retrieved + oracle pools, validation, freeze
│   ├── selection.py            # client, cards, parser, runner, record writer
│   └── analysis/
│       ├── scoring.py          # accuracies, parse failures, tokens from logs
│       ├── stats.py            # bootstrap, McNemar, fixed/broken, decomposition, trend
│       └── report.py           # tables, figures, run registry
├── slurm/                      # only if DEC-1 provides a Slurm cluster
│   ├── serve_vllm.sbatch
│   └── run.sbatch
├── tests/
│   └── fixtures/               # ~20 tools, 10 queries, toy Tool-REX and ToolEQ
├── docs/
│   ├── status/                 # one file per workstream: WS-0.md, WS-A.md, WS-B.md, WS-C.md, WS-D.md
│   ├── decisions.md            # one entry per resolved item in `PLAN.md` §5
│   ├── data_audit.md           # includes view stats and generated samples
│   ├── replication.md
│   ├── serving.md              # how to run the inference endpoint, locally and on the DEC-1 backend
│   └── pilot.md                # FP3
├── data/                       # gitignored: raw/, processed/, splits/, views/, indexes/, cache/, pools/
├── runs/                       # gitignored; one dir per run with records.jsonl + manifest.json
└── results/                    # committed tables and figures
    └── pilot/                  # FP3: pilot pools, pilot generated views, pilot records and tables
```

Layout rules:
- Treat this layout as a target, not a scaffold. Create a file only when you write code for it.
- Each stage starts as a single module. If a module passes about 400 lines, split it into a package with the same name (`selection.py` → `selection/`), and not before.
- The run-record schema lives only in `contracts.py`.
- Task tracking and the compute schedule (once shared GPUs or paid endpoints are in use) live on the GitHub Project board. What each workstream has delivered, is doing, and is blocked on lives in `docs/status/` (session protocol, `PLAN.md` §0). The run registry is generated from `runs/*/manifest.json` by `report.py`, never maintained by hand.

Package name: `odtr`. Python 3.12 (`requires-python = ">=3.12,<3.13"`). Dependency manager: `uv`.

---

## 5. Open decisions (must be recorded in `docs/decisions.md` before the dependent phase)

| ID | Decision | Blocks | Notes |
|---|---|---|---|
| DEC-1 | Compute and inference backend for generation and all reported selection runs | Phase 3b (generation), 6 (prompt tuning onward) | Development is local-first (see `TEAM.md` §5); this decision is about the reported runs. Options: the university GPU cluster, free notebook GPUs, or a hosted OpenAI-compatible endpoint serving the open Qwen3 weights. Must be decided by the end of M2, because prompt tuning, the DEC-6 run, and generation all depend on it. A hosted endpoint does not expose weight revisions and may quantize: record the provider, model ID, and stated precision, and say so in the paper. FP2 promised a single fixed server; whatever is chosen must stay the same for all reported runs. The FP3 pilot does not wait for DEC-1: it runs on local Ollama (Rule 6 exception). |
| DEC-2 | API reference model and exact snapshot ID | Phase 10 | Chosen after FP3. The team has Gemini API access; the FP3 pilot ran a small Gemini check (60 calls, `gemini-2.5-flash`) to measure cost per call. `gemini-2.5-flash` is deprecated (`docs/pilot.md` §6), so FP4 needs a current snapshot. Confirm the credits cover the full API block (about 7,400 calls). Due Sunday, December 6. |
| DEC-3 | Which dense retriever builds the oracle pool and the split-condition pool | Phase 5 | FP2 says "the D0 dense ranking" and "the dense retriever." Pick one (Qwen3-Embedding-0.6B is the natural choice because Tool-Embed was trained on expanded documents) and use it for both. |
| DEC-4 | Query instructions for the dense embedders (on/off, exact strings) | Phase 4 | Must match whatever Tool-REX used, or the replication gate will fail. Check their code. |
| DEC-5 | Generator LLM, revision, and decoding for `d0_queries`, `dcon`, `d_errfb` | Phase 3 | Each generated view needs one call per tool: about 43k calls per view, about 130k total. This is not feasible on a laptop: it runs on the DEC-1 backend or a hosted API, so estimate cost before choosing. Number of example queries: 5 (Re-Invoke). For the FP3 pilot, only the pilot tools are generated (a few hundred calls; Rule 8 exception), proposed on local Qwen3-8B. |
| DEC-6 | Which selector's dev failures feed the error-feedback rewrite | Phase 3b | The failures always come from the `d0` prompt view on the dev oracle pool, with the tuned selector prompt. DEC-6 picks the selector (or pools failures across selectors). Once this run is done, the selector prompt and parser do not change before the freeze; if either must, rerun DEC-6 and rebuild `d_errfb`. |
| DEC-7 | Definition of `dfull`: Tool-REX's released expanded document, or our concatenation of `d0` + four fields | Phase 3 | Use Tool-REX's released document if it exists, for the replication gate. Single-field views must then be built with the same templates. |
| DEC-8 | Length-matched padding: length unit (words or a fixed tokenizer), filler source, placement | Phase 3 | Must be deterministic per tool and contain no tool-relevant content. |
| DEC-9 | Output parse rule | Phase 6 | Proposed: strip whitespace, quotes, and backticks, then exact match against candidate names; if none, case-insensitive match that is unique. Fixed after the DEC-6 run, formally frozen at the freeze. |
| DEC-10 | Where raw traces live for FP4 | Phase 10 | Options: Git LFS, a Hugging Face dataset, or Zenodo. FP4 requires raw traces, seeds, and model versions to be available. |
| DEC-11 | Agentic scope: whether to add an agent-loop experiment | Phase 6, FP3 | The core study is a single tool-selection decision, by FP2 design. The deliverables ask for "an agentic AI system" in FP3. The team wants to add it: a short agent loop with `search_tools`, `select_tool`, and `no_suitable_tool`, reported separately from the controlled study. It starts after the FP4 core runs (Phase 10) are in. |
| DEC-12 | FP3 pilot scope | Phase 9 | Proposed: the `pilot` split (30 dev queries), the conditions in Phase 9, local Ollama selectors, a small Gemini check, the Rule 8 pilot exception, and no freeze for FP3. |
| DEC-13 | How data moves between members | every handoff | Proposed: git only, with no artifact store. Code is shared through git, and each member rebuilds cheap stages locally with `make`. Small outputs that are slow to rebuild are committed under `results/pilot/` (`TEAM.md` §5). |
| DEC-14 | More open-weight selector families | after Phase 10 | The professor's FP3 feedback suggests other open-weight families (for example Gemma or Nemotron) to test whether the results generalize beyond Qwen3. Decide which models, which blocks, and on which split, after the core runs. Each new model is pinned like the others (Rule 6) and run on the same backend and precision. |

---

## 6. Components

Each component lists tasks, outputs, and an acceptance check. They are numbered as phases for reference, but they are built in parallel: `TEAM.md` §3 gives the milestones, and each workstream file says who builds which component when. Owners: Phase 0 → the integration owner, before the team joins (`workstreams/WS-0_bootstrap.md`); Phases 1–3 → WS-A; Phases 4–5 → WS-B; Phase 6 → WS-C; Phases 7–8 → WS-D; Phase 9 → everyone, each running their slice; Phase 10 → split by run block (see `TEAM.md` M5).

### Phase 0 — Repository bootstrap

Built by WS-0. The full task list is in `workstreams/WS-0_bootstrap.md`; this is the summary.

- **Part 1, the skeleton (already in the starter repo):** `pyproject.toml` (Python 3.12, a small core of pydantic, pyyaml, and typer, plus pytest and ruff), `uv.lock`, `.gitignore`, `Makefile`, CI (install, ruff, pytest), a smoke test, `CLAUDE.md`, `.claude/settings.json`, `README.md`, the PR template, `CODEOWNERS`, `docs/decisions.md`, and `docs/status/WS-0.md` … `WS-D.md`.
- **Part 2, code:** `configs/base.yaml`, `configs/models.yaml`, `config.py` (Rule 1 whitelist), `manifest.py` (hashing, oracle manifest, freeze), `cli.py` (auto-registers each module's command group), draft schemas for every seam in `contracts.py`, fixtures, one stub per stage module, and `make pipeline-fixtures` in CI.
- **Part 3, by hand:** branch protection, `CODEOWNERS` handles, the handoff issues, and notes for DEC-1 and the data sources.

Libraries are added only when a phase needs them, with `uv add` in a PR labeled `infra`: for example `pandas` and `pyarrow` in Phase 1; `pyserini`, `sentence-transformers`, and `faiss-cpu` in Phase 4; `openai` in Phase 6; `scipy` and `statsmodels` in Phase 8. `vllm` is never a project dependency; it is installed only on a GPU machine. CI never installs heavy libraries: anything CI must not install goes in an optional extra.

Acceptance
- A clean clone passes `make setup test lint pipeline-fixtures` on CPU, locally and in CI.
- Tests exist for the config whitelist, manifest hashing, and CLI registration.
- Claude Code is refused when asked to commit.

### Phase 1 — Data acquisition and audit

Tasks
- Locate and download ToolRet tools and queries, Tool-REX expanded profiles, and ToolEQ labels. Record the exact source (repo/dataset ID and commit or release) in `docs/data_audit.md`.
- Write loaders in `src/odtr/data.py` that produce normalized parquet files in `data/processed/`:
  - `tools.parquet`: `tool_id`, `name`, `category`, `d0_text`, plus raw fields.
  - `toolrex.parquet`: `tool_id`, `function_desc`, `tags`, `when_to_use`, `limitations`, and Tool-REX's full expanded document if released.
  - `queries.parquet`: `query_id`, `text`, `category`, `gold_tool_ids` (list).
  - `tooleq.parquet`: `query_id`, `equivalent_tool_ids` (list).
- Produce `docs/data_audit.md` answering:
  1. Tool count per category; does it equal 43,215? Query count per category; does it total 7,615?
  2. Tool-REX field coverage per tool (share of tools with each field non-empty). Tool ID join rate between ToolRet and Tool-REX.
  3. Is Tool-REX's full expanded document released, or must it be concatenated (DEC-7)? What concatenation template did they use?
  4. ToolEQ: which queries are covered? Coverage share per category. Do ToolEQ query IDs join to ToolRet IDs?
  5. Number of single-tool queries per category. Is it at least 300 in each (100 dev + 200 test)?
  6. Are tool names unique within the catalog? If not, how will the selector's returned name map to a tool ID? (This affects parsing.)
  7. Is the Re-Invoke query-generation prompt available to adapt for `d0_queries`?
- Tests: loaders run on fixtures; join checks.

Acceptance — **GATE**
- `docs/data_audit.md` complete with every question answered or explicitly marked "not found."
- Stop and report. The human resolves DEC-7 and reviews ToolEQ coverage before Phase 2. (Tool-REX's reported retrieval numbers and DEC-4 belong to Phase 4.)
- *FP3 sprint:* answer questions 1, 3, 5, and 6 first. The team skims the audit at the daily check-in, and splits and static views do not wait for a separate review. The rest of the audit is finished after FP3.

### Phase 2 — Splits and gold sets

Tasks
- Splits in `src/odtr/data.py`: from single-tool queries, sample stratified dev (100/category) and test (200/category), disjoint, with `global_seed`. Sample the API subset (200 from test, stratified if possible).
- Gold set G(q) = labeled tool ∪ ToolEQ equivalents. Store a `tooleq_covered` flag per query.
- Write `data/splits/{dev,test,api_subset}.jsonl` and add their hashes to `data/splits/MANIFEST.json`.

Acceptance
- Tests: disjointness, per-category counts, determinism (same seed → same IDs), every gold tool ID exists in the catalog.

### Phase 3 — Description views

Phase 3a: deterministic views (`d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `d0_pad`)
- How each view is built lives in the `views` section of `configs/base.yaml`. Per DEC-7, a view is the `d0` JSON document plus a `tool_profile` object holding that view's Tool-REX fields, serialized like Tool-REX's released documents (`json.dumps(..., ensure_ascii=False)`), so `dfull` is Tool-REX's released document byte for byte.
- `d0_pad` per DEC-8, padded to each tool's own `dfull` length.
- Output `data/views/{view_id}.parquet`: `tool_id`, `name`, `text`, `n_words`.
- Validation in `src/odtr/views/`: identical tool ID/name sets across views (Rule 8), no empty texts, per-view length stats written to the view-stats section of `docs/data_audit.md`.

Phase 3b: generated views (`d0_queries`, `dcon`, then `d_errfb`)
- Requires DEC-1 and DEC-5. Pin the generator revision in `configs/models.yaml`. Generation runs on the DEC-1 backend through the OpenAI-compatible client, batched, resumable (skip tool IDs already written), logging prompt, raw output, and generator revision.
- Prompts in `prompts/gen_*.txt`. Inputs are tool documentation only (Rule 3: assert this).
- `d_errfb` depends on Phase 6 dev runs: the DEC-6 selector's failures with the `d0` prompt view on the dev oracle pool are summarized into revised rewriting guidelines, which are then applied once to every tool. Build `d0_queries` and `dcon` first; build `d_errfb` after that dev run. It may land after the pilot, but it must exist, be indexed, and pass validation before the freeze.
- Spot-check 30 random generated texts per view into the generated-samples section of `docs/data_audit.md` for human review.
- *FP3 pilot:* generate `d0_queries` and `dcon` only for the tools in the pilot pools (Rule 8 exception), on the local Ollama endpoint, with the generator pinned the same way as the selectors. Commit the generated files to `results/pilot/`. The 30-sample spot check uses these.

Acceptance
- All nine views exist and pass validation by the freeze (`d_errfb` may land after the pilot).
- Test asserting generation inputs contain no query text.

### Phase 4 — Retrieval and the replication gate

Tasks
- Pyserini setup: Pyserini wraps Lucene, a Java search engine, and needs a JDK. Install the JDK version Pyserini requires, ask WS-0 to add it to CI, and confirm Pyserini runs on Python 3.12. If it doesn't, stop and raise it: the options are switching the project to Python 3.11 or a different BM25 implementation, and the second risks failing the replication gate.
- BM25 via Pyserini with default parameters; one index per index view.
- Before indexing: transcribe Tool-REX's reported retrievers, query instructions, and metrics for `d0` and expanded documents into `docs/replication.md`, with page and table references, and resolve DEC-4 from their code. Pin embedder revisions in `configs/models.yaml`.
- Dense: embed every (view, embedder) pair, L2-normalize, FAISS `IndexFlatIP`. Query instructions per DEC-4. Cache embeddings to disk.
- For every (index view, retriever) pair, retrieve the top 100 for all ToolRet queries. Cache to `data/cache/{retriever}/{index_view}.parquet` (`query_id`, `rank`, `tool_id`, `score`). Top 100 is cached for diagnostics; all reported metrics use the top 10.
- Metrics in `retrieval.py`: Recall@10, MRR, nDCG@10 against G(q). Unit-tested on hand-computed fixtures.
- Retrieval needs only the views used as index views: all views except `d0_pad`, since padding is a prompt-side control. Confirm this with the team before skipping it.

Acceptance — **GATE (replication)**
The gate has two parts, so the oracle pools are not held up by the `dfull` check:
- **Part 1 (`d0`)**: our Recall@10 and nDCG@10 for `d0` are within 1 point of the Tool-REX numbers in `docs/replication.md`, for each retriever they report. Passing Part 1 unblocks the oracle pools (Phase 5), since they are built from the `d0` ranking only.
- **Part 2 (`dfull`)**: the same check for `dfull`. Passing Part 2 is required before the freeze, and so before any reported run that uses a Tool-REX-derived view.
- Write results to `docs/replication.md`. If any value is outside tolerance, stop and report. Do not tune anything to close the gap without human approval.
- *FP3 sprint:* the gate moves to after FP3. Pilot pools are built without it, and the FP3 report says the replication is still pending. If Pyserini can't be installed within a few hours, the pilot may use a pure-Python BM25, noted in the report. Pyserini returns for the replication.

### Phase 5 — Candidate pools

Tasks
- **Retrieved pools** C_k(q): top 10 from the cache for each (index view, retriever), for dev and test queries.
- **Oracle pools** C̃_k(q): from the `d0` ranking of the DEC-3 retriever, take the top 10; if no tool in G(q) appears, replace the rank-10 tool with the labeled gold tool. Record `gold_injected: bool`.
- Shuffle every pool once with a per-query seed derived from `hash(global_seed, query_id)`. Store the order.
- Validation in `pools.py`: every pool has 10 distinct tools; every oracle pool contains at least one tool in G(q).
- Freeze oracle pools: write `MANIFEST.json` (Rule 2). Add a runner-side check.

Acceptance
- Validation passes for all pools. Report the gold-injection rate per category in `docs/replication.md`.
- Test: tampering with an oracle pool file causes the runner to refuse.

### Phase 6 — Selector

Tasks
All of the following live in `selection.py` (split into a package only per the layout rules):

- Client: one OpenAI-compatible client for every backend: local development servers, the DEC-1 backend, and the API model. Only the base URL and model ID change. For Qwen3, disable thinking with the method the backend supports (on vLLM, `chat_template_kwargs: {enable_thinking: false}`); record the method in `docs/decisions.md`, and verify on a few calls that no thinking block is produced. Capture `usage.prompt_tokens`, `usage.completion_tokens`, and latency.
- Cards: render the 10 candidates in pool order as cards (tool name + prompt-view text) using `prompts/card_template.txt`. The system prompt and card format are identical across conditions.
- Parser: implement the DEC-9 rule. Return `parsed_name` or `None`.
- Pin selector revisions in `configs/models.yaml`.
- `configs/matrix.yaml` (the condition grid) and a CLI command in `selection.py` that expands it into run configs.
- Runner: takes a run config, iterates queries, makes one call per query, writes one record per call (Rule 7). Async with bounded concurrency. Resumable: on restart, skips `(run_id, query_id)` pairs already logged. Refuses `split=test` unless frozen (Rule 4). Verifies the oracle manifest (Rule 2). For `split=pilot`, reads the dev pools filtered to the pilot queries, and refuses a run whose pool holds a tool missing from the prompt view (the Rule 8 pilot exception).
- Only if DEC-1 provides a Slurm cluster: `slurm/serve_vllm.sbatch` and `slurm/run.sbatch` templates, parameterized by model and config.
- Dev runs: prompt tuning happens here, on dev only, and can start as soon as the `d0` oracle pools are frozen. Record each prompt revision in `docs/decisions.md`. Then run the DEC-6 selector with the `d0` prompt view on the dev oracle pool to produce failures for `d_errfb` (back to Phase 3b). After this run, the selector prompt and parser stay fixed (see DEC-6).

Acceptance
- An end-to-end dev run on one condition with Qwen3-1.7B completes, produces the expected number of records, and is resumable (kill and restart mid-run, no duplicates).
- Parser unit tests cover: exact match, quoted name, trailing punctuation, name not in candidates, empty output, output naming two tools.

### Phase 7 — Logging schema and scoring

JSONL record (pydantic model in `contracts.py`, written by the runner in `selection.py`), one per (query, condition, selector):

```
run_id, git_commit, config_hash, timestamp
query_id, category, split
selector, selector_revision
retriever (null for oracle), index_view, prompt_view, pool_type ("retrieved" | "oracle")
candidates: [tool_id, ...] in shown order
retrieved_list: [{tool_id, score, rank}]  (top 10, for retrieved pools)
gold_ids, gold_ranks (rank of each gold tool in the retrieved list or null)
gold_injected (oracle only)
raw_output, parsed_name, parsed_tool_id, parse_failure
correct (1[parsed_tool_id ∈ G(q)])
prompt_tokens, completion_tokens, latency_s
```

- Every run directory also gets `runs/<run_id>/manifest.json`: resolved config, model revisions, data and view hashes, seeds, hardware.
- `analysis/scoring.py` computes Acc_orc, Acc_ret, parse-failure rate, mean prompt tokens from logs only.

Acceptance
- Schema validation on every written record. Scoring is tested on fixture logs with known answers.

### Phase 8 — Analysis

Tasks (all computed from logs and the retrieval cache)
In `analysis/stats.py`:

- Bootstrap: paired bootstrap over queries, 10,000 resamples, seeded, 95% percentile CIs for every delta vs `d0`.
- McNemar: exact McNemar test on per-query correctness pairs.
- Fixed/broken: for each view vs `d0`, count queries fixed and broken at retrieval (gold in top 10), oracle selection, and end-to-end.
- Decomposition: R, A_hit, and the three-term decomposition. Unit test: the three terms sum exactly to ΔAcc_ret.
- Trend: Spearman correlations between selection accuracy and Recall@10, and between selection accuracy and MRR, per selector.

In `analysis/report.py`:

- Tables and figures: the view-effects table (H1), size-effects comparison (H2), the 2×3 table with prompt tokens (H3), the fixed/broken table, and the Acc_orc − Acc_ret gap. Write to `results/`.
- Also report the length-matched contrast: `dfull` vs `d0_pad` on the oracle pool.
- For `d_errfb`, report retrieval metrics both over all queries and over non-dev queries only, since dev failures shaped its rewrite guidelines.

Acceptance
- `make analyze RUNS=<dir>` regenerates every table and figure from logs alone, deterministically.

### Phase 9 — FP3 pilot and harness

Purpose: show that every condition runs end to end on real data, that the saved records support our metrics, and get time and cost numbers to budget FP4. Pilot results are not findings. FP3 does not require the freeze. Scope is DEC-12; the day-by-day plan is in `TEAM.md` §3.

Setup
- **Queries**: the `pilot` split, 30 dev queries (10 per category). Every condition uses the same 30, with one trial each. Test stays untouched.
- **Selectors**: Qwen3-8B (4-bit, needs a 16 GB machine) and Qwen3-1.7B (4-bit), on local Ollama (Rule 6 exception), with thinking disabled. They use the current draft prompt and the proposed DEC-9 parser, untuned.
- **Retrievers**: BM25 and Qwen3-Embedding-0.6B (the proposed DEC-3), over the static index views. Tool-Embed-0.6B is added after FP3.
- **API check**: Gemini, with its exact model ID recorded, on 30 queries × 2 conditions (unified `d0` with BM25, and oracle `d0`): about 60 calls. This measures cost per call. It is not the DEC-2 decision.

Conditions, each selected by a run config (Rule 1) and listed in a pilot block of `configs/matrix.yaml`:

| Block | Cells | Runs per selector |
|---|---|---|
| Unified, retrieved pool | `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull` × {BM25, Qwen3-Embedding-0.6B} | 10 |
| Prompt-only, oracle pool | `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `d0_pad`, `d0_queries`, `dcon` | 8 |
| Split, Qwen3-Embedding-0.6B pool | index {`d0`, `dfull`} × prompt {`d0`, `dfull`, `dcon`}, minus the two unified cells | 4 |
| **Total** | 22 runs × 30 queries | **660 calls per selector** |

The FP3 report states what is not in the pilot, and why:
- `d_errfb`: it needs the tuned prompt and the DEC-6 run.
- Unified runs on `d0_queries` and `dcon`: they need full-catalog generation.
- Qwen3-4B and Tool-Embed-0.6B: added after FP3.

Outputs
- Runs write to `runs/` as usual. The pilot records go into `results/pilot/runs/`, next to the pilot pools and generated views (`TEAM.md` §5), and are committed.
- `make analyze RUNS=results/pilot/runs OUT=results/pilot`. Per condition it reports:
  - records, errors and parse failures;
  - Acc_orc or Acc_ret;
  - Recall@10 on the pilot queries, from the records' gold ranks;
  - mean prompt tokens, mean latency and wall-clock time.
- **Metric check** (FP3 item 5): sample 20 records across conditions with a fixed seed. A person checks the parsed tool and the correct/incorrect mark against the raw output. Report the agreement.
- **`docs/pilot.md`** contains:
  - the tables;
  - the metric check;
  - what broke and what looked unreliable;
  - the fixes planned before FP4;
  - the FP4 estimate: calls, time and cost, scaled from the pilot timings and the Gemini cost per call.
- Look for any view that raises Recall@10 while lowering Acc_orc. Report the result either way. Do not change the design in response without the team.

Acceptance — **GATE (FP3)**
- Every pilot condition ran on all 30 queries, or its failure is recorded and explained.
- `docs/pilot.md` is written. The README explains how to set up, run each condition, and get the metric summaries. `results/pilot/` holds sample records.
- The team reviews the report and submits FP3: the PDF, plus the repo as a zip.
- The freeze (`make freeze`) moves to M4, after FP3 and before the FP4 full runs. It still needs all nine views, the replication gate, and the tuned prompt and parser.

### Phase 10 — Full runs (FP4)

Run matrix (test split, 600 queries; API model on the 200-query subset):

| Block | Cells | Calls per open selector |
|---|---|---|
| Unified, retrieved pool | 8 views × 3 retrievers | 14,400 |
| Prompt-only, oracle pool | 9 views | 5,400 |
| Split, DEC-3 retriever pool | 4 remaining cells of the 2×3 | 2,400 |
| **Total per open selector** | | **≈ 22,200** |

About 66,600 calls across the three Qwen3 selectors, plus roughly 7,400 API calls. Expand `configs/matrix.yaml` into runs with the CLI; run them on the DEC-1 backend; analyze with `make analyze`.

On NCSA Delta (DEC-1), every job runs for under 60 minutes, so the interactive partition accepts it and backfill starts it sooner on the regular one (`TEAM.md` §3). A block is a chain of such jobs: the runner is resumable, so each job continues where the last one stopped. Estimated time from the pilot (`docs/pilot.md` §7): about 3.9 h for Qwen3-8B, 1.0 h for 1.7B, and at most the 8B figure for 4B.

Optional (FP4 extension, only if time allows): StableToolBench execution subset for unified-original, unified-expanded, best unified, and split conditions.

Release raw traces per DEC-10. `README.md` must document how to reproduce every table from a clean clone.

---

## 7. Testing requirements (apply throughout)

- Tiny fixture catalog in `tests/fixtures/`: about 20 tools across 3 categories, 10 queries, a toy Tool-REX file, toy ToolEQ labels. The full pipeline (views → BM25 → pools → a mocked selector → scoring → analysis) must run on fixtures in CI in under a minute, with no GPU and no network.
- The mocked selector is a deterministic function (e.g. returns a fixed candidate) so scoring and analysis tests have known answers.
- Required invariant tests: config whitelist (Rule 1), oracle manifest check (Rule 2), no query text in generation inputs (Rule 3), test-lock refusal (Rule 4), identical tool sets across views (Rule 8), decomposition sums exactly, metrics on hand-computed examples.

---

## 8. Team roles and ownership

See `TEAM.md` for roles, decision owners, milestones, the git workflow, shared compute, and the handoff table. See `workstreams/` for each member's tasks, experiments, and Claude Code kickoff prompt.
