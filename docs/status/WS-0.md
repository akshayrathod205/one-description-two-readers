# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-15 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->

## In progress
- Bootstrap Part 2, steps 1–3 done, awaiting review — branch `ws-0/bootstrap-2` — files: `configs/base.yaml`, `configs/models.yaml`, `.env.example`, `src/odtr/config.py`, `src/odtr/manifest.py`, `src/odtr/cli.py`, `pyproject.toml` (`[project.scripts]`), `tests/test_config.py`, `tests/test_manifest.py`, `tests/test_cli.py`
- Next: step 4 (`contracts.py` for S-1 to S-7 plus fixtures), step 5 (stubs, Makefile targets, `pipeline-fixtures` in CI)

## Blocked

## Done (internal, not handoffs)
- Step 1: `configs/base.yaml` (k, global_seed, selection decoding, prompt paths, data paths under `$ODTR_DATA_ROOT`, empty `views` and `retrieval` sections); `configs/models.yaml` skeleton; `.env.example` with placeholders only
- Step 2: `config.py` (Rule 1 whitelist, run-config validation, `condition_id`, `config_hash`, Rule 6 pin checks for `models.yaml`); `manifest.py` (SHA-256 of files and trees, write-once `MANIFEST.json`, `FROZEN.json` build/verify, test-split lock)
- Step 3: `cli.py` auto-registers every `odtr` module that defines `app`; `odtr` console script
- Checked: `.gitignore` does not block `results/` or `.env.example`

## Notes for next session
- Step 4 additions requested by the member for FP3: S-6 record gains `trial_id` (default 0), `condition_id`, `error`, `started_at`/`finished_at`; error records score incorrect and are never dropped; plus a run-level summary schema.
- Step 5 addition: the fixture pipeline must include a query where the mock selector raises, logged as a failure record.
- Open for review: `assert_split_allowed` locks `api_subset` as well as `test`; oracle run configs must leave `retriever` and `index_view` null.
- `git fetch` failed in this session (gh credential helper missing on this machine); the branch check used the local `origin/main` ref.
