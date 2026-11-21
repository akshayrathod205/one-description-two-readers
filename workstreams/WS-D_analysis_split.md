# WS-D — Scoring, analysis, and decoupled views

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You define what a run record is, turn records into every number in the paper, and own the study's intervention: the 2×3 split experiment (RQ3). Because your library is used for everyone's results, its correctness is tested harder than anything else in the repo.

**Files you own**: `docs/status/WS-D.md`, `src/odtr/analysis/` (`scoring.py`, `stats.py`, `report.py`), `results/`, `docs/pilot.md`, and tests for these modules. The run-record schema is in `contracts.py` (joint, protected); the record writer is in WS-C's `selection.py`.

**Seams you produce**: S-7 (tables and figures). You co-own the S-6 record schema with WS-C, since your analysis depends on every field in it.
**Seams you consume**: S-4 from WS-B, S-6 records from WS-C's runner.

**Decisions you own**: DEC-10 (trace hosting).

## FP3 sprint — do this first

The team aims to finish FP3 by Monday, November 23, when the professor expects a progress report on everything completed. The official deadline is now November 30: anything still waiting on compute by November 23 is named in the report and finished by November 30. Until it is submitted, this section takes priority over the milestone tasks below, which resume after FP3. Pilot spec: `PLAN.md` Phase 9. Handoff dates: `TEAM.md` §3.

| Day | Task | Done when |
|---|---|---|
| Wed 18 | Review S-6 with WS-C, and S-7, in `src/odtr/contracts.py`. Check that every field FP3 lists is present: task ID, condition, trial ID, model and configuration, final output, errors, timestamps, tokens | You've told WS-0 "OK" or listed changes |
| Wed 18 | Synthetic-log generator (records that validate against S-6, with known answers) | Generator tests pass |
| Thu 19 | Pilot scoring per run from records only (note: until ToolEQ is released, each gold set is the labeled tool alone, audit Q4): records, errors, parse failures, Acc_orc or Acc_ret, Recall@10 on the pilot queries (from `gold_ranks`), mean prompt tokens, mean latency, wall-clock. Tested on synthetic logs | Scoring tests pass with known answers |
| Thu 19 | Pilot tables in `report.py`: one table per block (unified, oracle, split), one row per condition and selector. An FP4 estimate: calls × measured time and cost per call | `make analyze` on synthetic logs writes the tables |
| Fri 20 | Metric check: a seeded sample of 20 records across conditions, written as a sheet a person fills in (raw output, parsed tool, correct?). Start on the first real records | The sheet is ready |
| Sat 21 | `make analyze RUNS=results/pilot/runs OUT=results/pilot` on the real records → **HO-13 (FP3 scope)**. Finish the metric check. Write `docs/pilot.md` and the report sections "Logging and metrics" and "Pilot results". Collect everyone's readiness lines | Drafts are in the shared report |

**Deferred until after FP3, not dropped:**
- the bootstrap, McNemar, fixed/broken counts, decomposition, and trend analyses, and the H1–H3 tables;
- E-D1 and E-D2;
- DEC-10.

**FP3 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 (FP3 scope) frozen contracts | WS-0 | Build against the draft contracts and fixtures; expect small changes |
| Pilot tables and `docs/pilot.md` | HO-9 (FP3 scope) pilot records | WS-C | Build and test everything on synthetic logs |

## Dependencies

Handoff IDs (HO-0 to HO-14) refer to the register in `TEAM.md` §7. Before each task, check that every handoff it needs is listed under **Delivered** in the producer's status file in `docs/status/`. If one is missing, warn the human, name the handoff and its owner, and use only the fallback listed here. Never build the missing piece yourself.

**What you need from others**

| Your task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 bootstrapped repo, frozen contracts | WS-0 | — |
| Scoring and statistics (M2) | nothing beyond HO-0 | — | Build and test entirely on synthetic logs |
| Retrieval-stage analyses: fixed/broken at retrieval, decomposition (M2–M3) | HO-8 retrieval cache (S-4) | WS-B | Use synthetic retrieval caches that match S-4 |
| E-D1 statistics dry run (M3) | HO-9 real dev logs | WS-C | Run on synthetic logs with realistic variance |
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

### M4 — Error-feedback view and freeze (after FP3)
- Add the fixed/broken counts to `docs/pilot.md`, and the pilot recheck on the DEC-1 backend. Update the M5 budget (wall-clock and compute cost per run) from those numbers.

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
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-D_analysis_split.md. You are working on WS-D only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-D.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP3 sprint" section of your workstream file: it takes priority over the milestone tasks until FP3 is submitted.
