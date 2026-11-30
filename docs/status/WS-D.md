# Status — WS-D (Scoring, analysis, and decoupled views)
Last updated: 2026-11-30 by Ackshay (Claude Code session, pilot analysis)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-13 (FP3 scope)**, on `ws-d/pilot-analysis` (true once merged): `make analyze` on the pilot records (HO-9).
  - Outputs in `results/pilot/`: `run_registry.csv`, `scores.csv`, `pilot_scores.csv`, `pilot_unified.md`, `pilot_oracle.md`, `pilot_split.md`, and `metric_check.csv` (20 records, gold names filled in).
  - 46 complete runs, 1,380 records. `odtr contracts check --runs results/pilot/runs --results results/pilot`: 140 seam files valid.
  - To reproduce: `make pilot-inputs` and `make analyze RUNS=results/pilot/runs OUT=results/pilot`, both with `ODTR_DATA_ROOT` set. The sheet is never rewritten.
  - `docs/pilot.md` is still to write; see In progress.
- Earlier: analysis skeleton (PR #10), synthetic logs and scoring (PR #11), pilot outputs (PR #12).

## In progress
- **The metric check:** a person fills in `human_correct` in `results/pilot/metric_check.csv` (instructions in `docs/pilot.md` §4). Only 1 of the 20 sampled records is correct by the code, so the check mostly tests the "incorrect" verdicts. Say so in the report.
- **`docs/pilot.md` and the report's "Pilot results"**, from the generated tables and the findings below.
- Tool names on the sheet now come from any view in the data root (`report.load_tool_names`), not only `d0`. The pilot data root holds only the generated views (`make pilot-inputs`), and names are the same in every view (Rule 8).
- **Still skeleton**: `src/odtr/analysis/stats.py` (15 `todo` tests), after FP3.

## Blocked
- Nothing for FP3.

## Done (internal, not handoffs)
- Read the whole repo and the FP3 assignment.
- HO-0 sign-off for WS-0 drafted (2026-11-22). Ackshay sends it.
- Drafts for the FP3 report: the section "Logging and metrics", and the progress report (submitted 2026-11-23).

## Pilot findings (2026-11-30), for `docs/pilot.md` and the readiness assessment
All numbers come from `results/pilot/`. With n = 30, one query is 0.033, so view differences of 1–2 queries are noise.
- **All conditions ran:** 46/46 complete, no failed calls, 57 parse failures (4%), and 1 output cut at `max_tokens` (8B, `unified/dfull/qwen3-emb`).
- **Retrieval is the bottleneck.** Recall@10 is 0.37–0.43. The Qwen3 selectors are right 67–82% of the time when retrieval finds the gold tool (A_hit, unified `d0`), so Acc_ret is 0.23–0.33.
- **Acc_orc is low (0.33–0.47) because of injected gold tools.** In 18 of the 30 oracle pools the gold tool was injected (the dense `d0` ranking missed it). On those 18 queries, accuracy is 1/18 (8B), 3/18 (1.7B), and 6/18 (Gemini). On the other 12, it is 0.67–0.75.
  - Possible causes: the labeled tool alone is too narrow a gold set (no ToolEQ), or the label does not match the query well. The metric check and a look at those 18 queries should tell which.
  - It matters for FP4, because Acc_orc mixes these two kinds of query. Report Acc_orc separately for injected and naturally retrieved gold.
- **RQ1 check:** no view lowered Acc_orc relative to `d0` for either Qwen3 selector, and the Recall@10 changes are +0 to +1 query. Nothing to act on at this size.
- **Parse failures, 57:**
  - 29 name a tool whose name two candidates in the same pool share, so the parser cannot choose. 21 of them are one query (`rotbench_query_150`, `web_exchange_details`). A gold tool was one of the pair only twice. Raise with WS-C (DEC-9): disambiguate duplicate names in the cards before FP4.
  - 22 say no tool fits ("None ..."); Gemini does this 5 times on BM25 pools. Scored incorrect by design.
  - 6 name no candidate.
- **Prompts:** BM25 pools are longer than dense pools (`d0` 4,299 vs 3,223 prompt tokens; `dfull` 6,296 vs 3,660), because BM25 favours long documents. `dcon` gives the shortest oracle prompts (2,895).
- **Time:** on vLLM, mean `latency_s` is about 13 times the wall-clock time per call (8B `unified/d0/bm25`: 9.6 s vs 0.71 s), because calls run concurrently. This confirms that FP4 time comes from `wall_clock_s / n_records`.

## Notes for next session
- `contracts check` validates only `scores.csv` and `run_registry.csv` under `results/`. `pilot_scores.csv` has the same `ResultRow` columns and is validated when written, but not re-checked. Proposed adding a seam line at the HO-14 freeze (all-member sign-off).
- Synthetic runs reuse one shuffle per seed, so with the same seed, conditions put their errors and correct answers on overlapping queries. That is fine for the known-answer tests. Before using synthetic logs for the paired statistics after FP3, give each condition its own seed, or the McNemar and bootstrap tests will see unrealistically correlated runs.
- FP4 cost: take prices from the provider's page on the day and cite it (Rule 9); none are in the code.
