# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-17 by Akshay (Claude Code session)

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

## On hold (team decisions)
- DEC-1, the reported-run backend: waiting on the professor's answer about the GPU cluster (asked 2026-11-17). The FP3 pilot doesn't wait for it.
- DEC-11 (agentic scope): parked until after FP3.
- HO issues on the GitHub board: skipped; `docs/status/` tracks the handoffs.

## Notes for next session
- After the 2026-11-17 meeting: change the agreed entries in `docs/decisions.md` from "proposed" to "decided", and adjust the plan for anything the team changed.
- Contract freeze PR (HO-0, Wed 18). Collect each member's review and include:
  - the `pilot` split: add it to `Split` in `contracts.py` and to `RunConfig.split` in `config.py`. Pilot runs read the dev pools, the way `api_subset` reads the test pools;
  - the open questions from earlier: lowercase categories; Tool-REX tags as a list; pool layout; oracle records with null `retriever` and `index_view`; long-format S-7; keep `--trial-id`; no retries.
- WS-0 FP3 tasks:
  - README: how to run each condition and get the metric summaries (Sat 21);
  - before submitting: make the repo public, check that no keys or data are in it, and build the zip.
- Ollama pins already pass `load_models`: use the `snapshot` field with tag plus digest. No code change needed.
- `docs/data_audit.md` with data-source notes (bootstrap Part 3) was never written. WS-A now creates it on Tue 17.
- DEC-10 (FP4 trace release, WS-D): `PLAN.md` §5 still lists "a Hugging Face dataset" as an option. Hugging Face was dropped only for file sharing (DEC-13). Revisit that option list with the team when DEC-10 comes up after FP3.
- By hand (Akshay): protect `main` (require PRs and the `check` status). Leave "Require review from Code Owners" off. `TEAM.md` §4 still says it is required; reconcile later.
