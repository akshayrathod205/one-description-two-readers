# TEAM.md — How Group VII builds and runs the harness

`PLAN.md` is the technical spec: what the harness is, the rules it enforces, and what each component must do. This file covers who builds what, in what order, and how four people (each with their own Claude Code session) work in parallel without breaking each other's work.

The repo is set up first by the integration owner alone (`workstreams/WS-0_bootstrap.md`). The team then joins, reviews the contracts, and each member works from their own workstream file. Feed Claude Code three files: `PLAN.md`, `TEAM.md`, and one workstream file.

---

## 1. The principle: contracts first, then parallel work

The pipeline is a chain (views → retrieval → pools → selection → scoring → analysis), but the team should not build it one link at a time. Each link communicates with the next through a file on disk. If the format of every file is agreed before anyone builds, everyone can work against fixtures immediately, and real data replaces fixtures as it arrives.

The seams are:

| Seam | File | Producer | Consumers |
|---|---|---|---|
| S-1 | `data/processed/{tools,toolrex,queries,tooleq}.parquet` | WS-A | all |
| S-2 | `data/splits/{dev,test,api_subset}.jsonl` | WS-A | WS-B, WS-C, WS-D |
| S-3 | `data/views/{view_id}.parquet` | WS-A | WS-B, WS-C |
| S-4 | `data/cache/{retriever}/{index_view}.parquet` | WS-B | WS-B, WS-D |
| S-5 | `data/pools/{retrieved,oracle}/…jsonl` + `MANIFEST.json` | WS-B | WS-C |
| S-6 | `runs/<run_id>/records.jsonl` + `manifest.json` | WS-C (runner) | WS-D, and every experiment owner |
| S-7 | `results/*.csv`, `results/figures/*` | WS-D (library) | everyone (paper) |

All seven schemas live in one module, `src/odtr/contracts.py` (pydantic models plus parquet column specs), with a matching fixture for each in `tests/fixtures/`. The integration owner drafts them during bootstrap. At onboarding, each producer reviews and signs off on their own seams, and then the module is frozen. Changing it later needs sign-off from all four members, because a change there can break three other people's code.

---

## 2. Roles

### WS-0, the integration owner: Akshay

Separate from the four workstreams, and held regardless of which workstream Akshay takes. The integration owner:

- bootstraps the repo before the team joins (`workstreams/WS-0_bootstrap.md`);
- owns the shared infrastructure listed below and reviews every PR that touches it;
- keeps the stubbed fixture pipeline green in CI;
- runs the integration sessions at M3 and M4.

**Shared infrastructure (owned by the integration owner):** `.claude/settings.json`, `src/odtr/cli.py`, `src/odtr/config.py`, `src/odtr/manifest.py`, custody of `src/odtr/contracts.py`, `Makefile`, `pyproject.toml`, `uv.lock`, `.github/`, `CLAUDE.md`, `README.md`, `docs/decisions.md`.

Workstreams never need to edit these for routine work:
- **Commands**: each stage module defines its own command group, and `cli.py` registers it automatically. The `Makefile` has a target for every stage from bootstrap onward.
- **Dependencies**: any member may add a dependency to `pyproject.toml` and `uv.lock` in a PR labeled `infra`, reviewed by the integration owner.
- **Config**: before the freeze, WS-A edits the `views` section and WS-B the `retrieval` section of `configs/base.yaml`, with integration-owner review. After the freeze, `configs/FROZEN.json` hashes the file, so any change blocks test runs.
- **Model pins**: each workstream adds pinned revisions to `configs/models.yaml` for the models it uses (WS-A: generator; WS-B: embedders; WS-C: selectors and the API model), with integration-owner review.
- **Decisions**: each decision owner writes their own entries in `docs/decisions.md`; WS-C also logs prompt revisions there. The integration owner keeps the file's structure.

Anything else in these files goes through a GitHub issue to the integration owner.

### Workstreams

