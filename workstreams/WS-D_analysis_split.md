# WS-D — Scoring, analysis, and decoupled views

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You define what a run record is, turn records into every number in the paper, and own the study's intervention: the 2×3 split experiment (RQ3). Because your library is used for everyone's results, its correctness is tested harder than anything else in the repo.

**Files you own**: `docs/status/WS-D.md`, `src/odtr/analysis/` (`scoring.py`, `stats.py`, `report.py`), `results/`, `docs/pilot.md`, and tests for these modules. The run-record schema is in `contracts.py` (joint, protected); the record writer is in WS-C's `selection.py`.

**Seams you produce**: S-7 (tables and figures). You co-own the S-6 record schema with WS-C, since your analysis depends on every field in it.
**Seams you consume**: S-4 from WS-B, S-6 records from WS-C's runner.

**Decisions you own**: DEC-10 (trace hosting).

## Dependencies

Handoff IDs (HO-0 to HO-14) refer to the register in `TEAM.md` §7. Before each task, check that every handoff it needs is listed under **Delivered** in the producer's status file in `docs/status/`. If one is missing, warn the human, name the handoff and its owner, and use only the fallback listed here. Never build the missing piece yourself.

**What you need from others**

| Your task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 bootstrapped repo, frozen contracts | WS-0 | — |
| Scoring and statistics (M2) | nothing beyond HO-0 | — | Build and test entirely on synthetic logs |
| Retrieval-stage analyses: fixed/broken at retrieval, decomposition (M2–M3) | HO-8 retrieval cache (S-4) | WS-B | Use synthetic retrieval caches that match S-4 |
| E-D1 statistics dry run (M3) | HO-9 real dev logs | WS-C | Run on synthetic logs with realistic variance |
| Pilot report (M4) | pilot runs from WS-A, WS-B, and WS-C | WS-A, WS-B, WS-C | Prepare the report generator on synthetic logs |
| E-D2 split cells (M5) | HO-5 runner, HO-8 pools for `d0` and `dfull` on the DEC-3 retriever, HO-14 freeze | WS-C, WS-B, team | Prepare run configs only; do not write a runner |
| M6 cross-cutting analysis | all M5 blocks complete | WS-A, WS-B, WS-C | Analyze blocks as they finish |

**What others need from you**: HO-13 (all, M4). Everyone's results depend on it, so the library must be working on synthetic logs by the end of M2.

## Tasks by milestone

### M1 — Onboarding
- Review the draft S-6 record and run manifest in `src/odtr/contracts.py` together with WS-C, and the S-7 output formats. Check that every field the analysis needs (`PLAN.md` Phases 7–8) is present. Request any changes before the contracts are frozen.

### M2 — Components on fixtures
- First, write a synthetic-log generator: given a known effect size per condition, it produces records that validate against S-6. All analysis tests use it, so you never wait for real runs.
- Scoring: Acc_orc, Acc_ret, parse-failure rate, mean prompt tokens, from records only.
- Statistics: paired bootstrap (10,000 resamples, seeded, 95% CIs), exact McNemar, fixed/broken counts at each stage, the three-term decomposition (test that the terms sum exactly), Spearman trend.
- Table and figure generators for H1, H2, H3, fixed/broken, and the Acc_orc − Acc_ret gap.
- Test every function on synthetic logs where the right answer is known.
- Generate the run registry from `runs/*/manifest.json` in `report.py`, and check that analysis reads only runs whose manifest marks them complete.

### M3 — Integration on real data
- **E-D1 (statistics dry run)**: run the full analysis on the first real dev logs. Estimate the smallest detectable difference in Acc_orc at n=600 from the observed dev variance, and report it to the team. If expected effects look smaller than that, the team needs to know before the freeze, not after.

### M4 — Pilot and freeze (FP3)
- Write `docs/pilot.md` from the pilot runs: Recall@10 and Acc_orc per view, fixed/broken counts, parse failures, tokens, and wall-clock time and compute cost per run (for budgeting M5).

### M5 — Full runs
- **E-D2 (2×3 split experiment, H3)**: the four split cells (index ∈ {d0, dfull} × prompt ∈ {d0, dfull, dcon}, minus the two unified cells WS-B already runs) on the DEC-3 retriever's pool, for Qwen3-1.7B, 4B, and 8B, test split. 2,400 calls per selector.
- Optional **E-D3**: the StableToolBench execution subset, if time allows.
- Resolve DEC-10 and set up the trace release.

### M6 — Analysis and paper
- Write the analysis methods (statistics, decomposition), the H3 results (Acc_ret and prompt tokens for all six cells vs every unified condition, including unified `dcon`), the cross-cutting decomposition and trend results, and lead the Discussion.
- Integrate the paper. The Introduction and Related Work come from Akshay.

## Experiments you own

**E-D1 — Statistics dry run.** Detects an underpowered design before it is too late to change.

**E-D2 — Decoupled views (H3).** The intervention result: does giving each reader its own text avoid the trade-off?

**E-D3 (optional) — Execution subset.** Whether selection effects carry through to task pass rate.

## Done when
- `make analyze` regenerates every table and figure from registered logs, deterministically.
- All statistics functions pass synthetic-log tests.
- E-D2 complete; H3 and Discussion drafted; traces released.

## Kickoff prompt for Claude Code
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-D_analysis_split.md. You are working on WS-D only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-D.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped: start with the M1 tasks, then replace the stub in your module with the real implementation.
