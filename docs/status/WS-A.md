# Status — WS-A (Data and description views)
Last updated: 2026-11-30 by Samarth (Claude Code session)
Edited 2026-11-30 by Ganesh (FP3 cleanup PR `ws-b/fp3-cleanup`): status brought up to date; nothing else changed.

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
- **30-sample review per view** in audit §9 (quoted in the FP3 report). **Samarth: check the OK? column (Claude Code's first pass).**
  - `d0_queries`: 27/30 good.
  - `dcon`: the core description is faithful in 24/30. But 97% of all `dcon` texts carry a "should not be used" clause, often unsupported by the documentation, so the pilot's `dcon` mixes concision with invented negative guidance. This is said in the FP3 report ("Tasks and data").

## Blocked
- `d_errfb` needs HO-10 (WS-C) and DEC-6, after FP3.
- E-A2 needs HO-14 (the freeze), HO-5, and HO-6.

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
- Local `data/splits/` may predate `pilot` in the contract. If `pilot.jsonl` is missing, delete `splits/` and run `make data`.
- If a pilot tool list v3 arrives, rerun the same Delta job: only new tools are called. Then export again (with `--allow-failed` only if no run needs the failures).
- Before full-catalog generation (DEC-5): a policy for outputs cut at `max_tokens` (about 250 tools per view at the pilot rate), and a revised `dcon` prompt (the not-use clause only when the documentation states one).
- On Windows checkouts, 17 fixture tests fail because of line endings (`core.autocrlf`). With LF fixtures, all tests pass. The `.gitattributes` fix is with WS-0.
- Decisions still open for the team: DEC-5, DEC-7, DEC-8; keep or drop `craft_Vqa_query_52`; the `dcon` format and prompt; truncating long documents (with WS-C).