| Role | Workstream | Builds | Owns as experiments | Paper sections |
|---|---|---|---|---|
| WS-A | Data and description views | loaders, splits, static views, view generation, padding | E-A1: view generation and quality. E-A2: prompt-only oracle block (H1 selection side, length-matched control) | Data and views (Method); H1 selection results |
| WS-B | Retrieval and pools | BM25, dense indexing, retrieval cache, retrieval metrics, pools | E-B1: Tool-REX replication. E-B2: retrieval block (all index views × 3 retrievers). E-B3: unified retrieved-pool block (end-to-end) | Retrieval setup; H1 retrieval results; end-to-end |
| WS-C | Selection and serving | inference serving (local for development, the DEC-1 backend for reported runs; shared by generation and selection), client, cards, parser, runner, run-matrix expansion | E-C1: prompt and parser tuning on dev. E-C2: model-scale analysis (H2). E-C3: API reference model block | Selector setup; H2 results |
| WS-D | Scoring, analysis, and decoupled views | scoring, statistics, decomposition, tables, figures, run registry | E-D1: statistics dry run on dev logs. E-D2: the 2×3 split experiment (H3). Optional E-D3: StableToolBench execution subset | Analysis methods; H3 results; Discussion |

**Introduction and Related Work** are written by Akshay, who wrote FP2 Sections 1–3, whichever workstream he takes.

Fill in names here and in `.github/CODEOWNERS`:

| Role | Member | GitHub |
|---|---|---|
| WS-0 (integration owner) | Akshay | @akshayrathod205 |
| WS-A | Samarth | @sam-is-in-the-states |
| WS-B | Ganesh | @Ganesh-U |
| WS-C | Akshay | @akshayrathod205 |
| WS-D | Ackshay | @Ackshay206 |

Every member builds code and every member owns at least two experiments. Every member writes the results subsection for the experiments they own.

### Decision ownership (from `PLAN.md` §5)

The owner researches the option, writes the entry in `docs/decisions.md`, and gets a thumbs-up from the team at the next sync. Decisions marked "team" need explicit agreement from everyone.

| Decision | Owner |
|---|---|
| DEC-1 compute and inference backend | WS-C (team), decided by the end of M2; the integration owner surveys the options during bootstrap |
| DEC-2 API model | WS-C (team) |
| DEC-3 dense retriever for oracle and split pools | WS-B (team) |
| DEC-4 embedder query instructions | WS-B |
| DEC-5 generator LLM | WS-A (team) |
| DEC-6 selector whose dev failures feed the error-feedback rewrite | WS-A with WS-C |
| DEC-7 `dfull` definition | WS-A |
| DEC-8 padding scheme | WS-A |
| DEC-9 parse rule | WS-C (team; fixed after the DEC-6 run, formally frozen at M4) |
| DEC-10 trace hosting | WS-D |
| DEC-11 agentic scope | WS-0 (team decides; after the FP4 core runs) |
| DEC-12 FP3 pilot scope | team |
| DEC-13 how data moves between members | team |
| DEC-14 more open-weight selector families | WS-C (team; after the FP4 core runs) |

---

## 3. Milestones

The FP4 sprint is the current priority. FP3 was submitted on November 30 (the record is below the sprint). M0–M6 still describe the full study: the FP4 sprint finishes the parts of M3–M6 that are still open, in dated steps.

### FP4 sprint (December 4–11; FP4 due Wednesday, December 16) — the current priority

