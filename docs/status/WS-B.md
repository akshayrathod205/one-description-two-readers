# Status — WS-B (Retrieval and pools)
Last updated: 2026-12-11 by Ganesh (Claude Code session; branch `ws-b/fp4-d0-queries-dense`)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **BM25 on the full-catalog `d0_queries`, merged 2026-12-11 (branch `ws-b/fp4-d0-queries`):** index, E-B2 (Recall@10 Δ +0.076 against `d0`), dev and test pools in `results/pilot/data/pools/retrieved/bm25/d0_queries/`. Input view `sha256:6b784a13…a718a1db`, checked (84 tools on `d0` text).
- **Qwen3 and Tool-Embed on `dcon`, merged 2026-12-11 (branch `ws-b/fp4-dcon-dense`):** all three `dcon` pool sets (dev and test) in `results/pilot/data/pools/retrieved/{bm25,qwen3-emb,tool-embed}/dcon/`. E-B2, Recall@10 against `d0`: BM25 −0.010, Qwen3 −0.017, Tool-Embed −0.003.
- **BM25 on the full-catalog `dcon`, merged 2026-12-10 (`aacfd96`, branch `ws-b/fp4-dcon`):** index, E-B2 (Recall@10 Δ −0.010 against `d0`), and dev and test pools in `results/pilot/data/pools/retrieved/bm25/dcon/`. Input view `sha256:a4fccb67…0cfa5`, checked against `d0` (IDs, names, order; the 5 DEC-5 overflow tools on `d0` text).
- **For WS-A, merged 2026-12-10 (`cda5468`, branch `ws-b/dec5-context-overflow-fallback`), at Akshay's request:** the DEC-5 exception (a context-length overflow falls back to `d0`; 5 `webtools_music` tools), in `d0_fallbacks` and `views report`, with a test. WS-A owns the code.
- **E-B1 Part 2 for Tool-Embed passed, merged 2026-12-09 (`87e60e7`, branch `ws-b/fp4-tool-embed-gate`):** `tool-embed-inst` `dfull` within 0.6 points of Tool-REX in every cell (Avg. 48.22 / 59.38 against 48.10 / 59.16). E-B1 now passes for every retriever the paper reports, in Tool-REX's setting, except BM25 Web on `dfull` (+2.3, team decision pending). The §3 question about Tool-REX's generic HF-name path is settled.
- **Merged to main 2026-12-09 (`cd94dd5`, branch `ws-b/fp4-results`):**
  - **E-B1 Qwen3 passed**, Part 1 and Part 2 (`qwen3-emb-inst`, within 0.4 points in every cell).
  - **Tool-Embed retrieved pools (part of HO-8)**, five static index views, dev (300) and test (600): `results/pilot/data/pools/retrieved/tool-embed/`. All 32 pool files validate. With them, 15 of the 24 `unified` cells per selector have pools; the other 9 wait for `d0_queries`, `dcon`, `d_errfb`.
  - **E-B2 with Tool-Embed** (`docs/replication.md` §5): nearly flat across the Tool-REX fields (`dfull` +0.007 Recall@10 [+0.004, +0.010]).
  - `tool-embed-inst` (E-B1 only) in `configs/base.yaml`; `odtr pools export --help` corrected (default: dev only).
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
- **Branch `ws-b/fp4-d0-queries-dense` (2026-12-11): Qwen3 and Tool-Embed on `d0_queries`. With it, HO-8 is complete once merged.**
  - Received: `qwen3-emb-d0_queries-25185842` and `tool-embed-d0_queries-25185844`. Each `source.json` has our `d0_queries` hash (`6b784a13…`) and the committed settings; logs show `on cuda:0, fp32`.
  - E-B2, Recall@10 against `d0`: BM25 +0.076, Qwen3 −0.006 [−0.011, −0.002], **Tool-Embed +0.025 [+0.021, +0.030]**, the first view that clearly helps Tool-Embed (`docs/replication.md` §5).
  - Retrieved pools on `d0_queries` for `qwen3-emb` and `tool-embed`, dev (300) and test (600); all 44 pool files validate; the others are byte-identical.
  - **HO-8:** every index view except `d_errfb` (`d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `dcon`, `d0_queries`) has BM25, Qwen3 and Tool-Embed caches and dev and test retrieved pools: 21 of the 24 `unified` cells per selector. E-B1 Part 2 passed for Qwen3 and Tool-Embed; BM25 Web on `dfull` (+2.3) still needs the team's decision. The `TEAM.md` register (not a WS-B file) still says "open"; the integration owner updates it.

## Blocked
- Indexing `d_errfb` (HO-12): needs **HO-11**. DEC-6 is decided (Qwen3-8B, job 25170453) and the guidelines are merged (WS-A, PR #41); Akshay runs the generation next, then the Qwen3 and Tool-Embed jobs on it.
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
- The Delta archives of 2026-12-07/08 are in `Project/delta-out/` (outside the repo); the job logs are copied to `$ODTR_DATA_ROOT/logs/delta/`.
- **E-B1 Part 2, BM25 (team decision at the sync):** `bm25s-inst` `dfull` Web is 2.3 nDCG points above Tool-REX (Code and Customized within 0.5). Tool-REX-Tools has only one data upload (2026-01-17, after the paper), so the paper's documents are not available; proposed: record it as explained (`docs/replication.md` §5).
- The raw ToolRet queries are needed only for the `-inst` retrievers: `data/raw/toolret/queries/` (downloaded 2026-12-05 with `huggingface_hub.snapshot_download`, revision `b8c76ad3…`).
- Metrics JSON for every E-B1 run: `$ODTR_DATA_ROOT/metrics/{retriever}_{view}.json`.
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data` (export it; there is no `.env` in this checkout).
- **The oracle is frozen (Rule 2), dev and test.** `odtr pools build-oracle` refuses either split. A change needs a team decision and a new digest.
- DEC-3 and DEC-4 are marked decided (WS-B owns the entries; `TEAM.md` §2). DEC-4 still needs the team's thumbs-up at the Sunday sync.
- The Delta archives and logs are kept outside the repo, in `fp3_progress_report/embeddings/`.
- The FP3 report's retrieval numbers come from `docs/replication.md` §5–§7; if they change, update both.
- FP4 order from here: generated views (HO-7: BM25 here from the view files, dense on Delta, then pools and E-B2) → `d_errfb` (HO-11 → HO-12) → freeze sign-off (HO-14) → E-B3 checks.
- Use a PR for every change to main.
