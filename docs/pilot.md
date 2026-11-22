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

TODO: 20 records sampled with a fixed seed (`results/pilot/metric_check.csv`). A person judged from the raw output alone whether the model named a gold tool. Report the agreement with the code's `correct` field, and every disagreement with its cause.

## 5. What broke or looked unreliable

TODO: parse failures, outputs cut off at `max_tokens` (`finish_reason: length`), errors, slow conditions, floor or ceiling effects.

## 6. Fixes before FP4

TODO

## 7. FP4 estimate

TODO: calls per block (`PLAN.md` Phase 10), time from the pilot latencies, and API cost from the Gemini token counts. List the assumptions: concurrency, the GPU backend's speed compared with local Ollama, and the price page and date.
