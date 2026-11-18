# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-18 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Bootstrap Part 2 merged to `main`:
  - PR #1: configs, `config.py`, `manifest.py`, `cli.py`.
  - PR #2: draft contracts S-1 to S-7, fixtures, stage stubs, `make pipeline-fixtures` in CI.
- Part 3 merged (PR #3): README setup and branch workflow, names table, `CODEOWNERS` active.
- HO-0 is **not yet delivered**. It needs the contract review by all four, the `pilot` split, and the freeze. Due Wed 2026-11-18 (`TEAM.md` §3).

## In progress
- FP3 replanning, on branch `ws-0/plan-changes`. Files:
  - `PLAN.md`: FP3 note in §0, `pilot` split, Rule 6/8/10 pilot exceptions, DEC-12 and DEC-13, Phase 9 rewritten.
  - `TEAM.md`: FP3 sprint section in §3, git-only data sharing in §5, daily check-in, HO-1 dropped.
  - All five workstream files: an FP3 sprint section in A–D, HO-1 removed, kickoff prompts updated.
  - `docs/decisions.md`: FP3 proposals.
  - `Makefile`: `make pilot-inputs`.

## Blocked
- None.

## Done (internal, not handoffs)
- Workstreams assigned: WS-A Samarth (@sam-is-in-the-states), WS-B Ganesh (@Ganesh-U), WS-C Akshay (@akshayrathod205), WS-D Ackshay (@Ackshay206). Akshay is also WS-0.
- `.gitignore` anchored (`/data/`, `/runs/`), so `tests/fixtures/runs/` and `results/` are tracked.
- HO-1 (the artifact store) dropped in favour of git only (DEC-13).
- DEC-1 decided 2026-11-18: external GPUs for FP4, arranged with the professor; approval takes a few days (`docs/decisions.md`).

## On hold (team decisions)
- DEC-11 (agentic scope): parked until after FP3.
- HO issues on the GitHub board: skipped; `docs/status/` tracks the handoffs.

## Notes for next session
- After the 2026-11-17 meeting: change the agreed entries in `docs/decisions.md` from "proposed" to "decided", and adjust the plan for anything the team changed.
- Contract freeze PR (HO-0, Wed 18). Collect each member's review and include:
  - the `pilot` split: already added to `Split` in `contracts.py` and `RunConfig.split` in `config.py` on branch `ws-c/fp3-sprint`, which the WS-C runner needs. It still needs the members' sign-off with the rest of HO-0;
  - S-6 reviewed by WS-C on branch `ws-c/fp3-sprint`: adds `finish_reason`, `prompt_hashes` and `git_dirty`, and keeps null oracle fields, `trial_id` and no retries (details in `docs/status/WS-C.md`). WS-D hadn't started, so WS-D follows it;
  - still open: lowercase categories; Tool-REX tags as a list; pool layout; long-format S-7.
- WS-0 FP3 tasks:
  - README: how to run each condition and get the metric summaries (Sat 21);
  - before submitting: make the repo public, check that no keys or data are in it, and build the zip.
- Ollama pins already pass `load_models`: use the `snapshot` field with tag plus digest. No code change needed.
- `docs/data_audit.md` with data-source notes (bootstrap Part 3) was never written. WS-A now creates it on Tue 17.
- DEC-10 (FP4 trace release, WS-D): `PLAN.md` §5 still lists "a Hugging Face dataset" as an option. Hugging Face was dropped only for file sharing (DEC-13). Revisit that option list with the team when DEC-10 comes up after FP3.
- By hand (Akshay): protect `main` (require PRs and the `check` status). Leave "Require review from Code Owners" off. `TEAM.md` §4 still says it is required; reconcile later.
