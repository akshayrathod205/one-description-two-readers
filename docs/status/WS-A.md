# Status — WS-A (Data and description views)
Last updated: 2026-12-06 by Samarth (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-2 (FP3 scope): processed data and splits (S-1, S-2).** Merged in PR #7 (`ws-a/static-views`, which includes `ws-a/loaders-splits`).
  - Rebuild locally with `make data`, after downloading the raw data (README, "Get the raw data").
  - 44,453 tools and 7,960 queries; dev 300, test 600, api_subset 200, pilot 30.
  - Splits manifest for dev, test, and api_subset: `sha256:a206f565ef90538607c5b7f0264ecaa34384a3baa52fb163853e39118acc160a`. Adding `pilot.jsonl` changes the manifest hash, not the three files.
  - Gold = the labeled tool only (ToolEQ not released).
- **HO-3 (FP3 scope): the six static views (S-3) for the whole catalog.** Merged in PR #7.
  - Rebuild with `make views` (seconds).
  - `dfull` is byte-identical to Tool-REX's released document, and `d0_pad` matches `dfull`'s length (DEC-7, DEC-8). File hashes are in `docs/data_audit.md` §8.
- **HO-7 (FP3 scope): `d0_queries` and `dcon` for the pilot tools. Merged in PR #26 (`ws-a/pilot-v3`, 2026-11-30).**
  - Generated on Delta by WS-C (job 24764394, 2026-11-30): Qwen3-8B @ `b968826`, vLLM 0.33.0, bf16, temperature 0, `max_tokens` 512, no retries (DEC-5). Tools: pilot tool list v2 (683).
  - `results/pilot/data/views/dcon.parquet`: 683/683, `sha256:90883cd6decb64cdcfecc0489deab629805d8a5084f7884555cb8ab33454f084`.
  - `results/pilot/data/views/d0_queries.parquet`: 679/683, `sha256:e58d7baa5077dce9b49907bb6f15a73d55c056c4b8282394a1c2285d506c4160`.
  - Logs: `results/pilot/logs/views/dcon.jsonl` (`sha256:056780f9…`), `results/pilot/logs/views/d0_queries.jsonl` (`sha256:fef81d35…`). These hashes are for the LF files as committed; a Windows checkout with `core.autocrlf` changes them locally.
  - Get them with `make pilot-inputs`. `odtr views check`: Rule 8 OK, with the pilot exception.
  - **4 `d0_queries` failures, kept as failures** (decided 2026-11-30): `toolACE_tool_15818`, `toolACE_tool_6809`, `toolbench_tool_11284`, `toolbench_tool_685`, all cut at `max_tokens`. None is in the oracle pool, the only pool the pilot uses with `d0_queries`, so all 22 pilot runs per selector can run (WS-C ran all 22 for 8B). Details: audit §9, DEC-5.
  - New: `odtr views export --allow-failed`, which exports a view without tools whose logged call failed and lists them. Never-called tools still refuse. Tested (`test_export_allow_failed_needs_a_logged_failure`).

## In progress
- **FP4 code complete** on `ws-a/fp4-code-complete` (2026-12-06). Files: `src/odtr/views/{generation,files,views,__init__}.py`, `prompts/gen_dcon.txt`, the `views` section of `configs/base.yaml`, DEC-5 in `docs/decisions.md`, `docs/data_audit.md` §10, tests.
  - **Resume after a time limit:** a log line cut off mid-write is removed before the next run appends, and that tool is called again; no tool is lost or repeated (tested). A corrupt line inside a log raises.
  - **One setting per log:** each entry records `max_tokens`; resuming a log written with another `max_tokens` or another prompt is refused (`LogMismatchError`). On Delta, the pilot logs and old `_mock` output must be moved aside before the first FP4 job (§10).
  - **DEC-5 FP4 policy (proposed; team confirms at the sync):** `max_tokens` 1024 for every tool and view (3 of the 4 pilot cuts were long valid outputs, 1 was degenerate); outputs still cut or unparseable fall back to `d0` with `--fallback-d0`, logged and counted.
  - **`dcon` prompt revised:** the not-use clause only when the documentation states a restriction; inputs called required only when marked required.
  - **`d_errfb` commands:** `odtr views errfb-guidelines --records <DEC-6 records>` (dev only, Rule 3, writes `views/logs/d_errfb_guidelines.json`), then `odtr views generate --view d_errfb`. Tested end to end with `--mock` on fixture data.
  - **`views check --strict`** now also requires every view to cover every catalog tool.
  - **`odtr views sample-tools`**: the seeded, stratified 200-tool list for the generation pilot. Drawn and committed: `results/fp4/gen_pilot_tools.json` (code 67, customized 67, web 66).
  - **`odtr views report --view <view>`**: counts, failures by error, `d0` fallbacks, completion tokens, the not-use sentence rate (`dcon`, `d_errfb`) against the source documents, and both SHA-256s, to check and record HO-7 and HO-11. On the pilot `dcon`: 671/683 texts vs 8/683 source documents.
  - Full-catalog generation checked locally with `--mock` on the real catalog: Rule 3 check about 20 s, full write about 30 s, full skip on resume about 6 s.
  - Paper draft (Method "Data and description views", H1 selection results with placeholders for the test numbers) given to Samarth for Overleaf; not in the repo.
  - The commands for Akshay are in `docs/data_audit.md` §10, "FP4: full-catalog generation".
- **30-sample review per view** in audit §9 (quoted in the FP3 report). **Samarth: check the OK? column (Claude Code's first pass).**
  - `d0_queries`: 27/30 good.
  - `dcon`: the core description is faithful in 24/30. But 97% of all `dcon` texts carry a "should not be used" clause, often unsupported by the documentation, so the pilot's `dcon` mixes concision with invented negative guidance. This is said in the FP3 report ("Tasks and data").

## Blocked
- Generation pilot and full catalog (HO-7): code ready; waiting on WS-C's FP4 Delta generation job (under 60 minutes, chained) and Akshay submitting it (Mon 7).
- `d_errfb` for the catalog (HO-11): code ready; waiting on HO-10, the DEC-6 failures (WS-C, Mon 7). DEC-6 (which selector) is still open, with WS-C.
- E-A2 needs HO-14 (the freeze) and HO-6 for test (WS-B: only the dev oracle pool is delivered).

## Done (internal, not handoffs)
- Data audit Q1–Q7. DEC-7 and DEC-8 proposed; DEC-5 updated for Delta.
- FP3 report section "Tasks and data" (folded into the submitted FP3 report; the `fp3_report.md` draft was removed).
- The Rule 3 catalog overlap (`craft_Vqa_tool_522` contains `craft_Vqa_query_52`'s text) is allowed and logged (audit §6).
- The generation client is tested against a fake OpenAI-compatible endpoint:
  - request fields, thinking stops the run, no retries on a 500;
  - output cut at `max_tokens` and prompts too long for the context window are failures;
  - 5 errors in a row stop the run; concurrency; Rule 3 is checked before any call.
  - Run against vLLM on Delta for the pilot (job 24764394).

## Notes for next session
- **For the Sun 6 sync:** confirm DEC-5's FP4 policy (`max_tokens` 1024, `d0` fallback); tell Akshay to move the pilot logs and `views/_mock` aside on Delta before the dry run (`LogMismatchError` otherwise), and that WS-C's generation job should call the §10 commands (`--fallback-d0`, no `--tool-ids`).
- Mon 7, when the generation pilot comes back: `odtr views report` and `odtr views samples` for both views, paste the samples into §9, mark the OK? column, check the not-use rate fell, then freeze the prompts. Any prompt change after that needs a fresh log.
- Mon 7–Tue 8: HO-7 and HO-11 are delivered by recording the `odtr views report` hashes and counts under Delivered.
- Wed 9 freeze sign-off: `odtr views check --strict` must pass on the machine that runs the test block.
- Thu 10–Fri 11: fill the ⟨…⟩ in the paper draft from `make analyze` (HO-13).
- Local `data/splits/` may predate `pilot` in the contract. If `pilot.jsonl` is missing, delete `splits/` and run `make data`.
- If a pilot tool list v3 arrives, rerun the same Delta job: only new tools are called. Then export again (with `--allow-failed` only if no run needs the failures).
- Before full-catalog generation (DEC-5): a policy for outputs cut at `max_tokens` (about 250 tools per view at the pilot rate), and a revised `dcon` prompt (the not-use clause only when the documentation states one).
- On Windows checkouts, 17 fixture tests fail because of line endings (`core.autocrlf`). With LF fixtures, all tests pass. The `.gitattributes` fix is with WS-0.
- Decisions still open for the team: DEC-5, DEC-7, DEC-8; keep or drop `craft_Vqa_query_52`; the `dcon` format and prompt; truncating long documents (with WS-C).
