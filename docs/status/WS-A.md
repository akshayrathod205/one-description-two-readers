# Status — WS-A (Data and description views)
Last updated: 2026-11-18 by Samarth (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet.

## In progress
- FP3 sprint, Tue 17 task (get the data), branch `claude/ws-a-project-overview-269470`. Files: `docs/data_audit.md` (new), `docs/status/WS-A.md`.
  - Done: ToolRet tools, from `mangopy/ToolRet-Tools` @ `e06c38c7`, in `raw/toolret/tools/` with SHA-256s.
  - Still missing: ToolRet queries, Tool-REX profiles, ToolEQ labels.

## Blocked
- Loaders and splits (HO-2) need the ToolRet queries, Tool-REX, and ToolEQ, which are still to be downloaded. This is WS-A's own task, not another workstream's handoff.
- HO-0 (frozen contracts, WS-0) is not delivered. Building against the draft contracts and fixtures.

## Done (internal, not handoffs)
- ToolRet tools profiled. Audit Q6 answered (names are not unique) and Q1 answered for tools (44,453, not 43,215).

## Notes for next session
- `ODTR_DATA_ROOT` is still the `.env` placeholder. The raw data was copied to `<main checkout>/data/` (gitignored), so set `ODTR_DATA_ROOT` there.
- For the team: there are 44,453 tools, while `PLAN.md` §2 and FP2 say 43,215. Decide which catalog defines the study.
- For WS-C before HO-0: 535 tool names are shared by 1,116 tools, which affects DEC-9 parsing and maybe the card format. See `docs/data_audit.md` Q6.
- Next: locate and download the ToolRet queries, Tool-REX, and ToolEQ, and record each exact source and revision.
