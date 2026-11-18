# Status — WS-A (Data and description views)
Last updated: 2026-11-18 by Samarth (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet.

## In progress
- FP3 sprint, Tue 17 task (get the data), branch `ws-a/data-audit`. Files: `docs/data_audit.md`, `docs/status/WS-A.md`.
  - Downloaded, with SHA-256s, under `$ODTR_DATA_ROOT/raw/`:
    - ToolRet tools (`mangopy/ToolRet-Tools` @ `e06c38c7`) in `toolret/tools/`;
    - ToolRet queries (`mangopy/ToolRet-Queries` @ `b8c76ad3`) in `toolret/queries/`;
    - Tool-REX tools (`Lux1997/Tool-REX-Tools` @ `89a6d1eb`) in `toolrex/tools/`;
    - Tool-REX queries (`Lux1997/Tool-REX-Queries` @ `199fc50f`) in `toolrex/queries/`, byte-identical to the ToolRet queries.
  - Audit Q1, Q2, Q3, Q5, and Q6 answered. Q4 (ToolEQ) answered as "not released".

## Blocked
- ToolEQ labels are not publicly released (arXiv 2609.08327 v1 has no data link). Proposed fallback: gold = the labeled tool only, `tooleq_covered = false`, while the annotations are requested from the authors. Needs team agreement.
- HO-0 (frozen contracts, WS-0) is not delivered. Building against the draft contracts and fixtures.

## Done (internal, not handoffs)
- ToolRet and Tool-REX profiled.
  - Tool-REX has the same 44,453 tools as ToolRet, with a `tool_profile` object added. `when_to_use` covers 37% of tools and `limitation` 27%.
  - ToolRet-Queries and Tool-REX-Queries are byte-identical (7,961 queries, all 35 files).

## Notes for next session
- Team decisions needed:
  - Use the released counts (44,453 tools, 7,961 queries) instead of `PLAN.md`'s 43,215 and 7,615.
  - Agree the ToolEQ fallback.
  - DEC-7 proposal: `dfull` is the released Tool-REX document. First check Tool-DE's code for how it serializes the JSON for indexing.
- For WS-C before HO-0: tool names are not unique, which affects DEC-9 (audit Q6).
- For WS-B (DEC-4): every query has an `instruction`. FP2 says not to use them.
- The loader must handle 11 Tool-REX documents that are JSON-encoded twice.
- Next: real loaders in `data.py` (FP3 Wed 18), once the team agrees on the points above.
