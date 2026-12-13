# Status — WS-0 (Integration and bootstrap)
Last updated: 2026-12-13 by Akshay (Claude Code session; branch `ws-0/freeze-prep` from main at `0292b44`)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- Bootstrap Part 2 merged to `main`:
  - PR #1: configs, `config.py`, `manifest.py`, `cli.py`.
  - PR #2: draft contracts S-1 to S-7, fixtures, stage stubs, `make pipeline-fixtures` in CI.
- Part 3 merged (PR #3): README setup and branch workflow, names table, `CODEOWNERS` active.
- FP3 replanning merged (PR #4): FP3 sections in `PLAN.md`, `TEAM.md` and the workstream files; `make pilot-inputs`.
- **HO-0 (FP3 scope)** merged in PR #9 (2026-11-26): the `pilot` split, the S-6 review fields, LF line endings for seam files and manifests.

## In progress
- **Freeze prep, branch `ws-0/freeze-prep` (2026-12-13).**
  - **DEC-15 (team, decided 2026-12-13):** `d_errfb` cut from FP4 (cut order item 2): the A40 queue made each job wait 12–24 h, so its chain (2 of about 6 jobs in two days) would have missed the deadline. One freeze with 8 views; Qwen chains, the Gemini block and the agent in parallel after it; cutoff Tuesday 2026-12-15, morning.
  - `src/odtr/manifest.py`: `CUT_VIEWS` (`d_errfb`); the freeze hashes the other 8 views and no longer needs `d_errfb.parquet`. Tests: `test_freeze_skips_cut_views`, `test_freeze_still_needs_every_kept_view` (replaces `test_freeze_requires_all_nine_views`). `VIEW_IDS` (`config.py`) is unchanged: WS-A's and WS-B's code use it.
  - **DEC-11 proposed:** the agent (WS-A's `agent.py`, PR #44) as the second architecture: Gemini 3.5 Flash-Lite, `d0`/`d0`, `dfull`/`dfull`, `dfull`/`d0`, on the 200-query `api_subset`. `agent.py` stays outside the freeze (its runs record the prompt hash and settings).
  - Next: merge, then the freeze (`make freeze`, a person) with the full-catalog `dcon` and `d0_queries` views in `data/views/`.
- **FP4 plan** on `ws-0/fp4-plan` (2026-12-04): the FP4 sprint replaces the FP3 sprint in `TEAM.md` §3 (dates, handoffs, Delta rules, compute budget, cut order), in each workstream file, and in `PLAN.md` §0. Also in `PLAN.md`: DEC-2 note (`gemini-2.5-flash` deprecated), DEC-11 (agent loop after the core runs), new DEC-14 (more open-weight families, from the professor's FP3 feedback), Phase 10 jobs under 60 minutes. `TEAM.md` §2: DEC-14 owner; M5 note that Akshay submits every Delta job.
- FP4 handoff status is tracked in the `TEAM.md` §3 FP4 sprint table (Status column).

## Blocked
- Nothing.

## Done (internal, not handoffs)
- Workstreams assigned: WS-A Samarth (@sam-is-in-the-states), WS-B Ganesh (@Ganesh-U), WS-C Akshay (@akshayrathod205), WS-D Ackshay (@Ackshay206). Akshay is also WS-0.
- `.gitignore` anchored (`/data/`, `/runs/`), so `tests/fixtures/runs/` and `results/` are tracked.
- HO-1 (the artifact store) dropped in favour of git only (DEC-13).
- DEC-1 decided 2026-11-18: external GPUs for FP4, arranged with the professor. The ACCESS ID was sent; the team shares one ID.
- Checked WS-B's direct pushes to main on 2026-11-20 (`73974e7`, `e7942f0`, no PR). Nothing broke: on `origin/main`, tests, lint and the fixture pipeline all pass. The commits touch only WS-B's files, `results/pilot/pilot_tools.json`, and the `retrieval` section of `configs/base.yaml` (`max_batch_tokens: 16384`, memory only). That config change normally needs WS-0 review; reviewed after the fact, accepted.
- `.github/CODEOWNERS` already points at `src/odtr/views/`.

## On hold (team decisions)
- DEC-11 (agent loop) and DEC-14 (Gemma, Nemotron or similar): after the FP4 core runs.
- HO issues on the GitHub board: skipped; `docs/status/` and the `TEAM.md` sprint table track the handoffs.

## Notes for next session
- **FP3 submitted 2026-11-30.** Professor's feedback: ready to run the experiments; use the interactive queues (jobs under 60 minutes); explore other open-weight families (Gemma, Nemotron) to generalize. The first is in the FP4 plan; the second is DEC-14.
- **FP4:** due Wed 2026-12-16; the team aims for Fri 2026-12-11; code complete Sun 2026-12-06 (sync that day: confirm code complete, apply the cut order if needed). The paper is written by the team in the professor's Overleaf template after the runs. WS-0 tasks: the freeze checklist (Tue 8) and `make freeze` (Wed 9, a person runs it); README reproduce steps; repo public and the zip.
- Interactive partition (`gpuA40x4-interactive`) is billed at 1000 per GPU against 500 on `gpuA40x4` (2026-11-29); use it only for short critical-path jobs.
- **2026-11-26 integration check on main:** tests, lint and the fixture pipeline pass; the real-data pipeline runs end to end for the BM25 conditions (details in `docs/status/WS-C.md`). HO-0 merged in PR #9. `TEAM.md` §3 status column updated to Thu 26.
- **NCSA Delta access granted.** Only Akshay can log in (Duo), so he runs every GPU job: the Qwen3 embeddings for WS-B, generation for WS-A, and the pilot. WS-A and WS-B were asked (2026-11-26) to make their steps runnable with one documented command.
- **Correction (2026-11-28):** the 2026-11-23 WS-B change (`c30cbe1`) was a pull-request merge, not a direct push. `main` is now protected (pull request required); WS-B's 2026-11-27 changes and WS-A's PR #17 went through it. `TEAM.md` §4 still says Code Owner review is required; reconcile after FP3.
- **2026-11-27/28:** WS-B's GPU steps (merged 2026-11-27) and WS-A's generation client (PR #17) are on main, so no GPU step waits on code any more. First Delta session done (account `bjff-delta-gpu`, A40 driver 595.71, GPU nodes online). The Delta scripts are in `scripts/delta/` (`docs/serving.md` §9, branch `ws-c/delta-jobs`).
- **FP3 timeline (announced 2026-11-21):** the team aims to finish FP3 by Mon 2026-11-23, when the professor expects a progress report on everything completed. The official deadline is extended to Mon 2026-11-30: anything still waiting on compute by Nov 23 is named in the report and finished by Nov 30 (the ACCESS allocation is in process, and the professor knows). The Friday cutoff in `TEAM.md` §3 is replaced by the progress report; `PLAN.md` §0, `TEAM.md` §3, the workstream files and DEC-1 are updated.
- WS-A's patch to WS-0 files is still unapplied: the README section "Get the raw data", Windows commands, the new commands; `PLAN.md` counts and DEC-7 views; `CLAUDE.md` and workstream files B–D. Review and apply, at least the README part, which FP3 needs.
- WS-0 tasks:
  - **Progress report for Mon 23:** collect each owner's done / running / open list (the `TEAM.md` §3 Status column is the starting point);
  - README: how to get the data, run each condition, and get the metric summaries (by Nov 23);
  - before submitting: make the repo public, check that no keys or data are in it (PR #5 force-added 84 raw-data files, 33 MB, under `/data/`; untracked in the FP3 cleanup PR, 2026-11-30), and build the zip.
- Decisions still "proposed" in `docs/decisions.md`: DEC-3, DEC-7, DEC-8, DEC-9, DEC-12, DEC-13. Change them to "decided" once the team confirms.
- `docs/data_audit.md` exists now (WS-A).
- DEC-10 (FP4 trace release, WS-D): `PLAN.md` §5 still lists "a Hugging Face dataset" as an option. Hugging Face was dropped only for file sharing (DEC-13). Revisit with the team when DEC-10 comes up after FP3.
