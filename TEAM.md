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
| DEC-11 agentic scope | WS-0 (asks the instructor; team decides; parked until after FP3) |
| DEC-12 FP3 pilot scope | team |
| DEC-13 how data moves between members | team |

---

## 3. Milestones

The FP3 sprint comes first. After FP3, the deferred parts of M1–M4 continue. Map the weeks onto the FP4 due date once the team confirms it.

### FP3 sprint (November 17–23; compute-blocked work until November 30) — the current priority

**The team aims to finish FP3 by Monday, November 23.** That day the professor expects a progress report on everything completed. The official deadline was extended to November 30 (announced November 21): anything still waiting on compute by November 23 is named in the report and finished by November 30. The ACCESS allocation is requested, and the professor knows. FP3 asks for a working harness and a small pilot (`PLAN.md` Phase 9), not the full experiment or the freeze. Until FP3 is submitted, everyone works from the **FP3 sprint** section at the top of their workstream file. M1–M6 below still describe the full study. The sprint pulls a slice of M1–M4 forward and moves the rest to after FP3; nothing is dropped.

What FP3 needs:
- Contracts reviewed and frozen, including the new `pilot` split (HO-0).
- Real data, the splits, and the `pilot` split: 30 dev queries, 10 per category.
- The six static views for the whole catalog. `d0_queries` and `dcon` only for the tools in the pilot pools (the Rule 8 pilot exception).
- BM25 and Qwen3-Embedding-0.6B over the static index views, plus retrieved and oracle pools for dev.
- The selector client, parser, and runner, against local Ollama (Qwen3-8B and Qwen3-1.7B, 4-bit), plus a small Gemini check.
- Scoring on the pilot records, a hand-check of 20 records, and `docs/pilot.md`.
- A README that explains how to run each condition. The report as a PDF, and the repo as a zip with sample records in `results/pilot/`.

What waits until after FP3:
- the Tool-REX replication gate (E-B1) and Tool-Embed-0.6B;
- full-catalog generation, prompt tuning (E-C1), the DEC-6 run, and `d_errfb`;
- the bootstrap, McNemar, fixed/broken, decomposition, and trend analyses;
- the GPU backend (DEC-1) and the freeze.

**Sprint handoffs.** These use the same IDs as the register in §7, scoped down for FP3. Record them under Delivered as "HO-n (FP3 scope)"; the full version is still owed later.

The due dates below are the original ones and have slipped; the aim was everything by Mon 23, with compute-blocked work by November 30. GPU jobs run on NCSA Delta, submitted by Akshay (DEC-1). Status as of Thu 26 (WS-0 keeps this column current; each owner's `docs/status/` file has the details).

| Due | Handoff | From → to | FP3 scope | Status (Thu 26) |
|---|---|---|---|---|
| Wed 18 | HO-0 | WS-0 → all | contracts reviewed by all four, `pilot` split added, frozen | Merged (PR #9): `pilot` split, S-6 review, LF line endings. "Frozen" means agreed for FP3; the hash freeze is HO-14 |
| Wed 18 | HO-4 | WS-C → WS-A | local Ollama endpoint and `docs/serving.md` (used for generation) | Merged (PR #9). Delta vLLM entries in progress on `ws-c/integration-fixes` |
| Wed 18 | HO-2 | WS-A → all | processed data; `dev`, `test`, `api_subset`, and `pilot` splits | On main; `make data` writes all four splits, `pilot` with 30 queries |
| Thu 19 | HO-3 | WS-A → WS-B, WS-C | the six static views, whole catalog | On main |
| Thu 19 | HO-5 | WS-C → all | runner working against Ollama; pilot run configs | Merged (PR #9). End-to-end run on real data done 2026-11-26; two fixes (prompt cut-off, signature names) on `ws-c/integration-fixes` |
| Thu 19 | pilot tool list | WS-B → WS-A | IDs of the tools in the pilot queries' pools (BM25 first, dense when ready), so generation can start | v1 on main (424 tools, BM25 pools). v2 after the Qwen3 and oracle pools |
| Fri 20 | HO-6 + HO-8 | WS-B → WS-A, WS-C, WS-D | dev oracle pools (frozen) and dev retrieved pools for the static index views, committed to `results/pilot/`; no replication gate | BM25 part on main (5 dev pools). Qwen3 embeddings for all 5 views: Akshay runs them on Delta and sends WS-B the cache; WS-B then builds the Qwen3 pools and the oracle |
| Fri 20 | HO-7 | WS-A → WS-C | `d0_queries` and `dcon` for the pilot tools, committed to `results/pilot/` | Not started. WS-A to connect `views generate` to the endpoint and read `pilot_tools.json`; Akshay then runs it on Delta |
| Sat 21 | HO-9 | WS-C → WS-D | pilot records in `results/pilot/runs/` | Waiting on HO-6 + HO-8, HO-7 and the Delta job scripts |
| Sat 21 | HO-13 | WS-D → all | `make analyze` on the pilot records, pilot tables, `docs/pilot.md` | Code merged (PRs #10–#12); works on the 2026-11-26 test records. Waiting on HO-9 |

**Mon 23.** Everything is done by then if possible. Each owner lists what is done and what is still open; anything open because of compute is named as such and finished by November 30. Nothing is cut from the pilot. (This replaces the earlier Friday cutoff.)

**Who runs the pilot.** WS-C runs every pilot run on one machine, following the README. If WS-C's laptop has less than 16 GB of RAM, the member with the most RAM runs the same commands.

**Report sections** (proposed; the team names the person who assembles the PDF):

| Section | Writer |
|---|---|
| GitHub link, changes since FP2, system and conditions (with the architecture diagram, model IDs, settings) | WS-C / WS-0 |
| Tasks and data | WS-A |
| Retrieval and pools | WS-B |
| Logging and metrics; pilot results | WS-D |
| Readiness assessment | everyone, 2–3 lines each |
| Plan for FP4 (runs, time, cost, dates) | WS-C and WS-D |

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

Each owner submits and monitors their own block of the run matrix on the shared allocation:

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

- **During the FP3 sprint: a daily 10-minute check-in.** Each person says what merged, what's blocked, and what they deliver next. Review PRs within a few hours: a waiting PR blocks someone else's next step.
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
