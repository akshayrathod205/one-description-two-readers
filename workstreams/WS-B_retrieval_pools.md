# WS-B — Retrieval and candidate pools

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You build the retrieval stage, prove it reproduces published numbers, and produce every candidate pool the selector sees. You also run the retrieval block and the unified end-to-end block of the main experiment.

**Files you own**: `docs/status/WS-B.md`, `src/odtr/retrieval.py`, `src/odtr/pools.py`, the `retrieval` section of `configs/base.yaml` (editable until the freeze, with integration-owner review), `docs/replication.md`, and tests for these modules.

**Seams you produce**: S-4 (retrieval cache), S-5 (pools and oracle manifest).
**Seams you consume**: S-1–S-3 from WS-A (use fixtures until real data lands), WS-C's runner (for E-B3).

**Decisions you own**: DEC-3 (dense retriever for oracle and split pools, team), DEC-4 (query instructions).

## FP3 sprint — do this first

The team aims to finish FP3 by Monday, November 23, when the professor expects a progress report on everything completed. The official deadline is now November 30: anything still waiting on compute by November 23 is named in the report and finished by November 30. Until it is submitted, this section takes priority over the milestone tasks below, which resume after FP3. Pilot spec: `PLAN.md` Phase 9. Handoff dates: `TEAM.md` §3.

| Day | Task | Done when |
|---|---|---|
| Tue 17 | Set up BM25 (Pyserini needs a JDK) and `sentence-transformers` with PyTorch on your Mac (`mps`). Check your chip, RAM, and free disk. If Pyserini won't install within a few hours, use a pure-Python BM25 for the pilot and note it (`PLAN.md` Phase 4) | A BM25 query and an embedding call both work |
| Wed 18 | Review S-4 and S-5 in `src/odtr/contracts.py` | You've told WS-0 "OK" or listed changes |
| Wed 18 | Retrieval and metrics (Recall@10, MRR, nDCG@10) on fixtures. Propose DEC-3 (Qwen3-Embedding-0.6B). Pin its revision in `configs/models.yaml` | Metric tests pass on hand-computed examples |
| Thu 19 | Once HO-3 lands: download the raw data (README, "Get the raw data"), build the views yourself with `make data views` (seconds; `make views` writes the six static views, and `d0_pad` is a prompt-only view, not an index view), then BM25 over the five static index views (`d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`). Retrieval metrics on all queries. Send WS-A the **pilot tool list**: every tool in the top 10 of any pilot query | WS-A has the list |
| Thu–Fri | Embed the five static index views and the queries with Qwen3-Embedding-0.6B. If that's too slow, embed `d0` and `dfull` first (the oracle and split pools need them) and use BM25 alone for the others | Dense retrieval results for each embedded view |
| Fri 20 | Dev retrieved pools (each index view × retriever) and dev oracle pools (`d0` ranking of Qwen3-Embedding-0.6B, gold injection, seeded shuffle, `MANIFEST.json`). Update the pilot tool list if the dense pools add tools. Commit the pools to `results/pilot/data/pools/` → **HO-6 + HO-8 (FP3 scope)** | `validate_pools` passes; gold-injection rate per category recorded |
| Sat 21 | Write the report section "Retrieval and pools", with the retrieval metrics table | Draft is in the shared report |

Embeddings, indexes, and retrieval caches stay on your Mac. Only the pool files go into git: they are small, and nobody else should have to redo the embedding (`TEAM.md` §5).

**Deferred until after FP3, not dropped:**
- E-B1 (the replication gate, both parts) and DEC-4;
- Tool-Embed-0.6B;
- the test pools;
- indexing the generated views and `d_errfb`;
- E-B2 and E-B3.

**FP3 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 (FP3 scope) frozen contracts | WS-0 | Build against the draft contracts and fixtures; expect small changes |
| Real retrieval and pools | HO-2 and HO-3 (FP3 scope) | WS-A | Build and test against fixtures; do not write data loaders or view builders |

## Dependencies

Handoff IDs (HO-0 to HO-14) refer to the register in `TEAM.md` §7. Before each task, check that every handoff it needs is listed under **Delivered** in the producer's status file in `docs/status/`. If one is missing, warn the human, name the handoff and its owner, and use only the fallback listed here. Never build the missing piece yourself.

**What you need from others**

