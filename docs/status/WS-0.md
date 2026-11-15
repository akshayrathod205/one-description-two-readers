# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-15 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Bootstrap Part 2 merged to `main` (PR #1: configs, `config.py`, `manifest.py`, `cli.py`; PR #2: draft contracts S-1 to S-7, fixtures, stage stubs, `make pipeline-fixtures` in CI). Every member can clone and run `make setup test lint pipeline-fixtures`.
- HO-0 is **not yet delivered**: it also needs the contracts reviewed by each producer and frozen at M1 onboarding.

## In progress
- Bootstrap Part 3 and onboarding prep — branch `ws-0/bootstrap-3.1` — files: `README.md` (setup with `.env`, commands, branch workflow), `TEAM.md` (names table), `.github/CODEOWNERS` (active, per `TEAM.md` §2/§4), `docs/status/WS-0.md`

## Blocked
- None.

## Done (internal, not handoffs)
- Workstreams assigned: WS-A Samarth (@sam-is-in-the-states), WS-B Ganesh (@Ganesh-U), WS-C Akshay (@akshayrathod205), WS-D Ackshay (@Ackshay206); Akshay is also WS-0.
- `.gitignore` anchored (`/data/`, `/runs/`) so `tests/fixtures/runs/` and `results/` are tracked.

## On hold (team decisions)
- DEC-1 (compute backend, owner WS-C): waiting on the GPU discussion with the professor. Due end of M2.
- DEC-11 (agentic scope): no email sent; the professor gave no feedback on the FP2 design. Treated as no objection so far, not as resolved; the fallback is the agent-loop extension in `PLAN.md` §5.
- HO issues on the GitHub board: skipped for now; `docs/status/` tracks the handoffs.

## Notes for next session
- By hand (Akshay): protect `main` on GitHub (require PRs and the `check` status; require one approval once the team is added). Leave "Require review from Code Owners" off: the integration owner can't approve their own PRs on shared files. `TEAM.md` §4 still says branch protection requires a code-owner review; reconcile at M1 onboarding.
- Invite the three collaborators after this PR merges; `CODEOWNERS` only requests reviews from people who have write access.
- M1 onboarding: each producer reviews their seams in `src/odtr/contracts.py` (WS-A: S-1 to S-3; WS-B: S-4, S-5; WS-C and WS-D: S-6; WS-D: S-7). Apply requested changes and freeze the contracts in one PR with all four approvals; then list HO-0 under Delivered.
- Open contract questions for that review: lowercase categories; Tool-REX `tags` as a list; pool file layout; api_subset runs read the test pools; oracle records have null `retriever`/`index_view`; long-format S-7 tables; keep or drop the `--trial-id` flag; no retries means transient errors are permanent failures.
- Pilot records in `results/pilot/` vs Rule 10 and DEC-10 (WS-D): record the decision in `docs/decisions.md`.
