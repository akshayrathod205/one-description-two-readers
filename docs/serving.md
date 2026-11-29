# Serving (WS-C)

How to run the selector models and call them, for:
- WS-A's generation (`d0_queries` and `dcon` for the pilot tools);
- the FP3 pilot runs;
- anyone debugging locally.

**Pilot and FP4 runs:** vLLM at full precision (bf16) on NCSA Delta (DEC-1): the `-vllm` entries in `configs/models.yaml`, run with the scripts in `scripts/delta/` (section 9).

**Local development:** Ollama with 4-bit Qwen3 (sections 1–6). Fine for testing code; its results are never compared with Delta runs (Rule 6).

## 1. Install and pull (FP3)

1. Install Ollama **0.19.0**. That version is pinned in `configs/models.yaml`; if you use another, tell WS-C so the pin can be updated. Check with `ollama --version`.
2. Pull the models:

   ```bash
   ollama pull qwen3:1.7b   # 1.4 GB download, runs on any laptop
   ollama pull qwen3:8b     # 5.2 GB download; needs a 16 GB machine
   ```

3. Check that you have the pinned weights. The digests must match the `snapshot` field in `configs/models.yaml`:

   ```bash
   curl -s localhost:11434/api/tags | python3 -c "import json,sys; [print(m['name'], m['digest']) for m in json.load(sys.stdin)['models'] if m['name'].startswith('qwen3:')]"
   ```

   | Model | Digest | Quantization |
   |---|---|---|
   | `qwen3:1.7b` | `8f68893c685c…1730e7` | Q4_K_M |
   | `qwen3:8b` | `500a1f067a9f…2b8b41` | Q4_K_M |

   If a digest differs, Ollama has re-published the tag. Stop and tell WS-C: a different digest means different weights.

## 2. Configure

In `.env` (gitignored; copy from `.env.example`):

```bash
BASE_URL=http://localhost:11434/v1   # Ollama's OpenAI-compatible endpoint
API_KEY=unused                       # Ollama ignores it, but the client needs a value
```

`make` targets load `.env` automatically. For a bare `uv run odtr ...` command, load it into your shell first with `set -a; source .env; set +a`.

## 3. Check the endpoint

```bash
uv run odtr selection check-endpoint --selector qwen3-1.7b
uv run odtr selection check-endpoint --selector qwen3-8b
```

This sends three toy selection prompts. It prints each answer, the token counts and the latency, and **fails if the model produced any thinking**.

Expected output: each answer is just a tool name, about 3 completion tokens, ending with `OK: no thinking produced`.

## 4. Thinking must be off

Qwen3 thinks by default. Before any visible answer, it spends the whole `max_tokens` budget (64) on thinking, so the answer comes back **empty** and every call becomes a parse failure.

On Ollama's OpenAI-compatible endpoint (checked 2026-11-18 on 0.19.0):

| Request field | Effect |
|---|---|
| (none) | Thinks. Content is empty, and the thinking comes back in `reasoning` |
| `"think": false` | **Still thinks.** This field only works on Ollama's native `/api/chat` |
| `"reasoning_effort": "none"` | No thinking. Content is just the tool name |

The selector entries in `configs/models.yaml` carry `extra_body: {reasoning_effort: none}`, and the runner sends it with every call. On vLLM (FP4) the equivalent is `chat_template_kwargs: {enable_thinking: false}`.

### Context window (checked 2026-11-26)

Ollama serves every model with one context window, **4,096 tokens by default**, and **silently cuts longer prompts from the start**. That drops the system prompt, so the model chats instead of naming a tool. On the BM25 pilot pools, half the prompts are longer than 4,096 tokens (the largest seen: about 11,400), and every cut prompt failed to parse.

Start Ollama with a larger window, matching `context_length` in the model's entry (16,384 for the Ollama entries):

```bash
OLLAMA_CONTEXT_LENGTH=16384 ollama serve
# if Ollama runs as a system service instead:
#   sudo systemctl edit ollama  ->  [Service]  Environment="OLLAMA_CONTEXT_LENGTH=16384"
#   sudo systemctl restart ollama
```

The runner and `check-endpoint` refuse to start if Ollama's window is smaller than `context_length`, and any call whose prompt reaches the window is recorded as a failure (`PromptTooLongError`), never scored as an answer. A larger window needs more memory: on a 4 GB GPU, part of the model moves to the CPU and calls get slower.

## 5. Calling the endpoint from your own code (WS-A generation)

Use the same settings as the selector, with your own prompt and `max_tokens`:

```python
import os
from openai import OpenAI

client = OpenAI(
    base_url=os.environ["BASE_URL"], api_key=os.environ.get("API_KEY", "unused"), max_retries=0
)  # Rule 5: no retries
resp = client.chat.completions.create(
    model="qwen3:8b",  # the model_id of your models.yaml entry
    messages=[{"role": "user", "content": "..."}],
    temperature=0,
    max_tokens=512,
    extra_body={"reasoning_effort": "none"},  # thinking off (section 4)
)
text = resp.choices[0].message.content
tokens = resp.usage.prompt_tokens, resp.usage.completion_tokens
```

