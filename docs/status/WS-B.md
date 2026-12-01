# Status — WS-B (Retrieval and pools)
Last updated: 2026-11-30 by Ganesh (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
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
- Branch `ws-b/fp3-cleanup` (FP3 submission cleanup, with the team's files listed in the PR):
  - README section "Reproduce the FP3 pilot" (metric summaries, sample records, running a condition or a block);
  - `docs/pilot.md` filled in from the committed tables;
  - `fp3_report.md` and the assignment template `FP3_ Harness.pdf` removed (superseded by the submitted report);
  - the 84 raw-data files under `data/` untracked (Rule 10);
  - status files of WS-0, WS-A and WS-D brought up to date.

## Blocked
- Nothing for FP3.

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
- `JAVA_HOME=/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, `ODTR_DATA_ROOT=<repo>/data` (export it; there is no `.env` in this checkout).
- **The oracle is frozen (Rule 2).** Do not rerun `odtr pools build-oracle` for dev. A change needs a team decision and a new digest.
- DEC-3 is marked decided (WS-B owns the entry; `TEAM.md` §2).
- The Delta archives and logs are kept outside the repo, in `fp3_progress_report/embeddings/`.
- The FP3 report's retrieval numbers come from `docs/replication.md` §5–§7; if they change, update both.
- After FP3: the replication gate, DEC-4, Tool-Embed, test pools, the BM25 library question (`docs/replication.md` §4).
- Use a PR for every change to main.
