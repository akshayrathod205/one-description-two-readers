# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-15 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->

## In progress
- Bootstrap Part 2, steps 4–5 done, awaiting review — branch `ws-0/bootstrap-2` — files: `src/odtr/contracts.py`, stubs `src/odtr/{data,views,retrieval,pools,selection}.py` and `src/odtr/analysis/{__init__,scoring,report}.py`, `prompts/selector_system.txt`, `prompts/card_template.txt`, `tests/fixtures/` (S-1 to S-7, run configs, `pipeline.py`, `regenerate.py`, README), `tests/conftest.py`, `tests/test_{contracts,pipeline,stubs}.py`, `Makefile`, `.github/workflows/ci.yml`, `.gitignore`, `pyproject.toml` + `uv.lock` (pyarrow), `src/odtr/config.py` (`make_condition_id` moved to module level)
- HO-0 is delivered once this merges and the contracts are signed off and frozen at M1 onboarding.

## Blocked

## Done (internal, not handoffs)
- Steps 1–3 (commit 959e0f5 on `ws-0/bootstrap-2`, not yet merged to `main`): configs, `config.py` (Rule 1, Rule 6), `manifest.py` (Rules 2, 4), `cli.py` auto-registration, `.env.example`
- Step 4: `contracts.py` drafts every seam S-1 to S-7, each with a producer, plus read/write helpers and `odtr contracts check`. S-6 includes the member's FP3 additions: `trial_id` (default 0), `condition_id`, `error` (type and message), `started_at`/`finished_at`; error records are valid only when scored incorrect. New `RunSummary` (one per run: run, condition, model and backend, records, failures, parse failures, tokens, wall-clock).
- Step 5: one stub per stage, Makefile targets (`pipeline-fixtures`, `data`, `views`, `retrieve`, `pools`, `run`, `analyze`, `freeze`), `make pipeline-fixtures` in CI. The mock selector raises on fixture query q03 (failure record, counted in `summary.json`) and returns unparseable text on q06 (parse failure).
- Fixed `.gitignore`: `data/` and `runs/` were unanchored and would have ignored `tests/fixtures/runs/`; now `/data/` and `/runs/`. `results/` (including `results/pilot/`) stays tracked.

## Notes for next session
- At M1, each producer reviews their seam in `contracts.py`. Choices to confirm: lowercase categories; Tool-REX `tags` as a list; pool file layout (`pools/retrieved/{retriever}/{index_view}/{split}.jsonl`); api_subset runs read the test pools filtered; oracle records have null `retriever`/`index_view`; S-7 tables in one long format (`ResultRow`).
- Draft selector prompts exist so the stub can render cards; WS-C proposes changes before the DEC-6 run.
- `odtr selection run` has a `--trial-id` flag (not a run-config key, so Rule 1 holds). Under greedy decoding repeat trials should be identical; decide whether to keep it.
- Pilot records in `results/pilot/` vs Rule 10 and DEC-10 (WS-D): record the decision in `docs/decisions.md`.
- Part 3 (by hand) remains: branch protection, `CODEOWNERS` handles, HO issues, DEC-1 notes, data-source notes, DEC-11 email.
- `analysis/stats.py` was not created (no content yet); WS-D adds it.
