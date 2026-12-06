# Status — WS-B (Retrieval and pools)
Last updated: 2026-12-06 by Ganesh (Claude Code session; branch includes main at `ccedc11`, PR #31)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-6 (FP4 scope), on branch `ws-b/fp4-replication-test-pools`; delivered once merged:**
  - **Test oracle pools** from `qwen3-emb` `d0` (DEC-3), added to the frozen dev oracle with dev unchanged. **Oracle manifest digest: `sha256:66074147706914dd0799a60f0887f8007ad4d9341c769a25647d4d22b04d5cc2`** (it records the dev freeze `3775393a…` under `extends`). Gold injected in 321/600 test pools (53.5%; code 53.0%, customized 70.0%, web 37.5%).
  - **Test retrieved pools**, BM25 and Qwen3 on the five static index views (600 queries each).
  - All 22 pool files validate. Committed under `results/pilot/data/pools/` (dev files unchanged); get them with `make pilot-inputs`.
  - **E-B1 Part 1:** BM25 reproduced in Tool-REX's setting (within 0.2 points); Qwen3 pending one short Delta job (`docs/replication.md` §5, §8). **DEC-4 decided** (study unchanged).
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
- Branch `ws-b/fp4-replication-test-pools` (2026-12-05), FP4 code complete for WS-B. Files: `src/odtr/retrieval.py`, `src/odtr/pools.py`, their tests, the `retrieval` section of `configs/base.yaml`, `pyproject.toml` / `uv.lock` (bm25s 0.2.5 in the `retrieval` extra: `infra` label), `docs/replication.md`, DEC-3/DEC-4 in `docs/decisions.md`, `results/pilot/data/pools/` (test pools, oracle manifest).
  - `odtr retrieval evaluate` reports Tool-REX's task averages (`macro_tasks`, `tasks/{category}`); the task comes from the query ID (35 tasks), no contract change.
  - E-B1-only retrievers (`replication_only: true`, never pooled): `bm25s`, `bm25s-inst`, `qwen3-emb-inst` (per-query instruction read from the raw ToolRet query files; reuses `qwen3-emb`'s document embeddings via `doc_embeddings_from`).
  - Tool-Embed-0.6B settings (DEC-4): the model's stored query prompt, max sequence length 8192.
  - **E-B2 code:** `odtr retrieval compare`: per view, metrics with 95% paired-bootstrap CIs (10,000 resamples, seeded), the delta against `d0` with its CI, and fixed / broken at retrieval; `--exclude-split dev` for `d_errfb`. Run on the static views (`docs/replication.md` §5): BM25 gains from every Tool-REX field (`dfull` +0.039 Recall@10), Qwen3 is flat (all within ±0.003).
  - **E-B3 check (without the FP4 blocks):** a draft `unified_test` block (8 views × 3 retrievers × 3 selectors, 24 runs, 14,400 calls per selector) expands with WS-C's code; on dev, the 10 cells whose pools exist pass every runner check; the other 14 wait only for pools (Tool-Embed, `d0_queries`, `dcon`, `d_errfb`). On test every run is refused until the freeze (Rule 4), as it should be. The block is in the issue drafted for WS-C.
  - `odtr pools build-oracle --split test` adds a split to a frozen oracle (`pools.extend_manifest`: frozen files must be byte-identical; each split is frozen once; same DEC-3 retriever). `export` accepts a freeze that extends the one already exported.
- **Waiting on Delta (Akshay runs; commands in `docs/replication.md` §8):**
  - `qwen3-emb-inst` on `d0` and `dfull` (minutes): finishes E-B1 Part 1 for Qwen3, and Part 2;
  - `tool-embed` on the five static views (Mon 7, about 1.2 GPU-hours), then E-B1 Part 2 for Tool-Embed;
  - `qwen3-emb` and `tool-embed` on `d0_queries` and `dcon` after HO-7 (Tue 8), and on `d_errfb` after HO-11 (Wed 9).
- Issues drafted for WS-C (2026-12-06): (1) let `scripts/delta/{embed.sbatch,submit.sh,check.py,setup.sh}` take a retriever and any views, and download Tool-Embed and the raw ToolRet queries (patch attached; until then the steps run by hand, `docs/replication.md` §8); (2) the E-B3 `unified_test` block for `configs/matrix.yaml`.

## Blocked
- Indexing `d0_queries` and `dcon` (HO-8): needs **HO-7** (WS-A, full-catalog generation, Mon 7). Fallback per the FP4 dependencies: Tool-Embed on the static views first.
- Indexing `d_errfb` (HO-12): needs **HO-11** (WS-A, Tue 8).
- E-B3: needs the FP4 blocks in `configs/matrix.yaml` and the Qwen3-4B pin (WS-C, due Sat 5, not on main on 2026-12-06), then the HO-14 freeze (team). Run configs checked against a draft block (above).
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
- **E-B1 Part 2, BM25 (team decision at the sync):** `bm25s-inst` `dfull` Web is 2.3 nDCG points above Tool-REX (Code and Customized within 0.5). Tool-REX-Tools has only one data upload (2026-01-17, after the paper), so the paper's documents are not available; proposed: record it as explained (`docs/replication.md` §5).
- **If `qwen3-emb-inst` does not land within 1 point of Tool-REX's Qwen3 row, Part 1 fails for Qwen3: stop and report (GATE).** Do not tune.
- The raw ToolRet queries are needed only for the `-inst` retrievers: `data/raw/toolret/queries/` (downloaded 2026-12-05 with `huggingface_hub.snapshot_download`, revision `b8c76ad3…`).
- Metrics JSON for every E-B1 run: `$ODTR_DATA_ROOT/metrics/{retriever}_{view}.json`.
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data` (export it; there is no `.env` in this checkout).
- **The oracle is frozen (Rule 2), dev and test.** `odtr pools build-oracle` refuses either split. A change needs a team decision and a new digest.
- DEC-3 and DEC-4 are marked decided (WS-B owns the entries; `TEAM.md` §2). DEC-4 still needs the team's thumbs-up at the Sunday sync.
- The Delta archives and logs are kept outside the repo, in `fp3_progress_report/embeddings/`.
- The FP3 report's retrieval numbers come from `docs/replication.md` §5–§7; if they change, update both.
- FP4 order from here: Delta results (Qwen3 `-inst`, Tool-Embed) → generated views (HO-7) → `d_errfb` (HO-11) → freeze sign-off (HO-14) → E-B3 checks → E-B2 metrics with CIs.
- Use a PR for every change to main.
