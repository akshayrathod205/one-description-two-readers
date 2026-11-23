# FP3 pilot (WS-D)

*Outline. Filled in from the pilot records once they exist (HO-9, WS-C). Every number here comes from `make analyze RUNS=results/pilot/runs OUT=results/pilot`, never typed by hand. Spec: `PLAN.md` Phase 9; scope: DEC-12.*

Pilot results are not findings. The pilot checks that every condition runs end to end, that the records support the metrics, and how long and how much the full runs will take.

## 1. Setup

- Queries: the `pilot` split, 30 dev queries (10 per category), one trial each. The same 30 in every condition.
- Selectors: TODO: exact model IDs, Ollama tags and digests, backend version, precision (from the run manifests).
- Retrievers: BM25, and Qwen3-Embedding-0.6B if its pools were built.
- Gemini check: TODO: model ID, number of calls.
- Gold sets: the labeled tool only, because ToolEQ is not released (`docs/data_audit.md` Q4).
- Machine: TODO (from `hardware` in the run manifests).

## 2. Which conditions ran

TODO: one line per condition and selector: complete, or failed and why (from `runs/_blocks/pilot__<selector>.json`). Name every condition that did not run, for example the ones waiting on the Qwen3 embeddings or on `d0_queries` and `dcon`.

## 3. Results

Columns: records, errors, parse failures, accuracy (Acc_ret or Acc_orc), Recall@10 (retrieved pools only), mean prompt tokens, mean latency, wall-clock.

### 3.1 Unified, retrieved pool

TODO: paste `results/pilot/pilot_unified.md`.

### 3.2 Prompt-only, oracle pool

TODO: paste `results/pilot/pilot_oracle.md`.

### 3.3 Split, Qwen3-Embedding-0.6B pool

TODO: paste `results/pilot/pilot_split.md`.

### 3.4 Does any view raise Recall@10 while lowering Acc_orc?

TODO: answer either way, from the tables above. Do not change the design in response without the team (`PLAN.md` Phase 9).

## 4. Metric check

*How:* `make analyze` writes `results/pilot/metric_check.csv` once: 20 records sampled with `global_seed`. It never overwrites the sheet, so a person's answers are safe.
1. For each row, read `gold_names` and `raw_output` only.
2. Fill in `human_correct` (`yes` if the output names a gold tool, else `no`) and `notes`, before looking at the code's columns after `notes`.
3. Get the agreement with `uv run python -c "from odtr.analysis.report import metric_check_agreement as a; print(a('results/pilot/metric_check.csv'))"`, which prints (agreements, rows checked).

TODO: report the agreement, and every disagreement with its cause.

## 5. What broke or looked unreliable

TODO: parse failures, outputs cut off at `max_tokens` (`finish_reason: length`), errors, slow conditions, floor or ceiling effects.

## 6. Fixes before FP4

TODO

## 7. FP4 estimate

TODO: calls per block (`PLAN.md` Phase 10), time and API cost. List the assumptions: concurrency, the GPU backend's speed compared with local Ollama, and the price page and date.
- Time: `report.estimate_hours(n_calls, seconds_per_call)`, where seconds per call is a pilot run's `wall_clock_s / n_records` from the tables above, not its mean latency. The runner sends several calls at once and times each one while the others are in flight, so on a backend that queues requests, latency includes waiting time.
- Cost: `report.estimate_cost_usd` with the Gemini check's mean prompt and completion tokens (`pilot_scores.csv`), and the provider's prices on the day.
