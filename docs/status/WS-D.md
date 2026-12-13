# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-12-13 by Ackshay (Claude Code session, FP4: E-D1)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-13 (FP3 scope)**, merged in PR #27 (2026-11-30): `make analyze` on the pilot records (HO-9).
  - Outputs in `results/pilot/`: `run_registry.csv`, `scores.csv`, `pilot_scores.csv`, `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`, and `metric_check.csv` (20 records, gold names filled in).
  - 46 complete runs, 1,380 records. `odtr contracts check --runs results/pilot/runs --results results/pilot`: 140 seam files valid.
  - To reproduce: `make pilot-inputs` and `make analyze RUNS=results/pilot/runs OUT=results/pilot`, both with `ODTR_DATA_ROOT` set. The sheet is never rewritten.
  - `docs/pilot.md` filled in from these tables (FP3 cleanup PR, 2026-11-30); metric check 20/20 (Ganesh).
- Earlier: analysis skeleton (PR #10), synthetic logs and scoring (PR #11), pilot outputs (PR #12).
- **`src/odtr/analysis/stats.py`**, merged to main (2026-12-13): paired bootstrap CIs (10,000 resamples, seeded; numpy-style percentiles, the same as WS-B's retrieval CIs), exact McNemar, fixed/broken counts, the three-term decomposition, ranks and Spearman. 19 tests.
- **The FP4 study tables**, merged to main (2026-12-13): the code for HO-13 (full). `src/odtr/analysis/tables.py` computes, and `make analyze` writes as `.csv` and `.md`:
  - `view_effects` (H1), `length_control`, `size_effects` (H2), `split_grid` (H3);
  - `fixed_broken`, `decomposition`, `trend`, `gap`, `injected`.
  - About 64 s on a synthetic grid of FP4 size; HO-13 is delivered once it runs on the test runs.

## In progress
- **E-D1 (statistics dry run), branch `ws-d/fp4-ed1`: done, awaiting PR.**
  - **Outputs re-parsed with the current parser (DEC-9)**, as Akshay asked (2026-12-13): the r1 runs predate the return-type fix.
    - `scoring.reparse` uses WS-C's own `parse_output` and `disambiguate`, and never rewrites the run files.
    - Tool names come from a full-catalog `d0` view built locally (README raw-data step, `make data views`). Its `d0` and `dfull` views, `splits/dev.jsonl` and `pools/oracle/dev.jsonl` match the SHA-256 hashes in the runs' manifests byte for byte. Only `pools/oracle/MANIFEST.json` differs: the local copy predates the test pools being added, and its dev pool file matches.
    - The re-parse reproduces Akshay's counts: parse failures 14 → 6 per run (8B) and 13–14 → 9 (1.7B), with no already-parsed answer changed. Correct answers: 8B 115 → 121 (`d0`) and 120 → 126 (`dfull`); 1.7B 93 → 94 and 94 → 95.
    - **The flips do not change** (1.7B: 12 fixed, 11 broken; 8B: 9 fixed, 4 broken). The re-parsed answers are the same queries in both views, so the E-D1 numbers are the same as logged.
    - Akshay's second caveat is followed: r1 8B `d0` is not paired with the DEC-6 rerun (the card cap changes 20 of 300 pools); only `d0` and `dfull` within r1 are paired.
  - **Result** (`results/ed1/ed1.md`), from WS-C's E-C1 r1 runs (dev, 300 queries, oracle `d0` against `dfull`):

    | Selector | ΔAcc_orc on dev (95% CI), McNemar p | Queries that flip | Smallest detectable ΔAcc_orc at n = 600 (exact / approx.) |
    |---|---|---|---|
    | Qwen3-1.7B | +0.003 (−0.030, +0.033), p = 1 | 7.7% | 0.033 / 0.032 |
    | Qwen3-8B | +0.017 (−0.007, +0.040), p = 0.27 | 4.3% | 0.025 / 0.024 |

  - **Meaning:** on the test split, a view's effect on Acc_orc must be about 2.5 points (8B) to 3.3 points (1.7B) for McNemar to find it 80% of the time at the 5% level. The 8B's dev effect of `dfull` (+1.7 points) is below that, so a null result on test would not mean "no effect".
  - **Caveats:**
    - one view pair only (`d0`/`dfull`), and the other views may flip more or fewer queries;
    - dev, not test;
    - the runs predate the DEC-9 card cap (20 of 300 dev pools); the parser fix is handled by the re-parse;
    - the E-C1 runs were made from a working tree with uncommitted changes (`git_dirty: true`);
    - no correction for multiple comparisons, which would raise these numbers.
  - Code:
    - `stats.mcnemar_power`, `minimum_detectable_difference` (exact, by bisection on the binomial power) and `approx_minimum_detectable_difference` (normal approximation);
    - a `sensitivity` study table, so `make analyze` also gives the flip rate and detectable difference on the test runs;
    - `scoring.reparse`;
    - `odtr report ed1 --runs <dir> --out <dir> [--n 600] [--reparse | --as-logged]`.
  - Tests:
    - 7 in `tests/test_stats.py` (power worked out by hand for 6 queries);
    - 4 in `tests/test_scoring.py` (re-parse);
    - 2 in `tests/test_tables.py`;
    - 3 in `tests/test_report.py`.
  - The input runs are committed in `results/ed1/runs/` (1.5 MB, 12 seam files valid). To reproduce: build the data (README, "Get the raw data", then `make data views`), then run `uv run odtr report ed1 --runs results/ed1/runs --out results/ed1` with `ODTR_DATA_ROOT` set. Akshay's archive also holds the DEC-6 rerun (`runs_dec6`), which is not used: it is the same condition as the E-C1 8B `d0` run, after the card cap.
  - Local setup (Ackshay's machine): the data root is the repo's ignored `data/` folder. It holds the raw data (pinned revisions), the processed data, the splits (`sha256:4001767e…` with the `pilot` split; the README's `a206f565…` predates it) and all six static views, plus the pilot pools and generated views from `make pilot-inputs`.
- **Next:** DEC-10, the freeze sign-off, HO-13 on the test runs, and the paper sections. Figures: draw them in Overleaf (pgfplots) from the table CSVs, so no plotting dependency is needed.

## Blocked
- **HO-13 (full)** needs the FP4 test runs (after the HO-14 freeze; cutoff Tue Dec 15 morning, DEC-15). Fallback: synthetic test-split logs.

## Done (internal, not handoffs)
- Read the whole repo and the FP3 assignment.
- HO-0 sign-off for WS-0 drafted (2026-11-22).
- Drafts for the FP3 report: the section "Logging and metrics", and the progress report (submitted 2026-11-23).
- `report.load_tool_names` reads names from any view in the data root (PR #27), since the pilot data root holds only the generated views.

## Pilot findings (2026-11-30), for the paper's caveats
All numbers come from `results/pilot/`. With n = 30, one query is 0.033, so view differences of 1–2 queries are noise.
- **All conditions ran:** 46/46 complete, no failed calls, 57 parse failures (4%), and 1 output cut at `max_tokens` (8B, `unified/dfull/qwen3-emb`).
- **Retrieval is the bottleneck.** Recall@10 is 0.37–0.43. The Qwen3 selectors are right 67–82% of the time when retrieval finds the gold tool (A_hit, unified `d0`), so Acc_ret is 0.23–0.33.
- **Acc_orc is low (0.33–0.47) because of injected gold tools.** In 18 of the 30 oracle pools the gold tool was injected (the dense `d0` ranking missed it). On those 18 queries, accuracy is 1/18 (8B), 3/18 (1.7B), and 6/18 (Gemini). On the other 12, it is 0.67–0.75. Report Acc_orc separately for injected and naturally retrieved gold.
- **RQ1 check:** no view lowered Acc_orc relative to `d0` for either Qwen3 selector, and the Recall@10 changes are +0 to +1 query.
- **Parse failures, 57:** 29 named a tool whose name two candidates shared (fixed by WS-C before FP4: DEC-9 step 4, `name [1]`, `name [2]`); 22 said no tool fits; 6 named no candidate.
- **Prompts:** BM25 pools are longer than dense pools (`d0` 4,299 vs 3,223 prompt tokens; `dfull` 6,296 vs 3,660). `dcon` gives the shortest oracle prompts (2,895).
- **Time:** on vLLM, mean `latency_s` is about 13 times the wall-clock time per call (8B `unified/d0/bm25`: 9.6 s vs 0.71 s), so FP4 time comes from `wall_clock_s / n_records`.

## Notes for next session
- **Synthetic logs are for known-answer tests only, never for power.** All conditions share one shuffle per seed, so their outcomes overlap as the docstring rules say: with the same error and parse-failure counts, the correct sets are nested (broken = 0, fixed = the difference). That makes fixed/broken and McNemar exactly predictable in tests. Per-condition seeds were considered and rejected: they would make conditions independent, which is no more realistic (real views change only a few queries) and loses the known answers. E-D1 uses real logs. This replaces the earlier note, also copied into the FP4 table of `workstreams/WS-D_analysis_split.md` ("Give each synthetic condition its own seed first"); that file is WS-0's to update.
- `contracts check` validates only `scores.csv` and `run_registry.csv` under `results/`. The new result tables use the same `ResultRow` columns and are validated when written, but not re-checked. A seam line would need the all-member sign-off.
- Figures: no plotting library is a dependency. Proposed: write each figure's data as CSV and draw it in Overleaf with pgfplots, instead of adding matplotlib (an infra PR on the critical path).
- FP4 cost: take prices from the provider's page on the day and cite it (Rule 9); none are in the code.
