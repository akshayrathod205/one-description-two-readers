# WS-A — Data and description views

Read with `PLAN.md` (spec) and `TEAM.md` (coordination).

## Scope

You produce everything the rest of the pipeline reads about tools and queries: the normalized datasets, the splits and gold sets, and all nine description views. You also run the prompt-only oracle block of the main experiment.

**Files you own**: `docs/status/WS-A.md`, `src/odtr/data.py`, `src/odtr/views/` (a package: `static.py`, `generation.py`, and `views.py` for the CLI), `prompts/gen_*.txt`, the `views` section of `configs/base.yaml` (editable until the freeze, with integration-owner review), `docs/data_audit.md`, and tests for these modules.

**Seams you produce**: S-1 (processed data), S-2 (splits), S-3 (views).
**Seams you consume**: WS-C's serving setup (for generation), WS-C's dev logs (for `d_errfb`), WS-B's pools and WS-C's runner (for E-A2).

**Decisions you own**: DEC-5 (generator, team), DEC-6 (with WS-C), DEC-7 (`dfull`), DEC-8 (padding).

## FP3 sprint — do this first

The team aims to finish FP3 by Monday, November 23, when the professor expects a progress report on everything completed. The official deadline is now November 30: anything still waiting on compute by November 23 is named in the report and finished by November 30. Until it is submitted, this section takes priority over the milestone tasks below, which resume after FP3. Pilot spec: `PLAN.md` Phase 9. Handoff dates: `TEAM.md` §3.

