# Status — WS-A (Data and description views)
Last updated: 2026-12-11 by Samarth (Claude Code session; branch `agentic` from main at `b158b58`)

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
- **`views check --strict` skips cut views** (branch `ws-a/views-check-cut`, 2026-12-13; made by Akshay with Samarth's OK, reported by Ganesh). After DEC-15 cut `d_errfb`, `--strict` failed with `missing views ['d_errfb']`. It now checks every view not in `manifest.CUT_VIEWS`, as the freeze does. `src/odtr/views/views.py` (`check_cmd`), new test `test_cli_check_strict_skips_cut_views`, `docs/data_audit.md` (pre-freeze check). Not a frozen file.
- **Agent loop (DEC-11), LangGraph + Gemini, code done, not yet run on Gemini** (branch `agentic`, 2026-12-11). DEC-11 is WS-0's decision (team); this is Samarth's proposal for it, so the PR needs Akshay's review and a DEC-11 entry. Files: `src/odtr/agent.py` (new), `tests/test_agent.py` (new), `pyproject.toml` + `uv.lock` (`agent` extra: langgraph, langchain-core, langchain-google-genai, bm25s 0.2.5; label `infra`), this file.
  - Two nodes, `agent` (Gemini, with tools bound) and `tools` (ToolNode). The tools are `search_tools` (bm25s with the Tool-REX settings over the **index view**, top k cards in the **prompt view**, at most 3 searches), `select_tool` (DEC-9 parser over the tools shown so far; an unknown name is an error the model reads and can correct) and `no_suitable_tool`. `after_tools` ends the run once a final tool succeeds.
  - Model: `gemini-3.5-flash-lite` from `configs/models.yaml` (DEC-2 entry, `reasoning_effort: minimal`), via `langchain-google-genai`; `--model mock` runs the loop with no API.
  - `odtr agent run --limit N` (categories taken in turn, so a larger limit extends a smaller one), `--query-id`, `--rpm`; resumable; Rule 4 refuses `test`. One record per request in `runs/agent/<run_id>/records.jsonl` (outcome, searches, `gold_seen`, tokens, trajectory), `summary.json`. `odtr agent summary`, `show`, `graph`.
  - Checked: 11 new tests pass; `ruff` clean; mock run on 6 real dev requests (full catalog index, 9 s). Full `pytest`: 20 failures, all from fixture pool hashes under `core.autocrlf` (the same cause as the known `test_fixture_manifests_verify` failure; files match the manifest once normalized to LF).
  - Next: `GEMINI_API_KEY` in `.env`, then a 5-request try run on Gemini.
- **`d_errfb` guidelines step, ready for Delta** (branch `ws-a/dconn`, 2026-12-11). Files: `src/odtr/views/{errfb,views,__init__}.py`, `tests/test_views.py`, `docs/data_audit.md` §9 and §10, DEC-6 in `docs/decisions.md`, this file.
  - **HO-10 received and checked:** DEC-6 run, Delta job 25170453 (rerun after the card cap), clean commit `cda5468`: 300 dev records, `d0` on the oracle pool, 0 errors, 120 correct, 6 parse failures, 180 failures; `records.jsonl` SHA-256 `0b6bc05c…a0df2`. **DEC-6 decided: Qwen3-8B.**
  - **Change:** `errfb-guidelines` now shows the model failures from each category in turn (`balanced_cases`): 17 code, 17 customized, 16 web, where the first 50 by query ID were 39 / 0 / 11. Tool texts are cut at `selection.card_max_chars` (6,000), as in the selector's cards. The guidelines file also records `cases_shown_by_category` and `card_max_chars`. New test `test_guidelines_cases_are_balanced_across_categories`.
  - Dry run on the real records with `--mock`: 180 failures, 50 shown; prompt 22,167 tokens (Qwen2.5 tokenizer), inside the 32k context with 1,024 output tokens.
  - **Next, once merged:** Akshay runs `GUIDELINES_RECORDS=<records.jsonl> bash scripts/delta/submit.sh gen d_errfb` (the first job writes the guidelines). Samarth reviews the guidelines from the first job's archive while the chain runs, pastes them into audit §9, then reviews 30 `d_errfb` samples → HO-11.
- **HO-7, full-catalog `d0_queries` and `dcon`:** generated on Delta (2026-12-10). `d0_queries` has 84 `d0` fallbacks (73 cut at 1024 tokens, 6 unparsed, 5 context overflows), as WS-C reported; `dcon` checked by WS-B (`sha256:a4fccb67…0cfa5`, only the 5 overflow tools on `d0`). **Waiting on the two `odtr views report` outputs** to record HO-7 (hashes, failures by error).
- **E-A1 Part 1, the FP4 generation pilot: reviewed, prompts frozen** (branch `ws-a/view-review`, 2026-12-09). Files: `docs/data_audit.md` §9 ("FP4 generation pilot"), DEC-5 and DEC-6 in `docs/decisions.md`, this file.
  - Delta jobs 25071778 (`d0_queries`) and 25071785 (`dcon`), 2026-12-08, on `results/fp4/gen_pilot_tools.json`: 200/200 each, 0 failed, 0 `d0` fallbacks, nothing cut at `max_tokens` 1024 (longest 472 tokens). The archives' hashes match `odtr views report`.
  - `d0_queries`: 28/30 samples good; tool name in a query in 2/200 (FP3 pilot: 13/679).
  - `dcon`: core description faithful in 27/30 (FP3 pilot: 24/30); not-use statements in 5/200 (FP3 pilot: 97%), 1 unsupported by the documentation; 3/200 add a filler "no restrictions are specified" sentence, reported as a known artifact.
  - **Decision: both generation prompts frozen as they are.** Akshay can start the full-catalog run (§10, step 2). **Samarth: check the OK? column (Claude Code's first pass).**
  - **DEC-6 proposed: Qwen3-8B** (WS-C confirms). If E-C1 ends at r1, the 8B `tune` `oracle/d0` records are the DEC-6 run.
- **FP3 pilot review** (audit §9, first part): replaced by the FP4 pilot review above for what goes into FP4; the FP3 report quotes the FP3 numbers (`d0_queries` 27/30, `dcon` 24/30 with the 97% not-use clause).

## Blocked
- HO-7 delivery: waiting on WS-C for the `odtr views report` output of the full-catalog `d0_queries` and `dcon`.
- `d_errfb` for the catalog (HO-11): waiting on this branch being merged, then Akshay's `gen d_errfb` chain on Delta (about 3.5 GPU-hours).
- E-A2 needs HO-14 (the freeze). HO-6 for test is delivered (WS-B, 2026-12-06).

## Done (internal, not handoffs)
- **FP4 code complete**, merged in PR #31 (`ws-a/fp4-code-complete`, 2026-12-06):
  - safe resume after a time limit (a half-written log line is dropped and that tool called again; tested);
  - one setting per log (`LogMismatchError` for another `max_tokens` or prompt);
  - DEC-5 FP4 policy (`max_tokens` 1024, `--fallback-d0`), the revised `dcon` prompt;
  - `d_errfb` commands (`errfb-guidelines`, `generate --view d_errfb`), tested with `--mock` on fixture data;
  - `views check --strict` (every view covers the catalog), `views sample-tools`, `views report`;
  - the paper draft (Method "Data and description views", H1 selection results with placeholders) given to Samarth for Overleaf; not in the repo.
- Data audit Q1–Q7. DEC-7 and DEC-8 proposed; DEC-5 updated for Delta.
- FP3 report section "Tasks and data" (folded into the submitted FP3 report; the `fp3_report.md` draft was removed).
- The Rule 3 catalog overlap (`craft_Vqa_tool_522` contains `craft_Vqa_query_52`'s text) is allowed and logged (audit §6).
- The generation client is tested against a fake OpenAI-compatible endpoint:
  - request fields, thinking stops the run, no retries on a 500;
  - output cut at `max_tokens` and prompts too long for the context window are failures;
  - 5 errors in a row stop the run; concurrency; Rule 3 is checked before any call.
  - Run against vLLM on Delta for the pilot (job 24764394).

## Notes for next session
- **When the full-catalog archives come back (HO-7):** check each report: `logged` and `in_view` = 44,453, `failed_by_error` empty (an endpoint error is rerun with `--retry-failed`, never a fallback), one `max_tokens` (1024) and one generator. Then record `view_sha256`, `log_sha256` and `fell_back_to_d0` under Delivered, and the fallback counts in audit §9 and the paper.
- **When the first `d_errfb` archive arrives:** read `d_errfb_guidelines.json` (check `records_sha256` = `0b6bc05c…`, `cases_shown_by_category` 17/17/16, `generator_revision` `b968826…`), paste the guidelines into audit §9. When the chain finishes: `odtr views report --view d_errfb`, 30 samples, then HO-11.
- **When the HO-7 reports arrive:** look at a few of the 73 cut `d0_queries` outputs (degenerate loop or long valid list?) and say which in audit §9.
- Wed 9 freeze sign-off: `odtr views check --strict` must pass on the machine that runs the test block.
- Thu 10–Fri 11: fill the ⟨…⟩ in the paper draft from `make analyze` (HO-13). Mention the `dcon` filler sentence (3/200 in the pilot) and the DEC-6 caveat (`d_errfb` tuned to the 8B's errors).
- The pilot archives are in `Downloads/delta-out/delta-out/` (outside the repo); the view and log files stay out of git.
- Local `data/splits/` may predate `pilot` in the contract. If `pilot.jsonl` is missing, delete `splits/` and run `make data`.
- On Windows checkouts, fixture tests fail because of line endings (`core.autocrlf`). With LF fixtures, all tests pass. The `.gitattributes` fix is with WS-0.
- Decisions still open for the team: DEC-5 (FP4 policy), DEC-7, DEC-8; keep or drop `craft_Vqa_query_52`; truncating long documents (with WS-C).