WS-A pins the generator in the `generator` group of `configs/models.yaml`, using the same tag and digest as above.

## 6. Running the pilot (Fri 20)

The reported pilot runs on Delta (section 9). This section is the same block on a local machine, for testing: pass an Ollama entry with `--selector`. Needs a 16 GB machine for Qwen3-8B. You also need the pilot inputs: WS-A's `pilot` split and views (HO-2, HO-3), WS-B's pools (HO-6 + HO-8) and WS-A's generated views (HO-7).

```bash
make data views                 # rebuild processed data, splits and static views locally
make pilot-inputs               # copy the committed pools and generated views into $ODTR_DATA_ROOT

uv run odtr selection run-block --block pilot --selector qwen3-1.7b
uv run odtr selection run-block --block pilot --selector qwen3-8b
```

- `run-block` runs the 22 conditions of `configs/matrix.yaml` for one selector, one after another, with 4 calls in flight (`--concurrency` changes that).
- A condition that can't start (a missing pool or view, or a prompt view missing a pool tool, Rule 8) is reported as `failed`, and the rest continue.
- The outcome of every run is saved in `runs/_blocks/pilot__<selector>.json`.
- **It's resumable.** If it stops, rerun the same command: finished calls are skipped, and failed calls are kept as failures and not retried.
- To run a single condition: `uv run odtr selection expand --block pilot --out /tmp/pilot`, then `make run RUN=/tmp/pilot/<file>.yaml`.

When both selectors are done, copy the records for commit (HO-9) and check them:

```bash
mkdir -p results/pilot/runs && cp -R runs/pilot__* runs/_blocks results/pilot/runs/
uv run odtr contracts check --runs results/pilot/runs
make analyze RUNS=results/pilot/runs OUT=results/pilot
```

Ollama handles one request per model at a time unless `OLLAMA_NUM_PARALLEL` is set before `ollama serve`. To serve the runner's 4 in-flight calls in parallel, set `OLLAMA_NUM_PARALLEL=4`, if memory allows.

## 7. Gemini check (Fri 20)

The Gemini check uses Gemini's OpenAI-compatible endpoint with the same client. Add to `.env` (never commit the key):

```bash
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
GEMINI_API_KEY=<your key>
```

The `gemini` entry under `api` in `configs/models.yaml` uses `gemini-2.5-flash` with thinking off (`reasoning_effort: none`). To try another model, change `model_id` and `snapshot` there. Run:

```bash
uv run odtr selection check-endpoint --selector gemini
uv run odtr selection run-block --block pilot_api --selector gemini
```

That's 60 calls. Record tokens per call from the run summaries for the FP4 cost estimate.

## 8. Measured so far

| Where | Model | Prompt | Latency per call |
|---|---|---|---|
| WS-C laptop (RTX 3050 4 GB, 7 GB RAM) | qwen3:1.7b Q4_K_M | 3 toy cards, ~145 tokens | 0.1–0.3 s |
| same | qwen3:1.7b Q4_K_M | fixture pools, 10 cards | 0.3–0.7 s |
| Gemini API (2026-11-21) | gemini-2.5-flash, thinking off | 3 toy cards, ~135 tokens | 0.4–0.9 s |

Real pilot cards are longer, especially `dfull`, so expect more. Qwen3-8B hasn't been measured yet: the WS-C laptop doesn't have the memory for it.

## 9. NCSA Delta (pilot and FP4, DEC-1)

Checked in the first session (2026-11-28): account `bjff-delta-gpu` (shared, 100 hours deposited); A40 nodes (46 GB) with driver 595.71 (CUDA 13.2); GPU nodes reach the internet; partitions `gpuA40x4` (batch, 2 days) and `gpuA40x4-interactive` (1 hour). The A40 queue is often full, so jobs may wait before they start.

Only Akshay can log in (Duo at every `ssh`, `scp`, `rsync`), so the scripts in `scripts/delta/` are built for few logins and no GPU time without work:

| Script | Runs on | GPU |
|---|---|---|
| `setup.sh`: uv, the project environment, a separate vLLM environment (vLLM pins its own torch), the three models at their pinned revisions, the data hash check | login node | no |
| `dryrun.sh`: tests, the fixture pipeline, data and model checks, the `plan` for each selector, the pilot block with the mock selector on real data, generation with `--mock`; PASS/FAIL per check | login node | no |
| `submit.sh embed`, `submit.sh pilot <selector>`: the same checks, the plan, the worst-case cost and the balance, then asks before `sbatch`. Submits nothing if there is no work, or if the same job is already queued | login node | no |
| `embed.sbatch`: WS-B's Qwen3 embeddings (`docs/replication.md` §6). `submit.sh embed` sends one job per view still missing, each with its own archive: short jobs start sooner (backfill) and run in parallel | 1 A40 per view, up to 1 h each (`EMBED_HOURS=2` to raise) | yes |
| `pilot.sbatch`: starts vLLM (bf16, pinned revision) once, `check-endpoint`, WS-A's generation if `GENERATE=1` (Qwen3-8B only, `docs/data_audit.md` §10), `run-block`, stops vLLM, packs one archive | 1 A40, up to 2 h (8B) or 1 h (1.7B) | yes |

