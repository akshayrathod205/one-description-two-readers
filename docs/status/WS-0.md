# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-11-28 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Bootstrap Part 2 merged to `main`:
  - PR #1: configs, `config.py`, `manifest.py`, `cli.py`.
  - PR #2: draft contracts S-1 to S-7, fixtures, stage stubs, `make pipeline-fixtures` in CI.
- Part 3 merged (PR #3): README setup and branch workflow, names table, `CODEOWNERS` active.
- FP3 replanning merged (PR #4): FP3 sections in `PLAN.md`, `TEAM.md` and the workstream files; `make pilot-inputs`.
- HO-0 is **not yet delivered**. See In progress.

## In progress
- **HO-0 (FP3 scope)**, in the PR from `ws-c/fp3-sprint`, together with WS-C's HO-4 and HO-5:
  - the `pilot` split in `contracts.Split` and `RunConfig.split`;
  - the S-6 review: `finish_reason`, `prompt_hashes`, `git_dirty` (details in `docs/status/WS-C.md`);
  - seam files and manifests now always written with LF line endings (`contracts.py`, `manifest.py`), so hashes match on Windows and macOS. This fixes the splits manifest mismatch WS-B found (`a206f565…` on Windows vs `e8fdd0d5…` on macOS).
  - Needs sign-off from WS-A, WS-B and WS-D. WS-D hasn't reviewed S-7 and follows the S-6 schema as drafted.
- The branch has `origin/main` merged in (2026-11-21). Follow-ups in that PR: the fixture split sizes pass `--pilot-per-category 1` (WS-A asked for this), and so does one WS-A test, `tests/test_views.py`.
- FP3 handoff status is tracked in the `TEAM.md` §3 sprint table (Status column).

## Blocked
- HO-0 sign-off from the other three members.

## Done (internal, not handoffs)
- Workstreams assigned: WS-A Samarth (@sam-is-in-the-states), WS-B Ganesh (@Ganesh-U), WS-C Akshay (@akshayrathod205), WS-D Ackshay (@Ackshay206). Akshay is also WS-0.
- `.gitignore` anchored (`/data/`, `/runs/`), so `tests/fixtures/runs/` and `results/` are tracked.
- HO-1 (the artifact store) dropped in favour of git only (DEC-13).
- DEC-1 decided 2026-11-18: external GPUs for FP4, arranged with the professor. The ACCESS ID was sent; the team shares one ID.
- Checked WS-B's direct pushes to main on 2026-11-20 (`73974e7`, `e7942f0`, no PR). Nothing broke: on `origin/main`, tests, lint and the fixture pipeline all pass. The commits touch only WS-B's files, `results/pilot/pilot_tools.json`, and the `retrieval` section of `configs/base.yaml` (`max_batch_tokens: 16384`, memory only). That config change normally needs WS-0 review; reviewed after the fact, accepted.
- `.github/CODEOWNERS` already points at `src/odtr/views/`.

## On hold (team decisions)
- DEC-11 (agentic scope): parked until after FP3.
- HO issues on the GitHub board: skipped; `docs/status/` and the `TEAM.md` sprint table track the handoffs.

## Notes for next session
- **2026-11-26 integration check on main:** tests, lint and the fixture pipeline pass; the real-data pipeline runs end to end for the BM25 conditions (details in `docs/status/WS-C.md`). HO-0 merged in PR #9. `TEAM.md` §3 status column updated to Thu 26.
- **NCSA Delta access granted.** Only Akshay can log in (Duo), so he runs every GPU job: the Qwen3 embeddings for WS-B, generation for WS-A, and the pilot. WS-A and WS-B were asked (2026-11-26) to make their steps runnable with one documented command.
- **Correction (2026-11-28):** the 2026-11-23 WS-B change (`c30cbe1`) was a pull-request merge, not a direct push. `main` is now protected (pull request required); WS-B's 2026-11-27 changes and WS-A's PR #17 went through it. `TEAM.md` §4 still says Code Owner review is required; reconcile after FP3.
- **2026-11-27/28:** WS-B's GPU steps (merged 2026-11-27) and WS-A's generation client (PR #17) are on main, so no GPU step waits on code any more. First Delta session done (account `bjff-delta-gpu`, A40 driver 595.71, GPU nodes online). The Delta scripts are in `scripts/delta/` (`docs/serving.md` §9, branch `ws-c/delta-jobs`).
- **FP3 timeline (announced 2026-11-21):** the team aims to finish FP3 by Mon 2026-11-23, when the professor expects a progress report on everything completed. The official deadline is extended to Mon 2026-11-30: anything still waiting on compute by Nov 23 is named in the report and finished by Nov 30 (the ACCESS allocation is in process, and the professor knows). The Friday cutoff in `TEAM.md` §3 is replaced by the progress report; `PLAN.md` §0, `TEAM.md` §3, the workstream files and DEC-1 are updated.
- WS-A's patch to WS-0 files is still unapplied: the README section "Get the raw data", Windows commands, the new commands; `PLAN.md` counts and DEC-7 views; `CLAUDE.md` and workstream files B–D. Review and apply, at least the README part, which FP3 needs.
- WS-0 tasks:
  - **Progress report for Mon 23:** collect each owner's done / running / open list (the `TEAM.md` §3 Status column is the starting point);
  - README: how to get the data, run each condition, and get the metric summaries (by Nov 23);
  - `fp3_report.md`: only WS-A's "Tasks and data" exists. Name who assembles the PDF (by Nov 23);
  - before submitting: make the repo public, check that no keys or data are in it (PR #5 force-added 84 raw-data files, 33 MB, under `/data/`; WS-B flagged it as against Rule 10), and build the zip.
- Decisions still "proposed" in `docs/decisions.md`: DEC-3, DEC-7, DEC-8, DEC-9, DEC-12, DEC-13. Change them to "decided" once the team confirms.
- `docs/data_audit.md` exists now (WS-A).
- DEC-10 (FP4 trace release, WS-D): `PLAN.md` §5 still lists "a Hugging Face dataset" as an option. Hugging Face was dropped only for file sharing (DEC-13). Revisit with the team when DEC-10 comes up after FP3.