| Day | Task | Done when |
|---|---|---|
| Tue 17 | Find ToolRet, Tool-REX, and ToolEQ, and download them to `$ODTR_DATA_ROOT/raw/`. Record the exact sources (repo or dataset ID, commit or release) in a new `docs/data_audit.md` | Raw data is on disk and the sources are written down |
| Wed 18 | Review S-1, S-2, S-3 in `src/odtr/contracts.py`, including the new `pilot` split | You've told WS-0 "OK" or listed changes |
| Wed 18 | Real loaders. Answer audit questions 1, 3, 5, 6 (`PLAN.md` Phase 1). Decide DEC-7 and record it | The team skims the audit at the check-in |
| Wed 18 | Splits and gold sets, plus the `pilot` split (10 dev queries per category, seeded) → **HO-2 (FP3 scope)** | Split tests pass on real data |
| Thu 19 | The six static views (`d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `d0_pad`) for the whole catalog, validated. Decide DEC-8 and record it → **HO-3 (FP3 scope)** | View files exist; view stats are in `docs/data_audit.md` |
| Thu 19 | Generation prompts for `d0_queries` (5 queries, Re-Invoke style) and `dcon`. Generation code with the Rule 3 test | Tests pass against a mocked client |
| Thu–Fri | Rule 8 pilot exception in `src/odtr/views/`: generated views may cover a subset of tools, and validation reports which ones | Test for the exception |
| Fri 20 | Generate `d0_queries` and `dcon` for every tool on WS-B's pilot tool list, on WS-C's Ollama endpoint. Commit the files to `results/pilot/data/views/` → **HO-7 (FP3 scope)** | Generated views validate; 30 samples per view are in `docs/data_audit.md` |
| Sat 21 | Write the report section "Tasks and data": ToolRet, the filtering, the splits, how the views are built | Draft is in the shared report |

The other members rebuild your data and views on their own machines with `make data` and `make views`, so they don't need your files; only the generated pilot views get committed (`TEAM.md` §5).

**Deferred until after FP3, not dropped:**
- the rest of the data audit;
- the 200-tool generation pilot and full-catalog generation (DEC-5 for the full run, on the DEC-1 backend);
- `d_errfb`;
- E-A2.

**FP3 dependencies**

| Task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 (FP3 scope) frozen contracts | WS-0 | Build against the draft contracts and fixtures; expect small changes |
| Generation for pilot tools | HO-4 (FP3 scope) local Ollama endpoint, `docs/serving.md` | WS-C | Test generation code against a mocked client |
| Generation for pilot tools | Pilot tool list | WS-B | Test on the tools in the fixture pools |

## Dependencies

Handoff IDs (HO-0 to HO-14) refer to the register in `TEAM.md` §7. Before each task, check that every handoff it needs is listed under **Delivered** in the producer's status file in `docs/status/`. If one is missing, warn the human, name the handoff and its owner, and use only the fallback listed here. Never build the missing piece yourself.

**What you need from others**

| Your task | Needs | From | Until it is delivered |
|---|---|---|---|
| Everything | HO-0 bootstrapped repo, frozen contracts | WS-0 | — |
| Generation pilot and full-catalog generation (M3) | HO-4 inference endpoint on the DEC-1 backend | WS-C | Draft prompts; test the generation code against a mocked LLM client. Do not write serving code, Slurm scripts, or your own model loader |
| `d_errfb` (M4) | HO-10 DEC-6 failures | WS-C | Write and test the guideline-summarizing code on fixture failure records |
| E-A2 oracle block (M5) | HO-14 freeze, plus HO-5 and HO-6 | team, WS-C, WS-B | — (test runs are blocked until the freeze) |
| H1 selection results (M6) | HO-13 analysis library | WS-D | Draft text from pilot numbers |

**What others need from you**: HO-2 (WS-B, WS-C, WS-D, M2), HO-3 (WS-B, WS-C, M2), HO-7 (WS-B, M3), HO-11 (WS-B, M4). WS-B is the main consumer; deliver `d0` before the other static views so WS-B's replication can start.

## Tasks by milestone

### M1 — Onboarding
- Review the draft S-1, S-2, S-3 schemas in `src/odtr/contracts.py` and their fixtures. Request any changes before the contracts are frozen.
- Start the data audit immediately (`PLAN.md` Phase 1), using the data-source notes the integration owner left in `docs/data_audit.md`. Download raw data to `$ODTR_DATA_ROOT/raw/` on your machine. Processed data stays local; others rebuild it with `make data` (`TEAM.md` §5).

### M2 — Components on fixtures
- Real loaders for ToolRet, Tool-REX, ToolEQ; join checks; `docs/data_audit.md` complete. **Gate**: team review.
- Resolve DEC-7 (is Tool-REX's full document released? what template?) and DEC-8. Record both.
- Splits and gold sets (`PLAN.md` Phase 2).
- Static views: `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`, `d0_pad`; validation; view stats in `docs/data_audit.md`.
- Draft generation prompts for `d0_queries` (adapted from Re-Invoke, 5 queries) and `dcon`. Propose DEC-5, and pin the generator revision in `configs/models.yaml` once it is agreed.

### M3 — Integration on real data
- **E-A1 part 1 (generation pilot)**: run both generation prompts on a 200-tool stratified sample. Write 30 samples per view to the generated-samples section of `docs/data_audit.md` and review them with the team. Revise once if needed, then freeze the generation prompts.
- Full-catalog generation for `d0_queries` and `dcon` on the DEC-1 backend through WS-C's endpoint. Batched and resumable; log prompt, output, and generator revision per tool. Book it on the compute schedule first, with a cost estimate if it is a paid endpoint.
- Assert in tests that generation inputs contain no query text (Rule 3).

### M4 — Error-feedback view and freeze (after FP3)
- **`d_errfb`**: from WS-C's DEC-6 failures (`d0` prompt view, dev oracle pool), write the error-feedback guidelines, apply them once to every tool, and build `d_errfb`. Hand it to WS-B for indexing. It must be validated before the freeze.
- Generated views cover the whole catalog by the freeze, which ends the Rule 8 pilot exception.

### M5 — Full runs
- **E-A2 (prompt-only oracle block)**: all nine views on the frozen oracle pool, for Qwen3-1.7B, 4B, and 8B, test split. 5,400 calls per selector. Make sure every run's manifest is complete, so it appears in the generated registry.

### M6 — Analysis and paper
- Write the "Data and description views" part of Method.
- Write the H1 selection-side results: ΔAcc_orc per view vs `d0` with CIs, and the length-matched contrast (`dfull` vs `d0_pad`), using WS-D's analysis library.

## Experiments you own

**E-A1 — View construction and quality.** Output: the view-stats and generated-samples sections of `docs/data_audit.md` (length distribution per view, field coverage, samples), and a generation log. This is reported in Method and in an appendix.

**E-A2 — Prompt-only oracle block.** This is the cleanest test of H1's selection side, since the candidate set is identical across views. It also answers whether `dfull`'s effect is content or length.

## Done when
- Nine view files pass validation, with identical tool sets (Rule 8).
- Splits and gold sets pass determinism and disjointness tests.
- E-A2 runs are complete and registered; results subsection drafted.

## Kickoff prompt for Claude Code
> Read CLAUDE.md, PLAN.md, TEAM.md, and workstreams/WS-A_data_views.md. You are working on WS-A only. Follow the session protocol in CLAUDE.md: read every file in docs/status/ first, and check the Dependencies table in your workstream file before each task. If a handoff you need is not delivered, warn me, name its owner, and use only the listed fallback; never build another workstream's component. Edit only the files listed under "Files you own" plus their tests, with the exceptions in `TEAM.md` §2. Update docs/status/WS-A.md before you finish. Never commit, push, or run gh: end with a summary and a suggested commit message, and I will review and commit. The repo is already bootstrapped. Start with the "FP3 sprint" section of your workstream file: it takes priority over the milestone tasks until FP3 is submitted.
