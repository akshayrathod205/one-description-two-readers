# Status — WS-C (Selection and serving)
Last updated: 2026-12-13 by Akshay (Claude Code session; branch `ws-0/freeze-prep`)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-4 (FP3 scope)**, merged in PR #9 (2026-11-21): `docs/serving.md`, Ollama and Gemini entries in `configs/models.yaml`, `check-endpoint`.
- **HO-5 (FP3 scope)**, merged in PR #9: the OpenAI-compatible client, the DEC-9 parser, the async runner (resume, `pilot` split, Rule 8 check), `configs/matrix.yaml` with the `pilot` and `pilot_api` blocks, and the commands `run`, `expand`, `run-block`, `check-endpoint`.

- **HO-9 (FP3 scope)**, merged in PR #25 (2026-11-30): the pilot records in `results/pilot/runs/`, 46 complete runs, 30 dev queries each. `odtr contracts check --runs results/pilot/runs`: 138 seam files valid. `odtr report analyze` runs on them (184 score rows).
  - Qwen3-8B and Qwen3-1.7B, 22 runs each (`pilot` block), vLLM 0.33.0 bf16 on one A40, commit `6f54a21`, clean. Jobs 24764394 (8B, 18 min, including generation), 24764393 and 24764395 (1.7B, 6 + 4 min).
  - Gemini, 2 runs (`pilot_api` block), local, commit `0c1a49a`, clean.

## In progress
- **2026-12-13, branch `ws-0/freeze-prep`: FP4 blocks without `d_errfb` (DEC-15).**
  - `configs/matrix.yaml`: `d_errfb` removed from `fp4` and `fp4_api`. `odtr selection expand`: 99 `fp4` runs (3 selectors × 33: 21 unified, 8 oracle, 4 split) and 33 `fp4_api` runs, none with `d_errfb`.
  - The DEC-6 rerun (job 25170453, HO-10) was delivered to WS-A on 2026-12-11; the `d_errfb` chain (jobs 25189404–18) is cancelled after 2 jobs.
  - Next: after the freeze, the 4 ordered blocks for 8B first (below), then 1.7B and 4B; `fp4_api` from the laptop.
