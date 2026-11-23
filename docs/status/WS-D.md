# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-11-22 by Ackshay (Claude Code session, FP3 slice 2)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. HO-13 (FP3 scope) is delivered when `make analyze` runs on the real pilot records. All its code is in place once slice 2 merges; only HO-9 is missing.

## In progress
- **FP3 slice 2, branch `ws-d/fp3-report`: done, awaiting PR.** The pilot outputs in `src/odtr/analysis/report.py` work, and `analyze` now writes them.
  - `make analyze RUNS=<dir> OUT=<dir>` writes `pilot_scores.csv`, `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`, and `metric_check.csv`.
  - The sheet is written once and never overwritten. It is skipped when the runs have fewer than 20 records.
  - Gold tool names come from the `d0` view when `ODTR_DATA_ROOT` is set; without it the column is empty and `analyze` still runs on logs alone.
  - `estimate_hours(n_calls, seconds_per_call)` takes the pilot's wall-clock time per call, not mean latency (see the note below). `estimate_cost_usd` takes prices as arguments (Rule 9).
  - `docs/pilot.md` §4 and §7 say how to fill in the sheet, get the agreement, and make the FP4 estimate.
- **Still skeleton**: `src/odtr/analysis/stats.py` (15 `todo` tests), after FP3.

## Blocked
- **Pilot tables on real data, the metric check, and `docs/pilot.md`**: waiting on HO-9 (WS-C), the pilot records in `results/pilot/runs/`, which wait on HO-6 + HO-8 (WS-B) and HO-7 (WS-A). Fallback: everything runs on synthetic logs (`odtr synthetic generate`).
- HO-0 (WS-0) is merged to main (PR #9), but `docs/status/WS-0.md` doesn't list it under Delivered yet. Building against the contracts on main.

## Done (internal, not handoffs)
- Read the whole repo and the FP3 assignment.
- Analysis skeleton merged to main (PR #10).
- FP3 slice 1 merged to main (PR #11): `synthetic.py` and every per-run metric in `scoring.py`.
- HO-0 sign-off for WS-0 drafted (2026-11-22): OK for FP3, with two non-blocking notes (below). Ackshay sends it.
- Draft of the FP3 report section "Logging and metrics" written, for the shared report. Its `[pilot]` placeholders are filled in from the real records.

## Notes for next session
- When HO-9 lands: `make analyze RUNS=results/pilot/runs OUT=results/pilot` (with `ODTR_DATA_ROOT` set in `.env`, so the sheet has gold names). Then a person fills in the metric-check sheet, and `docs/pilot.md` and the report's "Pilot results" section get written from the generated files. List HO-13 (FP3 scope) under Delivered once that is merged.
- Time estimates: the runner sends several calls at once (4 by default) and times each one while others are in flight, so `latency_s` includes queueing on a backend that serves one request at a time. Use `wall_clock_s / n_records` per run for the FP4 estimate. Raised with WS-C in the HO-0 sign-off.
- `contracts check` validates only `scores.csv` and `run_registry.csv` under `results/`. `pilot_scores.csv` has the same `ResultRow` columns and is validated when written, but not re-checked. Proposed adding a seam line at the HO-14 freeze (all-member sign-off).
- Synthetic runs reuse one shuffle per seed, so with the same seed, conditions put their errors and correct answers on overlapping queries. That is fine for the known-answer tests. Before using synthetic logs for the paired statistics after FP3, give each condition its own seed, or the McNemar and bootstrap tests will see unrealistically correlated runs.
- FP4 cost: take prices from the provider's page on the day and cite it (Rule 9); none are in the code.
