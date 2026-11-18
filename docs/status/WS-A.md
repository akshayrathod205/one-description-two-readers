# Status — WS-A (Data and description views)
Last updated: 2026-11-18 by Samarth (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. Two handoffs are ready and wait for their PRs to merge:
  - HO-2 (FP3 scope), on `ws-a/loaders-splits`;
  - HO-3 (FP3 scope), on `ws-a/static-views`.

## In progress
- **HO-2 (FP3 scope): processed data and splits.** Branch `ws-a/loaders-splits`, PR to open. Files: `src/odtr/data.py`, `tests/test_data.py`.
  - Rebuild with `make data`: 44,453 tools, 7,960 queries; dev 300, test 600, api_subset 200.
  - Splits manifest: `sha256:a206f565ef90538607c5b7f0264ecaa34384a3baa52fb163853e39118acc160a`.
- **HO-3 (FP3 scope): the six static views for the whole catalog.** Branch `ws-a/static-views`, built on `ws-a/loaders-splits`. Files:
  - `src/odtr/views/` (the stub `views.py` became a package: `static.py`, `generation.py`, `views.py` for the CLI, `__init__.py`);
  - `tests/test_views.py`;
  - the `views` section of `configs/base.yaml`;
  - `prompts/gen_*.txt`;
  - a small change to `src/odtr/data.py`: it now writes `processed/BUILD.json`;
  - `docs/data_audit.md`, `docs/decisions.md` (DEC-7, DEC-8), this file.
  - Rebuild with `make data` then `make views` (8 seconds). File hashes are in `docs/data_audit.md` §8.
  - `views build` writes only the static views for real data. Placeholder generated views are written only for fixture data (`processed/BUILD.json` with `source: fixtures`).
- **HO-7 prep, ready to run when its inputs arrive:**
  - `odtr views generate --view {d0_queries,dcon} --tool-ids FILE`;
  - it is resumable, logs to `data/views/logs/`, and is guarded for Rule 3;
  - tested with `--mock`, which writes to `data/views/_mock/`.
- **`d_errfb` prep:** `failure_cases`, `guidelines_prompt`, and the two prompts are written and tested on fixture run records. There is no CLI yet; it is wired up after the DEC-6 run.

## Blocked
- **HO-7 generation** (FP3 Fri 20) needs:
  - HO-4 (WS-C), the Ollama endpoint and client. `views generate` refuses to run without `--mock` until then; wiring in WS-C's client is a small change.
  - The pilot tool list (WS-B).
- **`pilot.jsonl`** needs HO-0 (WS-0) to add `pilot` to `contracts.Split`.
- **`d_errfb`** needs HO-10 (WS-C) and DEC-6. Planned for after FP3.
- **E-A2** needs HO-14 (the freeze), HO-5, and HO-6.

## Done (internal, not handoffs)
- FP3 report section "Tasks and data" drafted in `fp3_report.md`.
- Proposed updates to WS-0's files, waiting for Akshay's review:
  - `README.md`: how to get the raw data, Windows commands, the new commands;
  - `PLAN.md`: the released counts, ToolEQ's status, DEC-7 views, the `views/` package;
  - `CLAUDE.md`, `.github/CODEOWNERS` (`views.py` to `views/`), and workstream files B–D.
  - Sent as a patch for him to apply. Until it is merged, CODEOWNERS points at a file that no longer exists.
- The audit (Q1–Q7) and DEC-7 and DEC-8, both proposed. `dfull` is byte-identical to Tool-REX for all 44,441 tools with a profile, and `d0_pad` matches `dfull`'s length exactly.
- The Rule 3 scan of the whole catalog found one overlap: `craft_Vqa_tool_522` contains the text of `craft_Vqa_query_52` (test). The guard allows it and logs it (audit §6).

## Notes for next session
- Others rebuild WS-A's outputs with no files from us. They download the raw data once (three pinned `git clone`s, in the proposed README section "Get the raw data"), then run `make data` and `make views`.
- For WS-0 at HO-0:
  - add `pilot` to `contracts.Split` and to `RunConfig.split`;
  - then `tests/fixtures/pipeline.py` must pass `--pilot-per-category 1`.
- For WS-C:
  - tool names are not unique (audit Q6, DEC-9);
  - HO-4: generation needs an object with `.name` and `.complete(prompt) -> str` (`odtr.views.Generator`);
  - there are long `d0` documents (92 over 1,000 words), so decide on truncation together.
- For WS-B:
  - query instructions are dropped (DEC-4);
  - `make views` builds every static index view; `d0_pad` is a prompt-only view.
- For the team, decisions to confirm:
  - DEC-7 and DEC-8;
  - the released counts (44,453 tools, 7,960 queries);
  - the `craft_Vqa_query_52` overlap: keep it with logging, or drop it from test;
  - the `dcon` format: name, the new description, and parameter keys from `d0`.
- Next, when HO-4 and the pilot tool list arrive: wire in the client, generate for the pilot tools, commit to `results/pilot/data/views/`, and put 30 samples per view in audit §9.