- **2026-12-13, branch `ws-c/fp4-run-order`: the FP4 Qwen runs in priority order (WS-D's request).**
  - `configs/matrix.yaml`: 4 new blocks with the same 33 runs per selector as `fp4` (checked: 99 runs, no duplicates, identical set): `fp4_oracle` (8), `fp4_h3` (6: the 2x3 grid), `fp4_rest_a` (14: BM25 and Tool-Embed unified), `fp4_rest_b` (5: qwen3-emb unified, other views). Submitted as separate chains in that order, so a chain stopped at the cutoff loses the least needed runs; separate chains also wait in the queue in parallel. `fp4` stays for reference and must not be submitted alongside them.
  - `run-block` orders a block's runs unified, oracle, split in `selection.py` (frozen), so the order comes from the blocks; `selection.py` is unchanged.
  - `docs/serving.md` §9: the submit lines.
- **2026-12-10, branch `ws-c/card-cap`: DEC-9 step 5, the card length cap (team agreed).**
  - `cap_card_text` and `selection.card_max_chars: 6000` (`configs/base.yaml`): a card text over 6,000 characters is cut and ends with ` [...]`, in every prompt (runs and `check-endpoint`). Two tests.
  - Why: the 5 `webtools_music` tools (40–68k-token docs) made 13–14 of 600 BM25 test prompts too long for Qwen3's 32k context. With the cap, 0 of 18,900 dev and test prompts are over the limit (largest 19,654 tokens, Qwen tokenizer). Cuts 145–147 tools per view (0.3%).
  - The DEC-6 run (job 25135926, clean commit `7d54ab6`, 0.403, sent to WS-A as HO-10) predates the cap: 20 of its 300 pools contain a card the cap cuts. Rerun proposed into `RUNS_DIR=runs_dec6` (5 minutes on one GPU) so `d_errfb` is built from the frozen setup.
  - The 5 tools stay in the catalog: WS-A gives them their `d0` text in `dcon` and `d0_queries` (agreed 2026-12-10).
- **2026-12-08, branch `ws-c/fp4-jobs`: Delta results and E-C1 r1.**
  - All 14 queued jobs completed (exit 0): Tool-Embed on the 5 static views, `qwen3-emb-inst` on `d0` and `dfull` (archives to WS-B), the 200-tool generation pilot for `d0_queries` and `dcon` (200/200, 0 failed; archives to WS-A), and the `tune` block for 1.7B and 8B (`runs_tune/r1`, 300 records per run, 0 errors).
  - E-C1 r1, oracle accuracy (dev, 300 queries): 8B 0.383 (`d0`) / 0.400 (`dfull`), 1.7B 0.310 / 0.313; parse failures 13–14 per run. The 8B used the `[k]` suffixes on shared names.
  - **DEC-9 step 2 extended:** the signature rule now also strips a return type (`... -> str`; 525 catalog names, nearly all craft_Vqa), which caused 8 of the 8B's 14 parse failures (6 of them the gold tool). Re-parsed r1: 8B parse failures 14 → 6, accuracy +0.020; 1.7B 13–14 → 9; no parsed answer changed. New test `test_parser_matches_names_without_a_signature_and_return_type`. A parser change needs no new runs (the prompt hash is unchanged).
- **2026-12-07, same branch: step 3 of the FP4 sprint (due Sun 6): the selection job and the kill-and-restart test.**
  - **Kill-and-restart (runner):** a job killed while appending a record left half a line in `records.jsonl`, and the resume then failed reading it. `drop_partial_record` (in `_execute`) cuts it off; that query is called again. `plan` counts only complete records. Unit test `test_run_killed_mid_write_resumes_without_loss_or_repeat` (fails without the fix) and a `dryrun.sh` check on Delta's filesystem.
  - **`select.sbatch`** (replaces `pilot.sbatch`, deleted; in git history): one block and one selector as a chain of 55-minute jobs: plan first (nothing ready: stop before vLLM and cancel the chain), vLLM via `vllm.sh`, `check-endpoint`, `run-block` until 3 minutes before the limit, archive of the block's run directories. `submit.sh select <block> <selector>` with `RUNS_DIR` (one per E-C1 prompt revision: `tune`'s `oracle/d0` run has the DEC-6 run's ID), `JOBS`, `CONCURRENCY`, `PARTITION`; chain length from the plan's calls (per job: 1.7B 10,000, 4B 4,000, 8B 3,000).
  - `check.py block-runs`; `dryrun.sh`: the FP4 block's 37 cells on the dev pools with the mock selector (18 run locally now; the rest wait for Tool-Embed pools, generated views, `d_errfb`), and the selection kill-and-resume check.
  - Simulated locally (stubbed Slurm, fake vLLM): a `tune` chain for 1.7B, stopped at the budget after 85 calls, resumed and finished (300 unique records per run), then a job with nothing ready; each exit 0.
  - The API block runs from a laptop (`docs/serving.md` §9). DEC-6 (which selector) is still open with WS-A; the docs use `qwen3-8b-vllm` as the example.
- **2026-12-07, same branch: step 2 of the FP4 sprint (due Sat 5).**
  - **Duplicate names (DEC-9, step 4):** `disambiguate` in `selection.py`: candidates in one pool that share a name (ignoring case) are shown as `name [1]`, `name [2]`, ... and the parser maps those to tool IDs; other cards are unchanged. 8.4% of dev and test pools have a shared name (277/3,300 dev, 557/6,600 test). Re-parsing the pilot's outputs changes nothing (0 of 57: they give the bare shared name), so the effect shows in the E-C1 runs. 4 new tests (including one through the runner with the mock selector).
  - **Qwen3-4B pinned:** `qwen3-4b-vllm`, `Qwen/Qwen3-4B` @ `1cfa9a7208912126459214e8b04321603b3df60c` (read 2026-12-07), vLLM 0.33.0, bf16, 32,768 context, thinking off. `setup.sh` downloads it on the next run.
  - **DEC-2 proposed:** `gemini-3.5-flash-lite`, `reasoning_effort: minimal` (Gemini 3 can't turn thinking off), ≈ $10–11 for the 7,400-call block. `gemini-2.5-flash` was shut down 2026-12-01 (its ID routes to 3.5 Flash-Lite); `gemini-2.5-flash-lite` (thinking off) returns 404 for projects that never used it. Endpoint check passed 2026-12-07 (3/3, no thinking, `finish_reason: stop` at 64 tokens, no hidden thinking tokens). Team confirms.
  - **FP4 blocks** in `configs/matrix.yaml`: `fp4` (3 Qwen3 selectors × 37 runs, test), `fp4_api` (37 runs, `api_subset`), `tune` (E-C1: 1.7B and 8B, dev oracle `d0` and `dfull`), `dec6` (dev oracle `d0`, 8B or 1.7B). `odtr selection expand` gives 111 + 37 = 148 FP4 runs; `plan` shows the dev blocks ready and the test runs blocked until the freeze. WS-B's drafted `unified_test` block is the `unified` part of `fp4`.
- **2026-12-07, branch `ws-c/fp4-jobs`: FP4 Delta jobs for generation and embeddings (step 1 of the FP4 sprint, late: due Sun 6).** All under 60 minutes; `docs/serving.md` §9 "FP4 jobs".
  - `embed.sbatch` takes any dense retriever and views (`qwen3-emb`, `qwen3-emb-inst`, `tool-embed`): WS-B's drafted issue (1), written here rather than from the patch, which isn't in the repo. One 50-minute job per view; refuses a generated view that doesn't cover the catalog.
  - New `gen.sbatch` (one view, a chain of 55-minute jobs that resume the log; stops 4 minutes before the limit; a job with nothing left, or a failure, cancels the rest of the chain) and `vllm.sh` (vLLM start-up shared with the coming selection job).
  - `submit.sh embed <retriever> [views]` and `submit.sh gen <view> [tool-list]`, with `PARTITION` (interactive charged 2x, shown), `JOBS`, `CONCURRENCY`, `GUIDELINES_RECORDS`. `submit.sh pilot` removed (FP3 done).
  - `setup.sh` downloads every Hugging Face-pinned model in `models.yaml` (Tool-Embed now, Qwen3-4B once pinned) and the raw ToolRet queries at WS-B's revision.
  - `check.py`: `hf-models`, `embedder`, `embed-todo <retriever> <views>`, `gen-todo <view> [list]` (catalog by default; refuses a log written with another `max_tokens`, i.e. the pilot logs, and prints the move-aside command), `write-view` (the view from the log with no calls), `pending-chain`.
  - `dryrun.sh`: copies only the pools (copying `results/pilot/data/views` would overwrite FP4 generated views with the pilot's); new checks for each embed and gen job's plan, mock generation on the 200-tool list, and a kill-and-resume check (log cut mid-line, rerun, every tool once).
  - Tested locally (2026-12-07): every `check.py` command on real data; `gen.sbatch` with stubbed Slurm and a fake OpenAI-compatible server for vLLM, a 4-job chain on the 200-tool list (two stopped at the budget, one finishing, one with nothing left): 200 tools logged once, 0 failed, each job exit 0; the pilot-log refusal cancels the chain; `submit.sh` for each path with `sbatch` stubbed. Two bugs found and fixed this way: the EXIT trap's `wait` made every vLLM job exit 143 (Slurm FAILED; `pilot.sbatch` has the same line), and rewriting the view with `views generate` would have called, and logged as failed, every tool not yet logged.
  - On Delta (2026-12-07): `setup.sh` done (Tool-Embed, raw ToolRet queries downloaded); `dryrun.sh` 17/17 PASS. First submission: `qwen3-emb-inst` `d0` on the interactive partition (job 25071723); `dfull` refused, because the interactive partition takes one submitted job per user (`QOSMaxSubmitJobPerUserLimit`). `submit.sh` now handles that (one job, views together, no chains there); the other jobs go on `gpuA40x4`.
- **2026-11-30: pilot GPU work done.** About 1.7 GPU-hours for the whole pilot (embeddings 1.2, the failed first vLLM job 0.06, the three pilot jobs 0.5). Generation in job 24764394: `dcon` 683/683, exported (sha256 `90883cd6…f084`); `d0_queries` 679/683, export refused. The 4 failures (`toolACE_tool_15818`, `toolACE_tool_6809`, `toolbench_tool_11284`, `toolbench_tool_685`) were cut at `max_tokens` (512), so `--retry-failed` would repeat them at temperature 0; WS-A decides. None of the 4 is in a pilot pool (the Rule 8 check passed), so every pilot run completed. Archives and the unexported `d0_queries` files sent to WS-A for the 30-sample review and HO-7.
- **2026-11-29:** WS-B's embeddings ran on Delta (5 one-hour jobs, 13–16 min each, archives sent to WS-B), and WS-B merged the Qwen3 and oracle pools and pilot tool list v2 (683 tools). Gemini `pilot_api` block done locally (2/2 runs; BM25 8/30 correct with 5 "None", oracle 14/30). The first vLLM job (1.7B, 24730571) failed after 3.5 min: FlashInfer sampler kernels missing, and vLLM served the model under its snapshot path. Fixed on `ws-c/delta-jobs`: `VLLM_USE_FLASHINFER_SAMPLER=0` in `env.sh`; `--served-model-name` and a name check in `pilot.sbatch`. The held 8B job (24730728) has the old script and must be cancelled and resubmitted.
- **First dry run on Delta (2026-11-28):** 12 of 13 checks passed (tests, data hashes, models, embedding imports, plans, mock pilot runs, mock generation). vLLM: installed with its compiled kernels (`_C_stable_libtorch.abi3.so`), but importing it from `/work/hdd` took about 14 minutes, and `vllm serve --help` can't run without a GPU. Fix on `ws-c/delta-jobs` (second PR): both Python environments on `/work/nvme/bjff/$USER/odtr`, vLLM's version read from its metadata, and a dry-run check that times the import. Next: rerun `setup.sh` and `dryrun.sh`; then the 1.7B pilot job as the first real vLLM test.

Delta job scripts, merged in PR #18 (2026-11-28):
- `scripts/delta/`:
  - `env.sh`: paths under `/work/hdd/bjff/$USER/odtr`;
  - `setup.sh`: uv, the project environment, a separate vLLM 0.33.0 environment (it pins torch 2.14; the project uses 2.15), the three models at their pinned revisions, the data hash check;
  - `dryrun.sh`: every job step without a model (tests, data and model checks, the mock pilot block on real data, mock generation), PASS/FAIL per check;
  - `submit.sh`: checks, plan, worst-case cost, asks before `sbatch`, refuses duplicates or jobs with no work;
  - `embed.sbatch` (WS-B's step), `pilot.sbatch` (vLLM, `check-endpoint`, WS-A's generation for 8B, `run-block`, one archive);
  - `check.py`: model info, model cache, data hashes, embedding and generation work left.
- `odtr selection plan`: what `run-block` would do without a model (done / ready with calls left / after-generation / blocked with the reason). `load_run_inputs` is now shared by `run` and `plan`. New test.
- `docs/serving.md` §9 rewritten: first-session facts, the scripts, the steps, getting results back.
- Tried locally against a scratch layout: `dryrun.sh` passes every check except the three that need Delta's packages (models, faiss, vLLM).
- Earlier work (prompt-length guard, DEC-9 signature step, vLLM bf16 entries) merged in PR #16 (2026-11-27).

## Blocked
- Nothing blocks WS-C. WS-C is behind: the duplicate-name fix (DEC-9), the Qwen3-4B and DEC-2 pins, the FP4 blocks and the selection job (due Sat 5 / Sun 6) are next, after the generation and embedding jobs above, which WS-A and WS-B were waiting on.

## Done (internal, not handoffs)
- DEC-1: pilot and FP4 both on NCSA Delta, vLLM bf16. Only Akshay can log in (Duo), so he submits every GPU job.
- DEC-9: the signature step (2026-11-26), on top of the formatting-only steps.
- Qwen3 on Ollama thinks unless `reasoning_effort: none` is sent (`think: false` doesn't work on the OpenAI-compatible endpoint). On vLLM: `chat_template_kwargs: {enable_thinking: false}`.
- Gemini check passes live (`gemini-2.5-flash`, thinking off).

## Notes for next session
- First Delta session (2026-11-28): account `bjff-delta-gpu` (shared; 80 of 100 hours left), A40 46 GB, driver 595.71 (CUDA 13.2), GPU nodes online, `gpuA40x4` queue often full.
- Newer `scp` (SFTP) doesn't expand `{a,b}` in remote paths; name each file, or use `*`.
- Each pilot job archives every run for its selector, so the latest archive per selector is complete.
- After FP4: clear `$ODTR/uv-cache` on Delta.
- vLLM 0.33.0 works with Delta's driver (2026-11-29), with the PyTorch sampler and `--served-model-name`. vLLM is ready about 180 s after start.
- Gemini answers "None" when the right tool isn't among the candidates (63% of BM25 pilot queries). Correct behavior, scored incorrect by design; mention it in the pilot results.
- Still to do: the kill-and-restart test against a live endpoint (the Delta pilot job is a natural place).
- After FP3: E-C1, DEC-6, DEC-2.
