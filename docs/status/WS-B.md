# Status — WS-B (Retrieval and pools)
Last updated: 2026-12-09 by Ganesh (Claude Code session; branch `ws-b/fp4-results` from main at `38efda9`)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-6 (FP4 scope), merged to main 2026-12-06 (`1e304c6`):**
  - **Test oracle pools** from `qwen3-emb` `d0` (DEC-3), added to the frozen dev oracle with dev unchanged. **Oracle manifest digest: `sha256:66074147706914dd0799a60f0887f8007ad4d9341c769a25647d4d22b04d5cc2`** (it records the dev freeze `3775393a…` under `extends`). Gold injected in 321/600 test pools (53.5%; code 53.0%, customized 70.0%, web 37.5%).
  - **Test retrieved pools**, BM25 and Qwen3 on the five static index views (600 queries each).
  - All 22 pool files validate. Committed under `results/pilot/data/pools/` (dev files unchanged); get them with `make pilot-inputs`.
  - **E-B1 Part 1:** BM25 reproduced in Tool-REX's setting (within 0.2 points) (`docs/replication.md` §5, §8). **DEC-4 decided** (study unchanged).
  - Also on main with it: the E-B1-only retrievers, the Tool-Embed settings, `odtr retrieval compare` (E-B2), and `build-oracle --split test` (`extend_manifest`).
- **HO-8 (FP3 scope), complete:** the ten dev retrieved pools, `results/pilot/data/pools/retrieved/{bm25,qwen3-emb}/{d0,d0_func,d0_tags,d0_whenlim,dfull}/dev.jsonl`, 300 queries each.
  - The BM25 pools have been on main since 2026-11-23.
  - The Qwen3 pools have been on main since 2026-11-28 (PR from `ws-b/qwen3-pools`).
- **HO-6 (FP3 scope): the frozen dev oracle pools**, `results/pilot/data/pools/oracle/{dev.jsonl,MANIFEST.json}`, on main since 2026-11-28.
  - Built from `qwen3-emb` `d0` (DEC-3, decided 2026-11-28).
  - Frozen 2026-11-29T02:34:46Z. **Oracle manifest digest: `sha256:3775393ad4bb28f4f0540eaff42f8338d76a9bcac5991a926681450b8ebc243e`.**
  - Gold injected in 171/300 dev pools (57.0%), and in 18 of the 30 pilot queries. The per-category rates are in `docs/replication.md` §7.
- **Pilot tool list v2:** `results/pilot/pilot_tools.json`, 683 tools from all 11 dev pool files (BM25, Qwen3, oracle), on main since 2026-11-28.
  - It is a superset of v1 (424 tools, on main since 2026-11-20), so WS-A has 259 new tools to generate for.
- **Coverage:** these pools are everything the 22 pilot runs per selector needed from retrieval. All 22 ran for both selectors (HO-9), and the pilot's Recall@10 matches these pools' gold-hit counts exactly.
- **FP3 report section "Retrieval and pools"** and DEC-3 decided: merged 2026-11-29 (PR from `ws-b/fp3-report-section`). The section is folded into the submitted FP3 report.

## In progress
- **Branch `ws-b/fp4-results` (2026-12-09): the Delta results (WS-C jobs of 2026-12-07/08).** Files: `configs/base.yaml` (retrieval section), `tests/test_retrieval.py`, `src/odtr/pools.py` (help text only), `docs/replication.md`, DEC-4 in `docs/decisions.md`, `results/pilot/data/pools/retrieved/tool-embed/`.
  - Received: 7 archives (`tool-embed` × 5 static views, `qwen3-emb-inst` × `d0`, `dfull`). Each `source.json` view hash matches our views, the settings equal `configs/base.yaml`, each log shows `on cuda:0, fp32` and the input hash checks. The only warning is the tokenizer length notice (longest tool about 11,900 tokens, truncated at 8,192 as configured).
  - **E-B1 Part 1 passed:** `qwen3-emb-inst` `d0` within 0.4 points of Tool-REX in every cell (Avg. 43.08 / 52.75 against 43.13 / 52.80).
  - **E-B1 Part 2, Qwen3 passed:** `dfull` within 0.4 in every cell, Web included.
  - **E-B1 Part 2, Tool-Embed: not checkable yet.** The study-setting run is 17.5 nDCG points below the paper: the per-query instruction effect again, so it is not a valid comparison. The plan missed a `tool-embed-inst` job. Added `tool-embed-inst` (`replication_only`; reuses `tool-embed`'s document embeddings, so only queries are encoded); Akshay runs `bash scripts/delta/submit.sh embed tool-embed-inst dfull` (minutes). This is a gate: if it is more than 1 point off, stop and report.
  - **E-B2 with Tool-Embed** (`docs/replication.md` §5): Tool-Embed is nearly indifferent to the Tool-REX fields, like Qwen3 (`dfull` +0.007 Recall@10 [+0.004, +0.010], 125 fixed / 57 broken). In the study setting it is level with Qwen3 on `d0` (Recall@10 0.506 against 0.507). BM25 and Qwen3 reran identically.
  - **Tool-Embed retrieved pools** (part of HO-8): five static index views, dev (300) and test (600), exported under `results/pilot/data/pools/retrieved/tool-embed/`; all 32 pool files validate; the BM25, Qwen3 and oracle files are byte-identical.
  - E-B3 on dev: with these pools, 15 of the 24 `unified` cells per selector have pools (was 10); the other 9 wait for `d0_queries`, `dcon` and `d_errfb` (all three retrievers).
  - Fix: `odtr pools export --help` said "Default: both" splits; the command defaults to dev only. Help text corrected; behavior unchanged.
- **Waiting on Delta (Akshay runs; `docs/replication.md` §8):**
  - `tool-embed-inst` on `dfull` (new, minutes): E-B1 Part 2 for Tool-Embed;
  - `qwen3-emb` and `tool-embed` on `d0_queries` and `dcon` after HO-7, and on `d_errfb` after HO-11 (his steps 2–4). WS-B runs BM25 on those views on the Mac, from the view files.

## Blocked
- Indexing `d0_queries` and `dcon` (rest of HO-8): needs **HO-7** (WS-A). The full-catalog generation waits on Samarth's review of the 200-tool pilot (Akshay's step 2, 2026-12-09). The `gen-*` archives of 2026-12-08 are that pilot, not the full views. Tool-Embed on the static views (the fallback) is done.
- Indexing `d_errfb` (HO-12): needs **HO-11** (WS-A), which waits on the DEC-6 run's records (HO-10).
- E-B3: the FP4 blocks and the Qwen3-4B pin are on main (WS-C, `16a38bd`); needs the pools above, then the HO-14 freeze (team).
- E-B2/E-B3 results tables beyond retrieval: HO-13 (WS-D; `src/odtr/analysis/stats.py` is still stubs on 2026-12-06). Retrieval CIs come from `retrieval.py`.

