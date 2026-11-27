# Status — WS-A (Data and description views)
Last updated: 2026-11-27 by Samarth (Claude Code session)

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

## In progress
- **HO-7 (FP3 scope): `d0_queries` and `dcon` for the pilot tools.** Branch `ws-a/pilot-generation`. Files:
  - `src/odtr/views/` (`generation.py` has the real client; new `files.py` and `errfb.py`; `views.py` gains `--generator`, `--concurrency`, `--retry-failed`, `export`, `samples`);
  - `tests/test_views.py`, `tests/test_generation_client.py` (new);
  - `configs/models.yaml` (the `generator` group: `qwen3-8b-vllm`, `qwen3-8b`);
  - `configs/base.yaml` (`views.generation.generator`);
  - `docs/data_audit.md` (§9, and §10, the runbook);
  - `docs/decisions.md` (DEC-5).
- **What the code does:**
  - `odtr views generate` calls the pinned generator through an OpenAI-compatible endpoint (`docs/serving.md` §5): `BASE_URL` and `API_KEY` from the environment, temperature 0, no retries, thinking off.
  - The same command works on vLLM on Delta and on local Ollama (`--generator qwen3-8b`).
  - `--tool-ids` reads `results/pilot/pilot_tools.json`.
  - `odtr views export` copies the views into `results/pilot/data/views/` and the logs into `results/pilot/logs/views/`.
- **Next:**
  - Akshay runs the commands in `docs/data_audit.md` §10 on Delta and sends back the four files.
  - WS-A then reviews 30 samples per view (`odtr views samples`) into audit §9 and opens the PR that delivers HO-7.

## Blocked
- HO-7 needs the generation run on Delta (Akshay). The code is ready.
- `d_errfb` needs HO-10 (WS-C) and DEC-6, after FP3.
- E-A2 needs HO-14 (the freeze), HO-5, and HO-6.

## Done (internal, not handoffs)
- Data audit Q1–Q7. DEC-7 and DEC-8 proposed; DEC-5 updated for Delta.
- FP3 report section "Tasks and data" (`fp3_report.md`).
- The Rule 3 catalog overlap (`craft_Vqa_tool_522` contains `craft_Vqa_query_52`'s text) is allowed and logged (audit §6).
- The generation client is tested against a fake OpenAI-compatible endpoint:
  - request fields, thinking stops the run, no retries on a 500;
  - output cut at `max_tokens` and prompts too long for the context window are failures;
  - 5 errors in a row stop the run; concurrency; Rule 3 is checked before any call.
  - Not yet run against a live model.

## Notes for next session
- Local `data/splits/` may predate `pilot` in the contract. If `pilot.jsonl` is missing, delete `splits/` and run `make data`.
- If WS-B sends pilot tool list v2: rerun the §10 commands with it. Only new tools are called; then export again.
- On Windows checkouts, 16 fixture tests fail because of line endings (`core.autocrlf`). With LF fixtures, all tests pass. The `.gitattributes` fix is with WS-0.
- Decisions still open for the team: DEC-5, DEC-7, DEC-8; keep or drop `craft_Vqa_query_52`; the `dcon` format; truncating long documents (with WS-C).
