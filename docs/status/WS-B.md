# Status — WS-B (Retrieval and pools)
Last updated: 2026-11-27 by Ganesh (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Pilot tool list v1: `results/pilot/pilot_tools.json`, 424 tools (on main since 2026-11-20).
- **HO-8 (FP3 scope), BM25 part:** the five BM25 dev retrieved pools, `results/pilot/data/pools/retrieved/bm25/{d0,d0_func,d0_tags,d0_whenlim,dfull}/dev.jsonl` (on main since 2026-11-23, PR from `ws-b/bm25-pools-export`).
  - They unblock 5 of the 22 pilot runs per selector (unified, BM25), and the BM25 half of the Gemini check.
  - Get them with `make pilot-inputs`.

## In progress
- Branch `ws-b/qwen3-gpu-run`: the GPU run instructions for WS-C (Akshay, NCSA Delta).
  - `docs/replication.md` §6, "Running the Qwen3 embeddings on a GPU": one command for all five static index views, fp32 and the committed batch settings unchanged, model download on the login node, input hashes to check, an sbatch template, what to send back.
  - The encoder logs its device and precision, so a CPU fallback shows in the job log.
  - New test `test_dense_path_never_loads_java`: the Qwen3 path imports no Pyserini or Java bridge (Delta may have no JDK 21).

## Blocked
- **Qwen3-Embedding-0.6B, all five static index views: waiting on WS-C's Delta run** (only Akshay can log in). Team decision 2026-11-27: Qwen3 for `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, in fp32.
  - It blocks the rest of HO-8 (the Qwen3 pools), all of HO-6 (the oracle pool, DEC-3), and pilot tool list v2.
  - Expected back: `cache/qwen3-emb/*.parquet`, `indexes/qwen3-emb/*/source.json`, the job log.

## Done (internal, not handoffs)
- **HO-0 sign-off:** S-4/S-5 unchanged; no changes requested. Tell WS-0.
- **Splits rebuilt with `pilot`** (manifest `sha256:4001767e…`, LF line endings).
  - `dev.jsonl` is byte-identical to before, so the pools did not change.
  - `pilot.jsonl` equals the `select_pilot` fallback used before HO-0.
- **BM25 on real data**, five static index views, 7,960 queries; metrics in `docs/replication.md` §5. The gold tool is in the BM25 top 10 for 11–12 of the 30 pilot queries.
- **Fixes on real data:**
  - BM25 searched in chunks (JVM heap);
  - short BM25 rankings filled with score-0 tools;
  - token-budget batches for long documents;
  - BM25 and dense refused in one command (the JVM and FAISS crash in one process on macOS).
- Splits line-ending mismatch reported; fixed by WS-0 in PR #9.

## Notes for next session
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data`.
- When the Qwen3 caches arrive:
  1. copy them to `data/cache/qwen3-emb/`;
  2. `odtr retrieval evaluate --retriever qwen3-emb --view <each of the five> --gold toolret` (metrics to §5);
  3. `odtr pools build-retrieved --split dev`, then `odtr pools build-oracle --split dev` (freezes the oracle);
  4. `odtr pools pilot-tools` (v2, send the new tools to WS-A), `odtr pools export`, `odtr pools report` (to `docs/replication.md` §7);
  5. PR, then record the oracle digest here.
- Validate the received caches first: `odtr pools build-retrieved` runs `validate_cache`. Also compare each `indexes/qwen3-emb/*/source.json` `view_sha256` with our `data/views/` files (prefixes in `docs/replication.md` §6), and check the log says `on cuda`, `fp32`.
- Then mark HO-6 and HO-8 delivered here and record the oracle manifest digest.
- Use a PR for every change to main; it is protected now.
- Report section "Retrieval and pools": BM25 table ready; Qwen3 rows and the injection table wait on the embeddings.
- After FP3: the replication gate, DEC-4, Tool-Embed, test pools, generated views, the BM25 library question (`docs/replication.md` §4).
