# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-11-22 by Ackshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. HO-13 (FP3 scope) is not started: the skeleton below is the first step.

## In progress
- **Analysis skeleton**, branch `ws-d/analysis-skeleton`. Every new function has a signature, a docstring with its formula, and a `NotImplementedError` body. The working parts are unchanged, so `make analyze` and the fixture pipeline still pass.
  - `src/odtr/analysis/scoring.py`: per-run pilot metrics (accuracy, Recall@10 and MRR from `gold_ranks`, A_hit, latency, tokens, wall-clock, per category, per-query correctness and hits, `pilot_scores`).
  - `src/odtr/analysis/stats.py` (new; after FP3): paired bootstrap CI, fixed/broken, exact McNemar, the three-term decomposition, ranks and Spearman.
  - `src/odtr/analysis/synthetic.py` (new): synthetic S-6 runs with known answers, and `odtr synthetic generate`.
  - `src/odtr/analysis/report.py`: per-block pilot tables, markdown tables, the 20-record metric-check sheet and its agreement, the FP4 time and cost estimate, `write_pilot_outputs`.
  - Tests with hand-computed answers in `tests/test_scoring.py`, `test_stats.py`, `test_synthetic.py`, `test_report.py`. 52 are marked `todo` (strict xfail on NotImplementedError); delete the mark on a test once its function works.
  - `docs/pilot.md`: outline only.

## Blocked
- **Pilot tables on real data and `docs/pilot.md`**: waiting on HO-9 (WS-C), the pilot records in `results/pilot/runs/`, which wait on HO-6 + HO-8 (WS-B) and HO-7 (WS-A). Fallback: build and test on synthetic logs (`synthetic.py`).
- HO-0 (WS-0) is merged to main (PR #9), but `docs/status/WS-0.md` doesn't list it under Delivered yet. Building against the contracts on main.

## Done (internal, not handoffs)
- Read the whole repo and the FP3 assignment.

## Notes for next session
- Implement in this order, for FP3: `synthetic.py`, then the scoring metrics, then `pilot_table`, `markdown_table`, the metric-check functions, the estimates, and `write_pilot_outputs`. Then call `write_pilot_outputs` from `analyze` (the TODO there). `stats.py` waits until after FP3.
- **S-6 and S-7 review for HO-0 is still owed to WS-0.** Points to raise:
  - `contracts check` validates only `scores.csv` and `run_registry.csv`. The pilot outputs (`pilot_scores.csv`) use the same `ResultRow` columns but are not checked unless S-7's seam list in `contracts.py` grows (all-member sign-off).
  - Otherwise, S-6 has every field the pilot metrics need: `gold_ranks` (Recall@10, MRR), `latency_s`, tokens, `started_at`/`finished_at`, `error`, `parse_failure`, `category`.
- The metric-check sheet is never overwritten, because a person fills it in by hand.
- FP4 cost: take prices from the provider's page on the day and cite it (Rule 9); none are in the code.