| Your task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 bootstrapped repo, frozen contracts | WS-0 | — |
| Real BM25 and dense retrieval (M2) | HO-2 queries and gold sets, HO-3 `d0` view | WS-A | Build and test against fixtures; do not write data loaders or view builders |
| Indexing generated views (M3) | HO-7 `d0_queries`, `dcon` | WS-A | Index the static views first |
| Indexing `d_errfb` (M4) | HO-11 `d_errfb` | WS-A | — |
| E-B3 (M5) | HO-5 runner | WS-C | Prepare run configs only; do not write a selector client or runner |
| E-B3 on the test split (M5) | HO-14 freeze | team | — |
| Results subsections (M6) | HO-13 analysis library | WS-D | Retrieval metrics come from your own `retrieval.py`; selection results wait |

**What others need from you**: HO-6 (WS-A, WS-C, WS-D, M3), HO-8 (WS-A, WS-C, WS-D, end of M3), HO-12 (all, M4). HO-6 is the most time-sensitive handoff in M3: WS-C's prompt tuning cannot start without it, so do the `d0` replication and oracle pools before indexing anything else.

## Tasks by milestone

### M1 — Onboarding
- Review the draft S-4 and S-5 schemas in `src/odtr/contracts.py` and their fixtures. Request any changes before the contracts are frozen.

### M2 — Components on fixtures
- BM25 via Pyserini (default parameters) and dense retrieval (Qwen3-Embedding-0.6B, Tool-Embed-0.6B, FAISS inner product over normalized vectors). Cache embeddings. Embedding runs on your own machine: a 4 GB GPU handles a 0.6B embedder, while CPU-only takes hours per view, so run full-catalog embeddings overnight. Share pools by committing them (`TEAM.md` §5); embeddings and caches stay on your machine.
- Metrics: Recall@10, MRR, nDCG@10, unit-tested on hand-computed examples.
- Read Tool-REX's code and paper. Transcribe their reported numbers into `docs/replication.md` with table references. Resolve DEC-4 (query instructions must match theirs). Propose DEC-3. Pin the embedder revisions in `configs/models.yaml`.
- As soon as WS-A's real `d0` lands, run all three retrievers on it.

### M3 — Integration on real data
Do these in order; the first two unblock WS-C.
- **E-B1 Part 1 (`d0` replication)**: all three retrievers, all ToolRet queries. **Gate**: within one point of Tool-REX on Recall@10 and nDCG@10. If outside tolerance, investigate (instructions, tokenization, document template, ID joins) and report. Do not tune to close the gap without team approval.
- Build the oracle pools for dev and test (`d0` ranking of the DEC-3 retriever, gold injection at rank 10, seeded shuffle). Validate, write `MANIFEST.json`, freeze, and tell WS-C. Report the gold-injection rate per category in `docs/replication.md`.
- Index every remaining view as WS-A delivers it. Cache top 100 per (index view, retriever). Build the retrieved pools (top 10).
- **E-B1 Part 2 (`dfull` replication)**: same check for `dfull`. Required before the freeze.

### M4 — Error-feedback view and freeze (after FP3)
- Index `d_errfb` as soon as WS-A delivers it, and build its retrieved pools.
- Check that the FP3 pilot pools match pools rebuilt after the replication gate passes. If retrieval changed, report it to the team before the freeze.

### M5 — Full runs
- **E-B2 (retrieval block)**: final retrieval metrics for every index view × retriever on all queries, with CIs. For `d_errfb`, also report them over non-dev queries only, since dev failures shaped its rewrite.
- **E-B3 (unified retrieved-pool block)**: 8 views × 3 retrievers, for Qwen3-1.7B, 4B, and 8B, test split. 14,400 calls per selector. This is the largest block; split it into jobs per retriever, and make sure every run's manifest is complete.

### M6 — Analysis and paper
- Write the retrieval setup in Method, the H1 retrieval-side results (ΔRecall@10 per view), and the end-to-end results (Acc_ret per condition, with the fixed/broken counts at the retrieval stage).

## Experiments you own

**E-B1 — Tool-REX replication.** This validates the whole retrieval stage. It goes in the paper as a sanity check.

**E-B2 — Retrieval block.** Which views help which retriever. Half of the RQ1 conflict.

**E-B3 — Unified end-to-end block.** What a practitioner who uses one description for both readers would observe.

## Done when
- Replication gate passed and documented.
- All caches and pools exist with manifests; oracle pools frozen; validation passes.
- E-B2 and E-B3 runs complete and registered; results subsections drafted.

## Kickoff prompt for Claude Code
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-B_retrieval_pools.md. You are working on WS-B only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-B.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP3 sprint" section of your workstream file: it takes priority over the milestone tasks until FP3 is submitted.
