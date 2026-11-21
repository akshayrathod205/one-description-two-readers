# Status — WS-B (Retrieval and pools)
Last updated: 2026-11-19 by Ganesh (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Retrieval and pools code on fixtures (PR #6, merged). Not a handoff by itself.
- None of HO-6 / HO-8 yet.

## In progress
- **Pilot tool list v1** (for WS-A's generation): `results/pilot/pilot_tools.json`, 424 tools.
  - From the five BM25 dev pools of the 30 pilot queries, plus their labeled gold tools.
  - The pilot queries come from `odtr.data.select_pilot(dev, 10)` until `pilot.jsonl` exists (HO-0). The file records this in `pilot_source`.
  - v2 adds the Qwen3 and oracle pools' tools, once they exist.
- **BM25 on real data, done:** the five static index views, all 7,960 queries. Metrics are in `docs/replication.md` §5; `dfull` is best (nDCG@10 0.308 vs 0.279 for `d0`).
- **BM25 dev retrieved pools:** five files, 300 queries each, valid. They are local only until they are exported together with the oracle pool.
- Branch `ws-b/retrieval-pools-m2`, which equals main plus this session's changes:
  - `src/odtr/retrieval.py`: BM25 searched in chunks (the default JVM heap ran out on 7,960 × 100 hits); short BM25 rankings filled with score-0 tools; token-budget batches for long documents; BM25 and dense refused in one command (the JVM and FAISS crash when they share a process on macOS).
  - `src/odtr/pools.py`: the `select_pilot` fallback, and `pilot_source` in the pilot tool list.
  - `configs/base.yaml`: `max_batch_tokens: 16384` for `qwen3-emb`.
  - tests, `docs/replication.md`.

## Blocked
- **Qwen3-Embedding-0.6B (`d0` and `dfull`): waiting on a compute decision by the team.** Everything else is ready. It feeds 13 of the 22 pilot runs: the oracle pool (DEC-3), the Qwen3 unified cells, and the split block. Estimates:
  - this Mac (M4, 16 GB): about 1.5 to 2.5 hours per view, 3 to 5 hours for both. With `max_seq_length` 2048 instead of 8192 (cuts 129 of 44,453 tools), about 1 to 1.5 hours per view;
  - a CUDA GPU (Colab or a teammate's machine): an estimate, not measured, of about 10 to 20 minutes per view. Then copy back `data/indexes/qwen3-emb/{d0,dfull}/`. They are reused here because the views are rebuilt byte-identically.
- **`pilot.jsonl`:** needs HO-0 (WS-0). Not blocking us, because of the fallback.

## Done (internal, not handoffs)
- **S-4/S-5 contract review: OK, no changes.** Separate request for S-1 (WS-A), not urgent for FP3: a ToolRet task field on queries, for the replication's per-task averaging.
- **Real data:**
  - `make data views` reproduces WS-A's counts and view statistics.
  - The splits manifest is `sha256:e8fdd0d5…` on macOS versus WS-A's `a206f565…`. Same content; theirs has CRLF line endings because it was written on Windows (`contracts.write_jsonl`). Issue drafted for WS-0.
- **BM25 edge case:** 16 of 7,960 queries match fewer than 100 tools on `d0`. One dev query (`toolbench_sam_query_121`) matches only 4. The rest of each ranking is score-0 tools in `tool_id` order.
- Dense batching checked on 64 texts: the embeddings equal plain batching exactly.

## Notes for next session
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data`.
- Once the Qwen3 embeddings exist:
  1. `odtr retrieval build --retriever qwen3-emb --view d0 --view dfull` (a separate command from BM25);
  2. `odtr retrieval evaluate --retriever qwen3-emb --view {d0,dfull} --gold toolret --out data/metrics/qwen3-emb_{view}.json`;
  3. `odtr pools build-retrieved --split dev`, then `odtr pools build-oracle --split dev` (freezes the oracle);
  4. `odtr pools pilot-tools` (v2, to WS-A), `odtr pools export`, `odtr pools report` (to `docs/replication.md` §7);
  5. commit `results/pilot/` and open the HO-6 + HO-8 PR; record the oracle digest here.
- Not in the pilot because of compute: Qwen3 on `d0_func`, `d0_tags`, `d0_whenlim` (3 of the 22 runs). The workstream file allows BM25 alone for these; say so in the report.
- Tell WS-A: the format of `pilot_tools.json` (`tool_ids` sorted; `pilot_source`), and the 84 raw-data files (33 MB) force-added in PR #5 (Rule 10).
- After FP3: the replication gate, DEC-4, Tool-Embed, test pools, generated views, the BM25 library question (`docs/replication.md` §4).
- Report section "Retrieval and pools": BM25 table is ready; Qwen3 rows and the injection table wait on the embeddings.