Everything large lives under `/work/hdd/bjff/$USER/odtr` (`scripts/delta/env.sh`): `repo/` (with `repo/data` as `ODTR_DATA_ROOT`), `uv-cache/`, `hf/` (models), `logs/`, `out/`. The two Python environments live on the NVMe filesystem, `/work/nvme/bjff/$USER/odtr/{venv,vllm-env}`: in the first dry run (2026-11-28), importing vLLM from `/work/hdd` took about 14 minutes, which a GPU job would pay before doing any work. vLLM can't start without a GPU (on a login node it stops with "Failed to infer device type"), so the dry run checks its version, its compiled kernels and the import time; the first pilot job (`qwen3-1.7b-vllm`, 1-hour limit) is the real test.

**Queue and charges (checked 2026-11-28).** The A40, A100 and interactive partitions all had 0 idle nodes; Slurm's first start estimates were the next day. Charge weights per GPU (`scontrol show partition`): `gpuA40x4` 500, `gpuA40x4-preempt` 250 (can be stopped and requeued), `gpuA40x4-interactive` 1000. CPU and memory are weighted so that a quarter node costs the same as one GPU, so the jobs ask for at most 8 CPUs and 48 GB. Waiting in the queue costs nothing.

**First vLLM job (2026-11-29, job 24730571, failed after 3.5 minutes).** vLLM 0.33.0 samples with FlashInfer by default; its prebuilt kernels aren't installed, and compiling them needs `nvcc` and `ninja`, which the GPU nodes don't have (`vllm download-kernels` can't run on a login node either). `env.sh` now sets `VLLM_USE_FLASHINFER_SAMPLER=0` (PyTorch sampler; results unchanged at temperature 0). The log also showed that offline, vLLM names the model by its snapshot path, so `pilot.sbatch` passes `--served-model-name` and checks the name before any call.

**Cost guards.** Each job checks its inputs, the model snapshot, the vLLM version and the GPU before loading anything, and stops within seconds if one is wrong. `odtr selection plan` (no model) lists each run as done, ready (calls left), after-generation or blocked, and exits 3 when nothing is ready; `submit.sh` and the job both use it. The runner and generation skip finished work, so a resubmitted job only does what is left. vLLM is stopped when the job ends, also on failure.

**Steps.**

```bash
# laptop, repo at the commit to run (committed: runs record the git commit and dirty state):
rsync -a --exclude .venv --exclude .env --exclude __pycache__ ./ \
  <NCSA user>@login.delta.ncsa.illinois.edu:/work/hdd/bjff/<NCSA user>/odtr/repo/
# Delta login node:
cd /work/hdd/bjff/$USER/odtr/repo
bash scripts/delta/setup.sh        # once; safe to rerun
bash scripts/delta/dryrun.sh       # every check must PASS
bash scripts/delta/submit.sh embed
bash scripts/delta/submit.sh pilot qwen3-8b-vllm
bash scripts/delta/submit.sh pilot qwen3-1.7b-vllm
squeue -u $USER                    # queued (PD) or running (R)
tail -f /work/hdd/bjff/$USER/odtr/logs/<job name>-<job id>.log
# laptop, after the jobs: every archive in one transfer
scp '<NCSA user>@login.delta.ncsa.illinois.edu:/work/hdd/bjff/<NCSA user>/odtr/out/*.tgz' .
```

`.env` is excluded from the copy: Delta needs no API key. The `odtr` commands on Delta read `ODTR_DATA_ROOT` from `env.sh`, not from `.env`.

**Results back.**
- `qwen3-emb-<job>.tgz` (about 30 MB) goes to WS-B: ranking caches, `source.json` files, the job log.
- `pilot-<selector>-<job>.tgz`: the run directories, `runs/_blocks/pilot__<selector>.json`, the job and vLLM logs, and for Qwen3-8B the exported generated views and their logs (`results/pilot/data/views/`, `results/pilot/logs/views/`, for WS-A's review). Unpack in the repo root; then `odtr contracts check` and `make analyze` as in section 6.

**Order.** The embeddings and the first pilot jobs (the BM25 runs, and generation for the current pilot tool list) don't depend on each other. When WS-B's Qwen3 and oracle pools and pilot tool list v2 are on main, copy the repo again and rerun `submit.sh pilot` for each selector: only the new runs and the new tools are done.
