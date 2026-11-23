# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-11-22 by Ackshay (Claude Code session, FP3 slice 1)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. HO-13 (FP3 scope) is not started: the skeleton below is the first step.

## In progress
- **FP3 slice 1, branch `ws-d/fp3-scoring`: done, awaiting PR.**
  - `src/odtr/analysis/synthetic.py` works. Synthetic S-6 runs with known answers pass `odtr contracts check`, the same seed writes byte-identical files, and `odtr synthetic generate` followed by `make analyze` runs.
  - Every per-run metric in `src/odtr/analysis/scoring.py` works: accuracy, Recall@10, MRR, A_hit, latency, tokens, wall-clock, per category, per-query correctness and hits, and `pilot_scores`.
  - All tests in `tests/test_scoring.py` and `tests/test_synthetic.py` pass.
- **Still skeleton** (`todo` tests, 25 left):
  - `src/odtr/analysis/report.py` pilot outputs (slice 2, FP3);
  - `src/odtr/analysis/stats.py` (after FP3).

## Blocked
- **Pilot tables on real data and `docs/pilot.md`**: waiting on HO-9 (WS-C), the pilot records in `results/pilot/runs/`, which wait on HO-6 + HO-8 (WS-B) and HO-7 (WS-A). Fallback: build and test on synthetic logs (`synthetic.py`).
- HO-0 (WS-0) is merged to main (PR #9), but `docs/status/WS-0.md` doesn't list it under Delivered yet. Building against the contracts on main.

## Done (internal, not handoffs)
- Read the whole repo and the FP3 assignment.
- Analysis skeleton merged to main (PR #10): signatures, formulas, and tests with hand-computed answers for `scoring.py`, `stats.py`, `synthetic.py`, `report.py`, and the `docs/pilot.md` outline.
- FP3 slice 1 (`synthetic.py` and the `scoring.py` metrics) on `ws-d/fp3-scoring`, see In progress.

## Notes for next session
- Next, FP3 slice 2 in `report.py`: `pilot_table`, `markdown_table`, the metric-check functions, the estimates, and `write_pilot_outputs`. Then call `write_pilot_outputs` from `analyze` (the TODO there). Done when `make analyze` on `odtr synthetic generate` output writes the pilot tables. `stats.py` waits until after FP3.
- Synthetic runs reuse one shuffle per seed, so with the same seed, conditions put their errors and correct answers on overlapping queries. That is fine for the known-answer tests. Before using synthetic logs for the paired statistics after FP3, give each condition its own seed, or the McNemar and bootstrap tests will see unrealistically correlated runs.
- **S-6 and S-7 review for HO-0 is still owed to WS-0.** Points to raise:
  - `contracts check` validates only `scores.csv` and `run_registry.csv`. The pilot outputs (`pilot_scores.csv`) use the same `ResultRow` columns but are not checked unless S-7's seam list in `contracts.py` grows (all-member sign-off).
  - Otherwise, S-6 has every field the pilot metrics need: `gold_ranks` (Recall@10, MRR), `latency_s`, tokens, `started_at`/`finished_at`, `error`, `parse_failure`, `category`.
- The metric-check sheet is never overwritten, because a person fills it in by hand.
- FP4 cost: take prices from the provider's page on the day and cite it (Rule 9); none are in the code.
