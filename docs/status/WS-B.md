# Status — WS-B (Retrieval and pools)
Last updated: 2026-11-19 by Ganesh (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. HO-6 + HO-8 (FP3 scope) and the pilot tool list need WS-A's HO-2 and HO-3 first.

## In progress
- FP3 sprint code, tested on fixtures. Branch `ws-b/retrieval-pools-m2`. Files:
  - `src/odtr/retrieval.py`, `src/odtr/pools.py`, `tests/test_retrieval.py`, `tests/test_pools.py`
  - `configs/base.yaml` (`retrieval` section), `configs/models.yaml` (`embedders`)
  - `pyproject.toml` + `uv.lock`: optional extra `retrieval` (pyserini, sentence-transformers, faiss-cpu). PR label `infra`.
  - `docs/replication.md`; DEC-3 and DEC-4 entries in `docs/decisions.md`

## Blocked
- Real retrieval, the pilot tool list (due Thu 19) and dev pools (due Fri 20): waiting on HO-2 (data and splits, including `pilot`) and HO-3 (the six static views) from WS-A. Neither is delivered yet.
- BM25 on this Mac: Pyserini needs JDK 21, and only Java 11 is installed. Ganesh to install JDK 21. The BM25 test is skipped until then.
- `pilot` is not yet a `Split` in `contracts.py` (HO-0, WS-0). `pilot-tools` reads only `query_id` from `pilot.jsonl`, so it does not wait for this.

## Done (internal, not handoffs)
- **S-4/S-5 contract review (Wed 18 task): OK, no changes** to `CacheRow`, `PoolRow` or `validate_pools`. Pilot runs read the dev pools, so `PoolSplit` stays dev/test. Separate request for S-1 (WS-A), not urgent for FP3: a ToolRet task field on queries, for the replication's per-task averaging.
- **Retrieval:**
  - BM25 via Pyserini; Qwen3-Embedding-0.6B via sentence-transformers and FAISS IndexFlatIP over L2-normalized vectors; Tool-Embed configured but disabled until DEC-4.
  - Indexes and embeddings cached under `data/indexes/`, reused only while the view file and model settings are unchanged.
  - S-4 cache validation.
- **Metrics:** Recall@10, hit@10, MRR@10 and nDCG@10, tested on hand-computed examples. `retrieval evaluate` reports per category, the micro average, and the mean of the categories (Tool-REX's Avg.).
- **Pools:**
  - `build`, `build-retrieved` and `build-oracle`, all with `--split dev`.
  - `validate` (also on the exported copy), `report` (gold injection per category).
  - `pilot-tools`: every candidate in a dev pool of a pilot query, plus the labeled gold tool, written to `results/pilot/pilot_tools.json`.
  - `export`: dev pools and the frozen oracle copied to `results/pilot/data/pools/`, which is the layout `make pilot-inputs` expects.
- **DEC-3:** `oracle_retriever: qwen3-emb`, as proposed. On real data the code never falls back to another retriever.
- **Pilot dense settings, pending DEC-4:** the model-card query instruction and `max_seq_length` 8192.
- **End-to-end run on fixtures with the real Qwen3 model** (on `mps`): retrieval, dev pools, frozen oracle, pilot tool list, export, and validation of the exported copy all pass.

## Notes for next session
- When HO-2 and HO-3 merge, follow the command order in `docs/replication.md` §6:
  1. `make data views`;
  2. BM25 over the five static index views, then `pools build-retrieved --split dev` and `pilot-tools`, sent to WS-A on Thu 19;
  3. Qwen3 embeddings (`d0` and `dfull` first);
  4. `pools build --split dev` (or `build-oracle --split dev` if the retrieved pools already exist), then `pilot-tools` again, `export`, `report`;
  5. commit `results/pilot/data/pools/` and record the oracle manifest digest here.
- Agree the format of `pilot_tools.json` with WS-A: `tool_ids` is a sorted list.
- Tell WS-A: PR #5 force-added 84 raw-data files (33 MB) under the gitignored `/data/` (Rule 10, DEC-13: raw data never goes in git).
- After FP3: the replication gate, DEC-4, Tool-Embed, test pools, generated views, BM25 library question (Tool-REX used bm25s; `docs/replication.md` §4).
- `retrieval.py` is about 440 lines; split it into a `retrieval/` package if it grows.
- Sat 21: write the report section "Retrieval and pools".
