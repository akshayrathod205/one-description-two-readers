# Status — WS-A (Data and description views)
Last updated: 2026-11-29 by Samarth (Claude Code session)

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
- **Pilot tool list v2 received (WS-B, 2026-11-29): 683 tools.** Generation targets all 683, not v1's 424.
  - Nothing was generated for v1: no `results/pilot/data/views/` on main, and `check.py gen-todo` reports 683 of 683 still to do for each view. So the Delta run calls all 683 tools per view (1,366 calls), not only the 259 new ones.
  - Checked locally (2026-11-29), on a fresh data root (splits manifest `sha256:4001767e…`, same as WS-B's):
    - the 683 tools are exactly the tools in the 30 pilot queries' candidates across all 11 dev pool files (none missing);
    - `odtr views generate --mock` on the v2 list: `d0_queries` and `dcon` each 683 called, 683 ok, 0 failed (Rule 3 and prompt-length checks pass for every tool).
  - No code change was needed: `generate` and `export` read `tool_ids` from `results/pilot/pilot_tools.json`, and `pilot.sbatch` (WS-C) uses the same file.
- **Next:**
  - On Delta, Akshay runs `bash scripts/delta/submit.sh pilot qwen3-8b-vllm` from current main (it sets `GENERATE=1` because `gen-todo` finds work). The job generates both views, exports them to `results/pilot/{data,logs}/views/`, and puts them in the job's archive with the printed SHA-256s. If the 2-hour limit cuts it off, resubmit: generated tools are skipped.
  - WS-A then reviews 30 samples per view (`odtr views samples`) into audit §9, decides on `--retry-failed` for any failures, and opens the PR that delivers HO-7. That unblocks WS-C's 4 waiting pilot runs (oracle `d0_queries` and `dcon`, and the two split cells with prompt view `dcon`).

## Blocked
- HO-7 needs the generation run on Delta (Akshay): `submit.sh pilot qwen3-8b-vllm`, 683 tools per view. The code is ready and dry-run on the v2 list.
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
- Pilot tool list v2 (683) is the list to generate for. If a v3 arrives after the Delta run, rerun the same job: only new tools are called, then export writes the full files again.
- On Windows checkouts, 17 fixture tests fail because of line endings (`core.autocrlf`). With LF fixtures, all tests pass. The `.gitattributes` fix is with WS-0.
- Decisions still open for the team: DEC-5, DEC-7, DEC-8; keep or drop `craft_Vqa_query_52`; the `dcon` format; truncating long documents (with WS-C).
