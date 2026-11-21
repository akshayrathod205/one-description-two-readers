# Status — WS-C (Selection and serving)
Last updated: 2026-11-21 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None merged yet. HO-4 (FP3 scope) and the HO-5 runner are ready on branch `ws-c/fp3-sprint`. They count as delivered once merged.

## In progress
Branch `ws-c/fp3-sprint`:
- **HO-4 (FP3 scope), serving:**
  - `docs/serving.md`: install, pins, `.env`, endpoint check, thinking off, calling the endpoint from code, running the pilot, the Gemini check.
  - `configs/models.yaml`: `qwen3-1.7b` and `qwen3-8b`, Ollama 0.19.0, Q4_K_M, pinned by tag and digest, with thinking off.
- **Selection** (`src/odtr/selection.py`):
  - OpenAI-compatible client: no retries, token and latency capture, endpoint and key from env vars named in `models.yaml`.
  - Card renderer, and the DEC-9 parser (proposed).
  - Async runner with bounded concurrency; resume; `pilot` split reading the dev pools, filtered; the Rule 8 coverage check.
  - Commands: `run`, `expand`, `run-block`, `check-endpoint`.
  - `mock` stays for the fixture pipeline.
- **HO-5 (FP3 scope):** `configs/matrix.yaml` has the `pilot` block (22 runs per selector) and `pilot_api` (the Gemini check, 2 runs).
- **Tests:** `tests/test_selection.py`, 43 tests. The client is tested through an in-process mock endpoint; there are no network calls in CI.
- **Live check on Ollama qwen3:1.7b:**
  - `check-endpoint` passes: no thinking, 3 completion tokens, 0.1–0.3 s per call.
  - 6 fixture conditions through the real client: complete, no parse failures, all records valid.

## Blocked
- Pilot runs wait on:
  - HO-2 and HO-3 (WS-A): the code is on main (merged 2026-11-20), but `docs/status/WS-A.md` doesn't list them as Delivered yet. `data build` writes `splits/pilot.jsonl` once this branch's `pilot` split is on main;
  - HO-6 + HO-8 (WS-B): the dev pools. BM25 on real data and `results/pilot/pilot_tools.json` v1 are on main; the dense pools and the oracle aren't;
  - HO-7 (WS-A): `d0_queries` and `dcon` for the pilot tools. Until then, those 6 conditions fail cleanly at the Rule 8 check and the other 16 run.
- The Gemini check waits on the key in each runner's `.env`. The `api.gemini` entry is added: `gemini-2.5-flash`, thinking off, for now (DEC-2 picks the model for FP4).

## Done (internal, not handoffs)
- DEC-1 decided:
  - FP3 runs on local Ollama;
  - FP4 runs on the external GPUs arranged with the professor, with approval pending.
- DEC-9 proposal extended with formatting-only steps (bold, the "Tool name:" label, trailing punctuation).
- Found that Qwen3 on Ollama thinks unless `reasoning_effort: none` is sent (`think: false` doesn't work on the OpenAI-compatible endpoint). Recorded in `docs/serving.md` and DEC-1.

## Notes for next session
- **Who runs the pilot:** this laptop has 7 GB of RAM and a 4 GB GPU. That's enough for qwen3:1.7b, but not for qwen3:8b. The 8B runs (and probably all pilot runs) go to a 16 GB machine, probably Ganesh's Mac. They need Ollama 0.19.0, or the `backend_version` pin gets updated.
- **Merged `origin/main` into this branch (2026-11-21).** Follow-up fixes:
  - `configs/matrix.yaml`: the dense retriever is `qwen3-emb`, WS-B's key in `configs/base.yaml` and its pool directory name. It was `qwen3-embedding-0.6b`, the embedder's name.
  - Adding `pilot` to `Split` switches on WS-A's pilot split in `data build`, with 10 queries per category by default. The fixtures have 2–3 dev queries per category, so `tests/fixtures/pipeline.py` and `tests/test_views.py` (WS-A's, one argument) now pass `--pilot-per-category 1`. Tell WS-A in the PR.
- Checked against main: WS-A's `pilot.jsonl` rows have `split: pilot`, and the pool paths and the views directory match what the runner reads.
- The `pilot` split was added to `Split` (contracts.py) and `RunConfig.split` (config.py) on this branch. It is part of the HO-0 freeze, which needs all four members' sign-off.
- S-6 review done from the WS-C side (2026-11-18). WS-D hadn't started, so WS-D follows this schema. Changes in `contracts.py`, part of the HO-0 sign-off:
  - `RunRecord.finish_reason` (optional): `"length"` means the output hit `max_tokens`. An error record must have none.
  - `RunManifest.prompt_hashes` (required): sha256 of the system prompt and card template. `config_hash` covers only their paths, so the runner now refuses to resume a run whose prompt text changed.
  - `RunManifest.git_dirty` (required): uncommitted changes to tracked files when the run started.
  - Kept as drafted: null `retriever`, `index_view`, `retrieved_list` and `gold_ranks` on oracle records; `trial_id` (default 0); no retries (failures are records); `RunSummary` holds counts and tokens only (accuracy is WS-D's scoring, from records).
  - Static fixtures in `tests/fixtures/runs/` regenerated for the new fields; only those fields and timestamps changed.
- Still to do: the kill-and-restart test against the live endpoint. The unit test covers resume, but the real endpoint hasn't been tested yet.
- After FP3: DEC-1 backend details (vLLM on the external GPUs), E-C1, DEC-6, DEC-2.
