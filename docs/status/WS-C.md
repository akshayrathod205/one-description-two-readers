# Status — WS-C (Selection and serving)
Last updated: 2026-12-04 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-4 (FP3 scope)**, merged in PR #9 (2026-11-21): `docs/serving.md`, Ollama and Gemini entries in `configs/models.yaml`, `check-endpoint`.
- **HO-5 (FP3 scope)**, merged in PR #9: the OpenAI-compatible client, the DEC-9 parser, the async runner (resume, `pilot` split, Rule 8 check), `configs/matrix.yaml` with the `pilot` and `pilot_api` blocks, and the commands `run`, `expand`, `run-block`, `check-endpoint`.

- **HO-9 (FP3 scope)**, merged in PR #25 (2026-11-30): the pilot records in `results/pilot/runs/`, 46 complete runs, 30 dev queries each. `odtr contracts check --runs results/pilot/runs`: 138 seam files valid. `odtr report analyze` runs on them (184 score rows).
  - Qwen3-8B and Qwen3-1.7B, 22 runs each (`pilot` block), vLLM 0.33.0 bf16 on one A40, commit `6f54a21`, clean. Jobs 24764394 (8B, 18 min, including generation), 24764393 and 24764395 (1.7B, 6 + 4 min).
  - Gemini, 2 runs (`pilot_api` block), local, commit `0c1a49a`, clean.

## In progress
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
- Nothing. FP4 tasks are in the FP4 sprint section of `workstreams/WS-C_selection_serving.md`; first: the duplicate-name fix (DEC-9), the Qwen3-4B and DEC-2 pins, the FP4 blocks, and the Delta jobs under 60 minutes, by Sun 2026-12-06.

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
