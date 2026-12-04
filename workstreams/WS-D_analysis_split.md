# WS-D — Scoring, analysis, and decoupled views

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You define what a run record is, turn records into every number in the paper, and own the study's intervention: the 2×3 split experiment (RQ3). Because your library is used for everyone's results, its correctness is tested harder than anything else in the repo.

**Files you own**: `docs/status/WS-D.md`, `src/odtr/analysis/` (`scoring.py`, `stats.py`, `report.py`), `results/`, `docs/pilot.md`, and tests for these modules. The run-record schema is in `contracts.py` (joint, protected); the record writer is in WS-C's `selection.py`.

**Seams you produce**: S-7 (tables and figures). You co-own the S-6 record schema with WS-C, since your analysis depends on every field in it.
**Seams you consume**: S-4 from WS-B, S-6 records from WS-C's runner.

**Decisions you own**: DEC-10 (trace hosting).

## FP4 sprint — do this first

FP4 is due Wednesday, December 16; the team aims to finish by Friday, December 11. Code is complete by Sunday, December 6. Until FP4 is submitted, this section takes priority over the milestone tasks below. Dates, handoffs, compute budget and the cut order: `TEAM.md` §3. FP3 is done: HO-13 (FP3 scope) and `docs/pilot.md` are in `docs/status/WS-D.md`.

| Date | Task | Done when |
|---|---|---|
| Sat 5 | **`src/odtr/analysis/stats.py`:** paired bootstrap (10,000 resamples, seeded, 95% CIs), exact McNemar, fixed/broken counts, the three-term decomposition, Spearman trend; the 15 `todo` tests pass. Give each synthetic condition its own seed first (`docs/status/WS-D.md`) | Tests pass |
| Sun 6 | **Tables and figures in `report.py`:** H1 view effects, H2 size effects, the H3 2×3 table with prompt tokens, fixed/broken, the Acc_orc − Acc_ret gap, and Acc_orc reported separately for injected and naturally retrieved gold (`docs/pilot.md` §5). `make analyze` writes them all on synthetic test-split logs. Decide DEC-10 (where the raw FP4 traces are released) | `make analyze` runs on synthetic logs → code complete |
| Mon 7–Tue 8 | **E-D1:** the statistics on the first real dev logs (WS-C's E-C1 and DEC-6 runs). Estimate the smallest detectable difference in Acc_orc at n = 600 and tell the team before the freeze | Number reported at the daily check-in |
| Wed 9 | Freeze sign-off (HO-14). **E-D2:** the four split cells (DEC-3 pool) in the FP4 blocks are checked | Signed in the PR |
| Thu 10 | `make analyze` on the test runs as they complete → **HO-13**. Set up the trace release (DEC-10) | Every table and figure regenerates from the logs |
| Thu 10–Fri 11 | H3 results, the decomposition and trend results, analysis methods; lead the Discussion and integrate the Overleaf paper | Draft complete |

**FP4 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| E-D1 | dev logs from E-C1 and the DEC-6 run | WS-C | Synthetic logs with realistic variance |
| HO-13 on the test runs | the full runs | all blocks | Synthetic test-split logs |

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
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-D_analysis_split.md. You are working on WS-D only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-D.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP4 sprint" section of your workstream file: it takes priority over the milestone tasks until FP4 is submitted.