## Done (internal, not handoffs)
- **Qwen3-Embedding-0.6B on all five static index views:**
  - Embedded on NCSA Delta by WS-C (2026-11-28, one A40 per view, jobs 24730754–24730758, about 12–15 minutes each), with the GPU run steps WS-B wrote (`docs/replication.md` §6).
  - Received checks: each `source.json` view hash matches our views; the settings and model pin equal the configs on main; every log shows `on cuda:0, fp32`; `validate_cache` passed in `build-retrieved`.
  - Metrics are in `docs/replication.md` §5. nDCG@10 is about 0.40 on every view, against BM25's 0.28–0.31. The Tool-REX fields help BM25 but barely move Qwen3, as in Tool-REX's own Qwen3 rows.
- **Pilot hits in the top 10:** the gold tool is in the top 10 for 11–12/30 pilot queries with BM25, and 12–13/30 with Qwen3.
- **BM25 on real data:** five static index views, 7,960 queries; metrics in `docs/replication.md` §5.
- **HO-0 sign-off:** S-4/S-5 unchanged; no changes requested.
- **Splits rebuilt with `pilot`** (manifest `sha256:4001767e…`, LF line endings). `dev.jsonl` is byte-identical to before.
- **Fixes on real data:**
  - BM25 searched in chunks (JVM heap);
  - short BM25 rankings filled with score-0 tools;
  - token-budget batches for long documents;
  - BM25 and dense refused in one command (the JVM and FAISS crash in one process on macOS);
  - the dense path imports no Java (`test_dense_path_never_loads_java`).

## Notes for next session
- **E-B1 Part 2, Tool-Embed:** when `tool-embed-inst_dfull` comes back, compare `macro_tasks` and `tasks/{category}` with §2's Tool-Embed row (gate: 1 point). If it is off, the next suspect is Tool-REX's generic HF-name path (first-token pooling, 2,048 tokens; `docs/replication.md` §3). Stop and report; do not tune.
- The Delta archives of 2026-12-07/08 are in `Project/delta-out/` (outside the repo); the job logs are copied to `$ODTR_DATA_ROOT/logs/delta/`.
- **E-B1 Part 2, BM25 (team decision at the sync):** `bm25s-inst` `dfull` Web is 2.3 nDCG points above Tool-REX (Code and Customized within 0.5). Tool-REX-Tools has only one data upload (2026-01-17, after the paper), so the paper's documents are not available; proposed: record it as explained (`docs/replication.md` §5).
- The raw ToolRet queries are needed only for the `-inst` retrievers: `data/raw/toolret/queries/` (downloaded 2026-12-05 with `huggingface_hub.snapshot_download`, revision `b8c76ad3…`).
- Metrics JSON for every E-B1 run: `$ODTR_DATA_ROOT/metrics/{retriever}_{view}.json`.
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data` (export it; there is no `.env` in this checkout).
- **The oracle is frozen (Rule 2), dev and test.** `odtr pools build-oracle` refuses either split. A change needs a team decision and a new digest.
- DEC-3 and DEC-4 are marked decided (WS-B owns the entries; `TEAM.md` §2). DEC-4 still needs the team's thumbs-up at the Sunday sync.
- The Delta archives and logs are kept outside the repo, in `fp3_progress_report/embeddings/`.
- The FP3 report's retrieval numbers come from `docs/replication.md` §5–§7; if they change, update both.
- FP4 order from here: `tool-embed-inst` → generated views (HO-7: BM25 here, dense on Delta, then pools) → `d_errfb` (HO-11 → HO-12) → freeze sign-off (HO-14) → E-B3 checks.
- Use a PR for every change to main.
