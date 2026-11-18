# Status — WS-A (Data and description views)
Last updated: 2026-11-18 by Samarth (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- None yet. HO-2 (FP3 scope) will be delivered once branch `ws-a/loaders-splits` is merged (see In progress).

## In progress
- **HO-2 (FP3 scope): processed data and splits.** Branch `ws-a/loaders-splits`. Files:
  - `src/odtr/data.py`: real loaders and splits, replacing the stub;
  - `tests/test_data.py` (new);
  - `docs/data_audit.md`, `docs/decisions.md` (the DEC-7 entry), `docs/status/WS-A.md`.
- How others get it: `make data` rebuilds it locally from `$ODTR_DATA_ROOT/raw/` in a few seconds. Sources and hashes are in `docs/data_audit.md` §1.
  - Rows: 44,453 tools, 7,960 queries; dev 300, test 600, api_subset 200.
  - Splits manifest: `sha256:a206f565ef90538607c5b7f0264ecaa34384a3baa52fb163853e39118acc160a`.
  - The ToolEQ file is empty; gold = the labeled tool only.
- The `pilot` split is implemented (`select_pilot`, `pilot_rows`) but not written yet, because `contracts.Split` has no `pilot` (HO-0, WS-0). Once it is added, rebuild the splits (delete `data/splits/` first): `pilot.jsonl` appears, and dev, test, and api_subset stay the same.

## Blocked
- `pilot.jsonl` waits for HO-0 (WS-0), which adds `pilot` to `contracts.Split`.
- ToolEQ is not publicly released. Skipped for FP3 by the member's call: gold = the labeled tool only.

## Done (internal, not handoffs)
- Raw data downloaded and audited: ToolRet tools and queries, Tool-REX tools and queries (`docs/data_audit.md`). Audit Q1–Q6 answered.
- Contract review of S-1, S-2, S-3 (sent to WS-0; see the notes below).
- DEC-7 written (proposed): `dfull` is the released Tool-REX document. Every view uses `json.dumps(..., ensure_ascii=False)`, which reproduces the released document byte for byte.
- Real-data quirks handled in the loaders:
  - 11 malformed Tool-REX documents get no profile;
  - 2 tools with an empty name use their tool ID;
  - 1 query with empty text (`mnms_query_17`) is excluded;
  - one tool has `tags` as a string instead of a list.

## Notes for next session
- For WS-0 at the HO-0 freeze:
  - add `pilot` to `contracts.Split` and `RunConfig.split`;
  - once it is added, `tests/fixtures/pipeline.py` must pass `--pilot-per-category 1`, because the fixtures have only 2 dev queries per category and the default is 10.
- For the team: agree DEC-7; use the released counts (44,453 tools, 7,960 queries) instead of `PLAN.md`'s figures.
- For WS-C: tool names are not unique (audit Q6), which affects DEC-9.
- For WS-B: query instructions are dropped by the loader (DEC-4).
- Next (FP3 Thu 19), the six static views for HO-3:
  - the `views:` templates in `base.yaml`, following DEC-7: a partial `tool_profile` per view;
  - DEC-8 (padding);
  - `views.py` validation and view stats.
