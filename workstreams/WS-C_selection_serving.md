# WS-C — Selection and serving

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You own the LLM side of the system: the compute decision (DEC-1), model serving (used by both WS-A's generation and every selection run), the selector client, card rendering, the parser, and the runner that every experiment uses. You also own the model-scale question and the API reference model.

**Files you own**: `docs/status/WS-C.md`, `src/odtr/selection.py` (including the command that expands `configs/matrix.yaml` into runs), `slurm/` (only if DEC-1 provides a Slurm cluster), `docs/serving.md`, the compute-schedule view on the Project board, and tests for these modules. You propose the contents of `configs/matrix.yaml` and the selector and API-model entries in `configs/models.yaml`, both integration-owner reviewed. You propose changes to `prompts/selector_system.txt` and `prompts/card_template.txt`, which are protected.

**Seams you produce**: S-6 (run records, via the runner); the serving setup.
**Seams you consume**: S-3 views from WS-A, S-5 pools from WS-B. You co-own the S-6 record schema with WS-D.

**Decisions you own**: DEC-1 (compute and inference backend, team, due end of M2), DEC-2 (API model, team), DEC-9 (parser, team; fixed after the DEC-6 run, formally frozen at M4); DEC-6 with WS-A.

## FP3 sprint — do this first

The team aims to finish FP3 by Monday, November 23, when the professor expects a progress report on everything completed. The official deadline is now November 30: anything still waiting on compute by November 23 is named in the report and finished by November 30. Until it is submitted, this section takes priority over the milestone tasks below, which resume after FP3. Pilot spec: `PLAN.md` Phase 9. Handoff dates: `TEAM.md` §3.

| Day | Task | Done when |
|---|---|---|
| Tue 17 | Ollama serving Qwen3-8B and Qwen3-1.7B (4-bit) through its OpenAI-compatible API, with thinking disabled and checked on a few calls. Pin each model's Ollama tag and digest in the `snapshot` field of `configs/models.yaml`. Write `docs/serving.md` → **HO-4 (FP3 scope)**. WS-A's generation takes any client object with a `name` (its key in `configs/models.yaml`) and a `complete(prompt: str) -> str` method (`odtr.views.Generator`); say in `docs/serving.md` how to build one from your client | WS-A can call the endpoint from `docs/serving.md` alone |
| Wed 18 | Review S-6 with WS-D | You've told WS-0 "OK" or listed changes |
| Wed 18 | Parser (DEC-9, recorded as proposed) with every edge case from `PLAN.md` Phase 6. Tool names are not unique (audit Q6: 535 names are shared by 1,116 tools, and two candidates in one pool can share a name), so map names to tool IDs within the pool, and decide what a duplicate name in a pool means. OpenAI-compatible client with token and latency capture. Card renderer | Parser and client tests pass |
| Thu 19 | Runner: async with bounded concurrency; resume, with the kill-and-restart test; `pilot` split reading the dev pools; the Rule 8 pilot check (refuse a pool tool missing from the prompt view). Pilot block in `configs/matrix.yaml` and the expansion command → **HO-5 (FP3 scope)** | The fixture pipeline runs through the real client against Ollama |
| Fri 20 | `make pilot-inputs`, then the pilot runs (22 per selector) as soon as the pools land. The Gemini check (about 60 calls; key in `.env` only) | Every run's manifest says complete, or its failure is recorded |
| Sat 21 | Finish runs. Copy the pilot records to `results/pilot/runs/` → **HO-9 (FP3 scope)**. Write the report sections: system and conditions (architecture diagram, model IDs, settings), and with WS-D the FP4 plan | Drafts are in the shared report |

If your laptop has less than 16 GB of RAM, hand the run commands to the member with the most RAM; the README must be enough for them.

**Deferred until after FP3, not dropped:**
- DEC-1 and the GPU backend (vLLM), after the professor's answer;
- E-C1 prompt tuning, the DEC-6 run, and DEC-2;
- Slurm templates;
- E-C2 and E-C3.

**FP3 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 (FP3 scope) frozen contracts | WS-0 | Build against the draft contracts and fixtures; expect small changes |
| Pilot runs | HO-2 and HO-3 (FP3 scope); download the raw data (README) and rebuild the data and views locally with `make data views` | WS-A | Test the runner on fixtures |
| Pilot runs | HO-6 + HO-8 (FP3 scope) pools | WS-B | Test the runner on fixture pools; do not build pools yourself |
| Oracle and split runs with `d0_queries` or `dcon` | HO-7 (FP3 scope) | WS-A | Run the other conditions first |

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
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-C_selection_serving.md. You are working on WS-C only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-C.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP3 sprint" section of your workstream file: it takes priority over the milestone tasks until FP3 is submitted.
