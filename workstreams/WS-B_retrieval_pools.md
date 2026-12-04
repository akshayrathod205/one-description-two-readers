# WS-B — Retrieval and candidate pools

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You build the retrieval stage, prove it reproduces published numbers, and produce every candidate pool the selector sees. You also run the retrieval block and the unified end-to-end block of the main experiment.

**Files you own**: `docs/status/WS-B.md`, `src/odtr/retrieval.py`, `src/odtr/pools.py`, the `retrieval` section of `configs/base.yaml` (editable until the freeze, with integration-owner review), `docs/replication.md`, and tests for these modules.

**Seams you produce**: S-4 (retrieval cache), S-5 (pools and oracle manifest).
**Seams you consume**: S-1–S-3 from WS-A (use fixtures until real data lands), WS-C's runner (for E-B3).

**Decisions you own**: DEC-3 (dense retriever for oracle and split pools, team), DEC-4 (query instructions).

## FP4 sprint — do this first

FP4 is due Wednesday, December 16; the team aims to finish by Friday, December 11. Code is complete by Sunday, December 6. Until FP4 is submitted, this section takes priority over the milestone tasks below. Dates, handoffs, compute budget and the cut order: `TEAM.md` §3. FP3 is done: HO-6 and HO-8 (FP3 scope) are in `docs/status/WS-B.md`.

Akshay submits every Delta job. Your part is to make each GPU step one documented command (as `scripts/delta/embed.sbatch` does for the Qwen3 embeddings), check the dry run, and check the outputs. Every GPU job runs for under 60 minutes.

The existing Qwen3 and BM25 caches already cover every ToolRet query, so the test pools for the static views and the test oracle need no new GPU work.

| Date | Task | Done when |
|---|---|---|
| Sat 5 | **E-B1 Part 1** for BM25 and Qwen3-Embedding-0.6B from the existing caches, against the Tool-REX numbers in `docs/replication.md` (gate: within one point on Recall@10 and nDCG@10). Resolve DEC-4 for both embedders. If DEC-4 changes the Qwen3 query instruction, the Qwen3 caches are rebuilt on Delta (about 1.2 GPU-hours) before the test oracle is frozen | Results in `docs/replication.md`; DEC-4 decided |
| Sat 5 | Tool-Embed-0.6B settings in the `retrieval` section of `configs/base.yaml` (the model is pinned); the embed job works for it | Tests pass; dry run passes |
| Sun 6 | **Test pools:** retrieved pools for the static index views (BM25, Qwen3) and the **test oracle pool** (Qwen3 `d0`, DEC-3), validated and frozen with a new manifest (Rule 2) → **HO-6** | `validate_pools` passes; digest in your status file |
| Sun 6 | The indexing commands for the generated views ready: BM25 (where it runs, given the full views come from Delta), Qwen3 and Tool-Embed | Commands documented → code complete |
| Mon 7 | Tool-Embed-0.6B on the five static views (Akshay runs it, about 1.2 GPU-hours); E-B1 Part 1 for Tool-Embed | Results in `docs/replication.md` |
| Tue 8 | Index `d0_queries` and `dcon` with all three retrievers; their test pools; **E-B1 Part 2** (`dfull`) → **HO-8** | Pools validate |
| Wed 9 | Index `d_errfb` and build its test pools → **HO-12**. Freeze sign-off (HO-14): the `retrieval` section and the pools | Signed in the PR |
| Wed 9–Thu 10 | **E-B3:** check the unified block (8 views × 3 retrievers × 3 Qwen3 selectors, test split, 14,400 calls per selector) as it comes back. **E-B2:** final retrieval metrics with CIs; `d_errfb` also over non-dev queries | Every run's manifest is complete |
| Thu 10–Fri 11 | H1 retrieval results (ΔRecall@10 per view), end-to-end results (Acc_ret, fixed/broken at retrieval), the retrieval setup in Method | Drafted for the Overleaf paper |

**FP4 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| Indexing generated views | HO-7, HO-11 | WS-A | Index the static views with Tool-Embed first |
| E-B3 | HO-14 freeze, the FP4 blocks in `configs/matrix.yaml` | team, WS-C | Prepare and check run configs only |
| Results | HO-13 on the test runs | WS-D | Retrieval metrics come from your own `retrieval.py` |

If the schedule slips, Tool-Embed-0.6B is third in the cut order (`TEAM.md` §3).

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
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-B_retrieval_pools.md. You are working on WS-B only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-B.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP4 sprint" section of your workstream file: it takes priority over the milestone tasks until FP4 is submitted.
