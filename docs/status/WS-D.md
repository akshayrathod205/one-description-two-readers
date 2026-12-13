# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-12-13 by Ackshay (Claude Code session, FP4: study tables)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-13 (FP3 scope)**, merged in PR #27 (2026-11-30): `make analyze` on the pilot records (HO-9).
  - Outputs in `results/pilot/`: `run_registry.csv`, `scores.csv`, `pilot_scores.csv`, `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`, and `metric_check.csv` (20 records, gold names filled in).
  - 46 complete runs, 1,380 records. `odtr contracts check --runs results/pilot/runs --results results/pilot`: 140 seam files valid.
  - To reproduce: `make pilot-inputs` and `make analyze RUNS=results/pilot/runs OUT=results/pilot`, both with `ODTR_DATA_ROOT` set. The sheet is never rewritten.
  - `docs/pilot.md` filled in from these tables (FP3 cleanup PR, 2026-11-30); metric check 20/20 (Ganesh).
- Earlier: analysis skeleton (PR #10), synthetic logs and scoring (PR #11), pilot outputs (PR #12).
- **`src/odtr/analysis/stats.py`**, merged to main (2026-12-13): paired bootstrap CIs (10,000 resamples, seeded; numpy-style percentiles, the same as WS-B's retrieval CIs), exact McNemar, fixed/broken counts, the three-term decomposition, ranks and Spearman. 19 tests.

## In progress
- **The FP4 study tables, branch `ws-d/fp4-tables`: done, awaiting PR.** This is the code for HO-13 (full); only the test runs are missing.
  - `src/odtr/analysis/tables.py` (new) computes each table from the records. `report.write_study_tables` writes `<table>.csv` (S-7 columns) and `<table>.md`, and `make analyze` now calls it.
  - Tables:
    - `view_effects` (H1): ΔAcc_orc, ΔAcc_ret and ΔRecall@10 against `d0`, with 95% bootstrap CIs and McNemar p;
    - `length_control`: `dfull` against `d0_pad`;
    - `size_effects` (H2): ΔAcc_orc on the API subset's queries, for every selector;
    - `split_grid` (H3): Acc_ret and prompt tokens for the six cells, and each split cell against every unified condition on its retriever;
    - `fixed_broken` at retrieval, oracle selection and end to end;
    - `decomposition`; `trend` (Spearman); `gap` (Acc_orc − Acc_ret);
    - `injected` (Acc_orc on injected vs naturally retrieved gold).
  - Synthetic generator: a `split` option (test, `api_subset`; query IDs no longer depend on the split, so the API subset's queries are test queries) and `n_injected` for oracle pools. `DEFAULT_CONDITIONS` now has every kind of comparison.
  - Tests: 15 in `tests/test_tables.py`, every expected value worked out by hand from the generator's rules; 4 more in `tests/test_report.py` (markdown layout, file names, `analyze` writes everything).
  - Checked on the 46 pilot runs (1.3 s; the injected/retrieved split matches the November findings) and on a synthetic grid of FP4 size (99 Qwen runs × 600 queries plus 33 Gemini runs × 201): `analyze` takes 64 s.
- **Next:** E-D1, DEC-10, the freeze sign-off, HO-13 on the test runs, and the paper sections. Figures: draw them in Overleaf (pgfplots) from the table CSVs, so no plotting dependency is needed.

## Blocked
- **E-D1** (smallest detectable difference at n = 600) needs WS-C's E-C1 dev logs (`runs_tune/r1`, 1.7B and 8B, oracle `d0` and `dfull`), which are on Delta, not in the repo: ask Akshay for the archive. Fallback: the pilot records (real, but only 30 queries).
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