**FP4 is due Wednesday, December 16. The team aims to finish by Friday, December 11**, and keeps December 12–15 as buffer. FP4 is the paper (at most eight pages, in the professor's Overleaf template) and the public repository that reproduces it. The plan, in four steps:

1. **Code complete by Sunday, December 6.** Every code change any FP4 run needs is merged: the fixes from `docs/pilot.md` §6, the FP4 run blocks, the Delta jobs, and the statistics.
2. **Views, pools, tuning and the freeze, Monday 7 to Wednesday 9.** Full-catalog generation, the new indexes, the test pools, prompt tuning, the DEC-6 run and `d_errfb`, then the freeze (HO-14) on Wednesday morning.
3. **Full runs, Wednesday 9 to Thursday 10** (`PLAN.md` Phase 10).
4. **Analysis and paper, Thursday 10 to Friday 11.** `make analyze` on the test runs; the team writes the paper together in Overleaf, each owner writing the subsections in the `TEAM.md` §2 table.

**Delta.** Only Akshay can log in (Duo), so he submits every GPU job. Each owner makes their step runnable as one documented command, checks the dry run, and checks the outputs when they come back. Following the professor's FP3 feedback, every GPU job is split into jobs under 60 minutes, which the interactive partition (`gpuA40x4-interactive`) accepts. The interactive partition starts sooner but is billed at twice the rate of `gpuA40x4` (1000 against 500 per GPU, checked 2026-11-29). So it is used for short jobs on the critical path (generation pilot, prompt tuning, the DEC-6 run), and the long batches run on `gpuA40x4`, still in jobs under 60 minutes, which also start sooner there (backfill). The runner and generation are resumable, so a long block is a chain of short jobs.

**Compute budget.** About 23 GPU-hours, against about 78 left on the shared account: selection for the three Qwen3 sizes about 9 h, generation (`d0_queries`, `dcon`, `d_errfb`) about 10 h, embeddings about 3 h, prompt tuning and the DEC-6 run about 1 h. Sources: `docs/pilot.md` §7 and the FP3 jobs.

| Date | Handoff | From → to | What | Status (Fri 4) |
|---|---|---|---|---|
| Sun 6 | code complete | all | every FP4 code change merged; `make test lint pipeline-fixtures` green; the Delta dry run passes | open |
| Sun 6 | HO-6 (test oracle) | WS-B → WS-C, WS-D | test oracle pool frozen (from the existing Qwen3 `d0` cache) and `d0` replication (E-B1 Part 1) for BM25 and Qwen3 | open |
| Mon 7 | HO-10 | WS-C → WS-A | DEC-6 failures: `d0` prompt view, dev oracle pool, tuned prompt (E-C1 first) | open |
| Mon 7 | HO-7 | WS-A → WS-B | full-catalog `d0_queries` and `dcon` (generation pilot reviewed first) | open |
| Tue 8 | HO-8 | WS-B → all | every view except `d_errfb` indexed with BM25, Qwen3 and Tool-Embed; test retrieved pools; E-B1 Part 2 | open |
| Tue 8 | HO-11 | WS-A → WS-B | `d_errfb` for the whole catalog | open |
| Wed 9 | HO-12 | WS-B → all | `d_errfb` indexed, with its test pools | open |
| Wed 9 | HO-14 | team → all | freeze: `configs/FROZEN.json` merged, all-member sign-off | open |
| Thu 10 | full runs | Akshay (submits), block owners (check) | the four blocks of `PLAN.md` Phase 10, test split; API block on `api_subset` | open |
| Thu 10 | HO-13 | WS-D → all | `make analyze` on the test runs: H1–H3 tables, statistics, figures | open |
| Fri 11 | paper | all | full draft in Overleaf; repo public with the reproduce steps in the README | open |

**Sync on Sunday, December 6.** Each owner confirms code complete. If anything slips, the team applies the cut order below, in order, instead of moving the freeze.

**Cut order if the schedule slips** (proposed; the team confirms on Sunday):
1. Qwen3-4B: keep Qwen3-1.7B and 8B, which still answer RQ2.
2. `d_errfb`: report it as future work.
3. Tool-Embed-0.6B: keep BM25 and Qwen3-Embedding-0.6B.
4. The API block: run it on oracle `d0` and the RQ3 cells only.

**After the core runs (extensions, not in the sprint).** The professor's FP3 feedback suggests other open-weight families (for example Gemma or Nemotron) to test whether the results generalize (DEC-14), and the team wants an agent-loop evaluation (DEC-11). Both start only after the full runs are in, and are reported separately from the controlled study.

**Paper sections** (the `TEAM.md` §2 table): Introduction and Related Work, Akshay; Method subsections and Results, by experiment owner; analysis methods, H3, Discussion and integration, WS-D. The team writes them together after the runs.

### FP3 sprint (November 17–30) — done

FP3 was submitted on November 30: the pilot (`PLAN.md` Phase 9) ran all 46 runs on NCSA Delta (vLLM, bf16) and Gemini, and its results are in `docs/pilot.md`. The FP3-scope handoffs (HO-0, HO-2 to HO-9, HO-13) are recorded under Delivered in each status file. Their full versions are in the FP4 sprint above.

### M0 — Bootstrap (integration owner, solo, before the team joins)

Keep this to a few days so it doesn't delay the team. Full task list in `workstreams/WS-0_bootstrap.md`. In short:

- the skeleton repo pushed with a green CI run, and `main` protected (Part 1, already done in the starter repo);
- shared infrastructure, draft schemas for every seam in `contracts.py`, fixtures, and one stub per stage module, with `make pipeline-fixtures` in CI (Part 2);
- `CODEOWNERS` handles, the handoff issues, and notes for DEC-1 and the data sources (Part 3).

Exit: a clean clone passes `make setup test lint pipeline-fixtures`.

### M1 — Onboarding (week 1, everyone, one session)

- The integration owner walks the team through the repo and the stubbed pipeline.
- Assign workstreams WS-A to WS-D; fill in the names table and `CODEOWNERS`.
- Each producer reviews their seam schemas in `contracts.py` and requests changes. The integration owner applies them, and the contracts are frozen at the end of the session.
- Everyone requests university cluster access the same day, in case it comes through. Nothing before M3 depends on it.
- WS-A starts the data audit immediately; WS-C takes over DEC-1.

Exit: contracts frozen; every member can clone the repo and pass `make setup test lint`; every member's Claude Code session has run its kickoff prompt.

### M2 — Real components on fixtures (weeks 2–3, parallel)

Each member replaces their stub with the real implementation, tested against fixtures. Nobody waits on anyone. Details are in each workstream file. By the end:

- WS-A: real loaders and splits on real data; static views built; generation prompts drafted and tested on a 200-tool sample.
- WS-B: BM25 and dense retrieval working on real `d0`; metrics tested on hand-computed examples.
- WS-C: a local development endpoint (llama.cpp or Ollama with a quantized Qwen3-1.7B); runner working end to end against it on fixtures; resumability tested; DEC-1 options priced and proposed.
- WS-D: scoring, bootstrap, McNemar, decomposition, fixed/broken, and the table generators all working on synthetic logs with known answers.

Exit: data audit gate passed (team review); each component passes its tests on fixtures; the fixture pipeline runs with real components; **DEC-1 decided** (the backend for generation and every reported selection run). If DEC-1 is not decided, M3 slips: prompt tuning, the DEC-6 run, and generation all have to happen on the final backend.

### M3 — Integration on real data (weeks 3–4)

Schedule an integration session with everyone present. The work runs as two parallel tracks instead of one chain:

**Selection track**
1. WS-B runs E-B1 Part 1 (`d0` replication). Passing it unblocks the pools.
2. WS-B builds and freezes the oracle pools for dev and test (from the `d0` ranking of the DEC-3 retriever).
3. WS-C runs E-C1 (prompt and parser tuning on dev), then the DEC-6 run: the `d0` prompt view on the dev oracle pool. WS-C hands the failures to WS-A. From here the selector prompt and parser stay fixed.
4. WS-D runs E-D1 on the first real dev logs.

**Views track**
1. WS-A runs the generation pilot, then full-catalog generation for `d0_queries` and `dcon`.
2. WS-B indexes every view as WS-A delivers it, and runs E-B1 Part 2 (`dfull` replication).

Exit: both replication parts passed; oracle pools frozen; eight of nine views built and indexed (all but `d_errfb`); one real dev run per selector size succeeds.

### M4 — Error-feedback view and freeze (after FP3, before the FP4 full runs)

Again two tracks in parallel:

- **`d_errfb`**: WS-A writes the error-feedback guidelines from WS-C's failures and generates `d_errfb` for every tool; WS-B indexes it.
- **Pilot recheck**: the FP3 pilot (`PLAN.md` Phase 9) ran in the FP3 sprint on local models. Once the DEC-1 backend is running, rerun a few pilot conditions on it to confirm the client, parser, and timings carry over.

Then the team reviews prompts, parser, pilot results, and `d_errfb` samples, and runs `make freeze`. The freeze requires all nine views to be present and validated (the Rule 8 pilot exception has ended by then).

FP3 was submitted before this milestone. The freeze is the gate for the FP4 full runs.

### M5 — Full runs (weeks 5–6, parallel by block)

Each owner prepares and checks their own block of the run matrix. On NCSA Delta, Akshay submits every job (only he can log in), in jobs under 60 minutes (`TEAM.md` §3, FP4 sprint):

| Block | Owner | Calls per open selector |
|---|---|---|
| Unified, retrieved pool (8 views × 3 retrievers) | WS-B | 14,400 |
| Prompt-only, oracle pool (9 views) | WS-A | 5,400 |
| Split cells of the 2×3 | WS-D | 2,400 |
| API model, all blocks, 200-query subset | WS-C | about 7,400 total |

WS-C keeps the DEC-1 backend running for everyone and owns the compute schedule (`TEAM.md` §5).

### M6 — Analysis and paper (weeks 6–7)

- Each owner produces their results subsection from `make analyze`, with tables and figures from WS-D's library.
- Akshay writes the Introduction and Related Work.
- WS-D integrates the paper and writes the cross-cutting analysis (decomposition, trend, Discussion).
- Everyone reviews the whole paper. Then FP5 slides (each member presents their own experiments) and FP7 walkthrough prep.

---

## 4. Git and Claude Code workflow

- **Branches**: short-lived feature branches named `ws-a/…`, `ws-b/…`, `ws-c/…`, `ws-d/…` (and `ws-0/…` for shared infrastructure). Merge to `main` through PRs. No long-running branches; merge at least every few days so integration problems surface early.
- **Reviews**: every PR needs one approval from someone in a different workstream. This spreads knowledge of the whole pipeline, which FP7 requires. Suggested review pairs: WS-A↔WS-B (data feeds retrieval), WS-C↔WS-D (runner feeds analysis), rotating as needed.
- **Protected paths**: `CODEOWNERS` assigns `.claude/`, shared infrastructure, `contracts.py`, `configs/`, and the selector prompts to the integration owner, and branch protection requires a code-owner review. GitHub cannot require approval from all four members for specific paths, so for `contracts.py` and `configs/FROZEN.json` that is a team convention: the PR template carries an "approved by WS-A, WS-B, WS-C, WS-D" checklist, and the integration owner doesn't merge until it is complete.
- **Commits are made by people.** Claude Code edits files and stops; the member reviews the diff, commits, pushes, and opens the PR (the git boundary in `PLAN.md` §0, enforced by `.claude/settings.json`). Reviewers should treat a PR as the member's work: the member answers for every line in it, which is also what FP7 tests.
- **Claude Code scope**: each member's Claude Code session edits only the files their workstream owns, plus tests for them, with the exceptions in `TEAM.md` §2 (dependencies, your own `base.yaml` section before the freeze, model pins for your models, your own decision entries). For any other change outside those files, Claude Code drafts a GitHub issue, the member files it, and the session stops.
- **Issues and board**: one GitHub Project board with columns Backlog / In progress / Review / Done. Every task in the workstream files becomes an issue, labeled by workstream and milestone. Each handoff in the register (`TEAM.md` §7) is an issue assigned to its producer. The board is for people; the status files below are what Claude Code reads.

### Status files

`docs/status/` holds one file per workstream: `WS-0.md`, `WS-A.md`, `WS-B.md`, `WS-C.md`, `WS-D.md`. Each is edited only by its own workstream, so four people updating status never conflict. Claude Code reads all of them at the start of every session and updates its own at the end (the session protocol in `PLAN.md` §0).

Template:

```markdown
# Status — WS-A (Data and description views)
Last updated: YYYY-MM-DD by <name>

## Delivered
<!-- handoffs and artifacts others may now rely on; true once merged to main -->
- HO-2 — processed data and splits — `data/processed/`, `data/splits/` — manifest sha256:… — PR #12

## In progress
- generation pilot for `dcon` — branch `a/dcon-pilot` — files: `src/odtr/views.py`, `prompts/gen_dcon.txt`

## Blocked
- full-catalog generation — waiting on HO-4 (WS-C)

## Done (internal, not handoffs)
- loaders with join checks

## Notes for next session
- 3% of tools have no Tool-REX `limitations` field; logged in `docs/data_audit.md`
```

---

## 5. Shared compute and data

### Local-first compute

GPU access is uncertain, so everything up to M3 is designed to run on members' own machines. GPUs (or a paid hosted endpoint) are needed only for generation and for selection runs whose numbers are reported.

| Work | On a laptop? | Notes |
|---|---|---|
| All M0–M2 code, tests, fixtures, CI | yes | CPU only |
| Data audit, splits, static views | yes | CPU; a few GB of RAM |
| BM25 over every view | yes | CPU; Pyserini needs a JDK |
| Dense embedding with the two 0.6B embedders | yes, slowly | A 4 GB GPU or an Apple M-series chip (PyTorch `mps`) handles a 0.6B embedder; CPU-only takes hours per view. WS-B embeds on their Mac and commits only the small pool files |
| Selection runs for debugging | yes | Quantized Qwen3-1.7B or 4B on llama.cpp or Ollama. Never reported, never compared with final runs (Rule 6) |
| The FP3 pilot (about 1,320 selector calls, a few hundred generation calls) | yes | Ollama, 4-bit Qwen3-8B (needs 16 GB of RAM) and Qwen3-1.7B. Reported only as a pilot (Rule 6 exception) |
| Full-catalog generation (~130k calls) | no | DEC-1 backend or a hosted API |
| Prompt tuning, the DEC-6 run, and every reported FP4 run | no | DEC-1 backend only, so results are comparable |

DEC-1 (owner WS-C) is decided by the end of M2. If the university cluster hasn't come through by then, the team picks a fallback (free notebook GPUs or a hosted endpoint) rather than waiting.

### Data and artifacts

- **No shared disk is assumed.** Each member sets `ODTR_DATA_ROOT` to a local directory; nobody hard-codes paths.
- **Moving data between members: git only, with no artifact store (DEC-13).**
  - *Share code, not files.* Each stage runs from a `make` command. A member who needs another stage's output rebuilds it on their own machine from the merged code. Examples: `make data`, `make views`, and BM25 retrieval, which are all quick on a laptop.
  - *Commit small outputs that are slow to rebuild.* Some files take hours to make but are small: the pools, which need the dense embeddings; the pilot's generated views, which need model calls; and the pilot records. The producer commits these under `results/pilot/data/` and `results/pilot/runs/` in the PR that delivers the handoff, and records the manifest hash in their status file. Consumers run `make pilot-inputs`, which copies `results/pilot/data/` into `$ODTR_DATA_ROOT`.
  - *Never commit large files.* Raw data, processed parquet, full views, embeddings, FAISS indexes, and retrieval caches stay on each machine.
  - Rule 10 lists the exception.
- **Artifacts are versioned by hash.** Views, caches, and pools are written with a manifest. A consumer records the hash it read in its own run manifest, so a stale artifact is detectable.
- **Compute schedule.** Once shared GPUs or a paid endpoint are in use, WS-C keeps a compute-schedule view on the GitHub Project board: who is running what, for how long, and at what cost. Large jobs (full-catalog generation, full run blocks) are announced at the sync before they start.
- **Run registry.** `report.py` generates the registry from `runs/*/manifest.json`: run ID, owner, config hash, status, and record count. Nobody edits it by hand. WS-D's analysis reads only runs whose manifest marks them complete.

---

## 6. Cadence

- **During the FP4 sprint (as in the FP3 sprint): a daily 10-minute check-in.** Each person says what merged, what's blocked, and what they deliver next. Review PRs within a few hours: a waiting PR blocks someone else's next step.
- **Twice-weekly sync, 20 minutes (after FP3).** Each person: what merged, what is blocked, which handoff they are waiting on. Decisions due that week are settled here.
- **Onboarding session at M1; integration sessions at M3 and M4.** Everyone present, running the pipeline together.
- **Async updates** through the status files (updated in every PR) and the GitHub Project board.

---

## 7. Critical path and handoffs

```
FP3 sprint (Nov 17–22, first priority): see §3. A scoped-down slice of M1–M4, with the pilot instead of the freeze.

M0  WS-0 bootstrap
M1  onboarding: contracts frozen (HO-0)
M2  WS-A: audit [GATE] → splits (HO-2) → static views (HO-3)
    WS-B: BM25 + dense retrieval on fixtures, then on real `d0`
    WS-C: local endpoint → runner → DEC-1 decided → endpoint on DEC-1 backend (HO-4)
    WS-D: scoring + statistics on synthetic logs
M3  selection track: E-B1 Part 1 → oracle pools (HO-6) → E-C1 → DEC-6 run (HO-10)
    views track:     generation (HO-7) → indexing + E-B1 Part 2 (HO-8)
    WS-D: E-D1 on real dev logs (HO-9)
M4  WS-A: `d_errfb` (HO-11) → WS-B: index it (HO-12)   |   pilot recheck on the DEC-1 backend
    WS-D: `make analyze` on real logs (HO-13) → freeze (HO-14), before the FP4 full runs
M5  full runs by block
M6  analysis and paper
```

The long poles are the DEC-1 compute decision (WS-C, due end of M2) and the data audit (WS-A). The integration owner starts on both during bootstrap, and they are handed over at onboarding.

### Handoff register

Every dependency between workstreams is one of these handoffs. IDs use the prefix HO so they are never confused with the hypotheses H1–H3. Workstream files refer to them by ID, and a producer records each one under **Delivered** in its status file when the PR that delivers it is merged.

| ID | Handoff | From | To | Due |
|---|---|---|---|---|
| HO-0 | Bootstrapped repo, frozen contracts, fixtures, stubbed pipeline | WS-0 | all | M1 |
| HO-1 | *Dropped*: no artifact store. Data moves through git (DEC-13, §5) | — | — | — |
| HO-2 | Processed data and splits with gold sets (S-1, S-2) | WS-A | WS-B, WS-C, WS-D | M2 |
| HO-3 | Static views, `d0` first (S-3) | WS-A | WS-B, WS-C | M2 |
| HO-4 | Inference endpoint on the DEC-1 backend, and `docs/serving.md` | WS-C | WS-A | end of M2 |
| HO-5 | Runner and run-matrix command usable by everyone | WS-C | WS-A, WS-B, WS-D | M3 |
| HO-6 | `d0` replication passed; oracle pools frozen for dev and test (S-5) | WS-B | WS-A, WS-C, WS-D | M3 |
| HO-7 | Generated views `d0_queries` and `dcon` (S-3) | WS-A | WS-B | M3 |
| HO-8 | All eight views indexed, retrieval cache and retrieved pools (S-4, S-5); `dfull` replication passed | WS-B | WS-A, WS-C, WS-D | end of M3 |
| HO-9 | Real dev run logs (S-6) | WS-C | WS-D | M3 |
| HO-10 | DEC-6 failures: `d0` prompt view, dev oracle pool, tuned prompt | WS-C | WS-A | end of M3 |
| HO-11 | `d_errfb` view (S-3) | WS-A | WS-B | M4 |
| HO-12 | `d_errfb` indexed, with retrieved pools | WS-B | all | M4 |
| HO-13 | `make analyze` working on real logs (S-7) | WS-D | all | M4 |
| HO-14 | Freeze: `configs/FROZEN.json` merged | team | all | end of M4 (after FP3) |

If a handoff is late, the receiver raises it at the next sync and comments on the producer's issue. Nobody builds someone else's handoff to get unblocked.

---

## 8. FP7 readiness

The FP7 walkthrough grades each member on the scripts they wrote and the project structure overall. To prepare:

- Every PR description explains what the code does and why, in plain language.
- Each member gives a 10-minute walkthrough of their workstream at the M4 integration session.
- Each member must be able to trace one query through the whole pipeline, from its view text to its row in a results table.
