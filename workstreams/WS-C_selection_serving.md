# WS-C — Selection and serving

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You own the LLM side of the system: the compute decision (DEC-1), model serving (used by both WS-A's generation and every selection run), the selector client, card rendering, the parser, and the runner that every experiment uses. You also own the model-scale question and the API reference model.

**Files you own**: `docs/status/WS-C.md`, `src/odtr/selection.py` (including the command that expands `configs/matrix.yaml` into runs), `slurm/` (only if DEC-1 provides a Slurm cluster), `docs/serving.md`, the compute-schedule view on the Project board, and tests for these modules. You propose the contents of `configs/matrix.yaml` and the selector and API-model entries in `configs/models.yaml`, both integration-owner reviewed. You propose changes to `prompts/selector_system.txt` and `prompts/card_template.txt`, which are protected.

**Seams you produce**: S-6 (run records, via the runner); the serving setup.
**Seams you consume**: S-3 views from WS-A, S-5 pools from WS-B. You co-own the S-6 record schema with WS-D.

**Decisions you own**: DEC-1 (compute and inference backend, team, due end of M2), DEC-2 (API model, team), DEC-9 (parser, team; fixed after the DEC-6 run, formally frozen at M4); DEC-6 with WS-A.

## FP4 sprint — do this first

FP4 is due Wednesday, December 16; the team aims to finish by Friday, December 11. Code is complete by Sunday, December 6. Until FP4 is submitted, this section takes priority over the milestone tasks below. Dates, handoffs, compute budget and the cut order: `TEAM.md` §3. FP3 is done: HO-4, HO-5 and HO-9 (FP3 scope) are in `docs/status/WS-C.md`.

You submit every Delta job for the team (only you can log in), and keep the compute budget. Following the professor's FP3 feedback, every job runs for under 60 minutes: short critical-path jobs on `gpuA40x4-interactive` (billed at twice the rate), long batches on `gpuA40x4` as chains of short jobs.

| Date | Task | Done when |
|---|---|---|
| Sat 5 | **Duplicate names (DEC-9):** two candidates in one pool can share a name (29 of 57 pilot parse failures). Make the cards distinguish them and the parser map to a tool ID; re-score the pilot records to show the effect | Parser tests pass; DEC-9 updated |
| Sat 5 | Pin Qwen3-4B (selector) and the DEC-2 API model in `configs/models.yaml`; DEC-2 recorded with a cost estimate (`gemini-2.5-flash` is deprecated). FP4 blocks in `configs/matrix.yaml` (`PLAN.md` Phase 10: unified, oracle, split, API) | `odtr selection expand` lists the 148 runs |
| Sun 6 | **Delta jobs for FP4:** one job script for any block, selector and partition, under 60 minutes, chained so each job resumes the block; the same for generation (WS-A) and embeddings (WS-B); `setup.sh` downloads Qwen3-4B; the dry run covers the new blocks. The kill-and-restart test: a job stopped by its time limit leaves no duplicate or lost records | Dry run passes on Delta → code complete |
| Mon 7 | **E-C1:** prompt and parser tuning on dev with Qwen3-1.7B and 8B (interactive partition); each revision in `docs/decisions.md`; parse-failure rates per model | Prompt and parser fixed |
| Mon 7 | **DEC-6 run:** the DEC-6 selector, `d0` prompt view, dev oracle pool → **HO-10** (to WS-A). Submit WS-A's generation pilot and full-catalog jobs, and WS-B's Tool-Embed jobs | Failures delivered |
| Tue 8 | Submit the `d_errfb` generation and the indexing jobs. The API check with the DEC-2 model. Lead the freeze review of prompts and parser | Freeze checklist ready |
| Wed 9 | Freeze (HO-14, all-member sign-off; `make freeze` is run by a person). Submit every block on the test split | Jobs queued |
| Wed 9–Thu 10 | Keep the blocks running; resubmit stopped jobs. **E-C3:** the API block on `api_subset` (key in `.env` only) | Every run's manifest is complete |
| Thu 10–Fri 11 | **E-C2 (H2):** the view effects across Qwen3-1.7B, 4B, 8B and the API model; the selector setup in Method. With WS-0: Introduction and Related Work | Drafted for the Overleaf paper |

**FP4 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| E-C1 and the DEC-6 run | dev oracle pools (HO-6, FP3 scope, delivered) | WS-B | — |
| Test-split blocks | HO-14 freeze, HO-6 test oracle, HO-8 and HO-12 pools | team, WS-B | Dry-run the blocks against the dev pools |
| E-C2 | HO-13 on the test runs; E-A2 and E-B3 complete | WS-D, WS-A, WS-B | Draft the table layout |

If the schedule slips, Qwen3-4B is first in the cut order, and the API block fourth (`TEAM.md` §3).

## Dependencies

Handoff IDs (HO-0 to HO-14) refer to the register in `TEAM.md` §7. Before each task, check that every handoff it needs is listed under **Delivered** in the producer's status file in `docs/status/`. If one is missing, warn the human, name the handoff and its owner, and use only the fallback listed here. Never build the missing piece yourself.

**What you need from others**

| Your task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 bootstrapped repo, frozen contracts | WS-0 | — |
| Runner on real dev data (M3) | HO-2 splits, HO-3 `d0` view | WS-A | Run against fixtures; do not write loaders or views |
| E-C1 prompt tuning and the DEC-6 run (M3) | HO-6 oracle pools frozen | WS-B | Tune nothing yet; test the client and parser on fixture pools. Do not build pools yourself |
| Pilot recheck on the DEC-1 backend and the API-model check (M4) | HO-8 retrieved pools | WS-B | Check the API client on oracle pools only |
| E-C3 API block (M5) | HO-14 freeze, HO-8, HO-12 | team, WS-B | — |
| E-C2 model-scale analysis (M6) | HO-13 analysis library, and the completed E-A2 and E-B3 runs | WS-D, WS-A, WS-B | Draft the comparison table layout |

**What others need from you**: HO-4 (WS-A, end of M2), HO-5 (WS-A, WS-B, WS-D, M3), HO-9 (WS-D, M3), HO-10 (WS-A, end of M3), and the DEC-1 decision (everyone, end of M2). HO-4 and DEC-1 gate WS-A's generation, which is the longest compute job in the project, so they come first.

## Tasks by milestone

### M1 — Onboarding
- Review the draft S-6 schema (run record and run manifest) in `src/odtr/contracts.py` together with WS-D. Request any changes before the contracts are frozen.
- Take over DEC-1 from the integration owner's notes. Pursue university cluster access, but don't wait on it: by the end of M2, propose a backend for generation and all reported runs, with a cost estimate for any paid option (generation is about 130k calls; selection about 22k calls per open selector).

### M2 — Components on fixtures
- A local development endpoint: llama.cpp or Ollama serving a quantized Qwen3-1.7B through the OpenAI-compatible API, documented in `docs/serving.md`. Use it to build and test the client, parser, and runner. The FP3 pilot also runs on it, reported only as a pilot (Rule 6 exception). Nothing run on it is reported in FP4.
- Once DEC-1 is decided: the reported-run backend (vLLM on a GPU, or the hosted endpoint), with the backend version and precision pinned in `configs/models.yaml` and documented in `docs/serving.md`. Verify that thinking is disabled for Qwen3 on it. Slurm templates only if DEC-1 provides a Slurm cluster.
- Client with token usage and latency capture; card renderer; parser per the proposed DEC-9 rule, with unit tests for every edge case in `PLAN.md` Phase 6.
- Runner: config whitelist, oracle manifest check, test-split lock, bounded async concurrency, resumability. Test the kill-and-restart case.
- Pin the selector revisions in `configs/models.yaml` (WS-A pins the generator, WS-B the embedders). Build the command in `selection.py` that expands `configs/matrix.yaml` into runs.
- Write `docs/serving.md` so WS-A, WS-B, and WS-D can launch their own jobs.

### M3 — Integration on real data
- Support WS-A's full-catalog generation runs on the same serving setup.
- **E-C1 (prompt and parser tuning, dev only)**: start as soon as WS-B freezes the oracle pools, on the DEC-1 backend (tuning on a local quantized model would not transfer). Tune the selector system prompt and card template on dev with Qwen3-1.7B and 8B. Log every revision in `docs/decisions.md`. Report parse-failure rates per model. As a diagnostic only, check position bias by reshuffling a dev sample; do not add it as a condition.
- **DEC-6 run**: the DEC-6 selector, with the tuned prompt, on the `d0` prompt view of the dev oracle pool. Hand the failures to WS-A for `d_errfb`. From this point the selector prompt and parser stay fixed; if either must change, the DEC-6 run and `d_errfb` are redone.
- Propose DEC-2 with a cost estimate.

### M4 — Error-feedback view and freeze (after FP3)
- Serve Qwen3-8B on the DEC-1 backend, and rerun a few FP3 pilot conditions on it to confirm the client, parser, and timings carry over. Run the API-model check with the DEC-2 model.
- Lead the freeze review of prompts and parser.

### M5 — Full runs
- Keep serving healthy for everyone's blocks and maintain the compute-schedule view on the Project board.
- **E-C3 (API model block)**: all condition blocks on the 200-query API subset, with the exact snapshot ID recorded.

### M6 — Analysis and paper
- **E-C2 (model-scale analysis, H2)**: compare the H1 deltas across Qwen3-1.7B, 4B, 8B, and the API model, using the runs from WS-A's and WS-B's blocks plus your own.
- Write the selector setup in Method and the H2 results.

## Experiments you own

**E-C1 — Prompt and parser tuning.** Reported briefly in Method (what was tuned, on what split, and the final parse-failure rates).

**E-C2 — Model scale (H2).** Does a smaller selector suffer more from retrieval-oriented text?

**E-C3 — API reference model.** Anchors the open-model results against a strong closed model.

## Done when
- Every member can launch a serving job and a run from `docs/serving.md`.
- Runner passes all invariant tests.
- E-C3 complete; E-C2 analysis and results subsection drafted.

## Kickoff prompt for Claude Code
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-C_selection_serving.md. You are working on WS-C only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-C.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP4 sprint" section of your workstream file: it takes priority over the milestone tasks until FP4 is submitted.
