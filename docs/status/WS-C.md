# Status — WS-C (Selection and serving)
Last updated: 2026-11-26 by Akshay (Claude Code session)

## Delivered
<!-- handoffs (HO-n) and artifacts others may rely on; true once merged to main -->
- **HO-4 (FP3 scope)**, merged in PR #9 (2026-11-21): `docs/serving.md`, Ollama and Gemini entries in `configs/models.yaml`, `check-endpoint`.
- **HO-5 (FP3 scope)**, merged in PR #9: the OpenAI-compatible client, the DEC-9 parser, the async runner (resume, `pilot` split, Rule 8 check), `configs/matrix.yaml` with the `pilot` and `pilot_api` blocks, and the commands `run`, `expand`, `run-block`, `check-endpoint`.

## In progress
Branch `ws-c/integration-fixes`, after an end-to-end run on real data (2026-11-26):
- **The end-to-end run.** `make data views pilot-inputs`, then the `pilot` block on local qwen3:1.7b and the BM25 half of `pilot_api` on Gemini. Records valid; WS-D's `report analyze` wrote the pilot tables. 6 of 24 runs completed: the 5 BM25 unified runs on qwen3:1.7b and BM25 `d0` on Gemini. The other 18 stopped at "pool file not found": they need the Qwen3 and oracle pools (WS-B). Two bugs found and fixed:
  - **Ollama cut long prompts.** Ollama's default window is 4,096 tokens, and it silently drops the start of longer prompts, which removes the system prompt. Half the pilot prompts are longer (the largest about 11,400 tokens). All 72 cut prompts failed to parse; only 8 of the 78 that fit failed. Fixes:
    - each `models.yaml` entry now has a required `context_length`;
    - a call whose prompt reaches it becomes a failure record (`PromptTooLongError`);
    - for Ollama, the runner and `check-endpoint` refuse to start if the served window is smaller (read from `/api/ps`), and name the fix (`OLLAMA_CONTEXT_LENGTH`). Tested live on this laptop: the check refuses at 4,096.
  - **Tool names with a call signature.** 562 catalog names end in a signature, e.g. `rationalize_denominator_general(num_sqrt1, …)`, and models answer with the bare name. DEC-9 step 2 now also matches names without the signature, only when the match is unique.
- **Delta:** `qwen3-1.7b-vllm` and `qwen3-8b-vllm` added to `configs/models.yaml`: bf16, Hugging Face commits read 2026-11-26, vLLM 0.33.0, context 32,768, thinking off with `chat_template_kwargs`. The `pilot` block now uses them (DEC-1 and DEC-12 updated). The Ollama entries stay for local runs.
- **Docs:** `docs/serving.md` section 4 (context window), sections 6 and 9 for Delta; DEC-9 entry updated.
- **Tests:** 54 in `tests/test_selection.py`: parser signature cases, context-length failure records, the Ollama preflight refusal, and the vLLM pins.

## Blocked
- **Delta job scripts and `docs/serving.md` section 9:** wait for Akshay's first Delta session (account name, storage paths, CUDA modules, whether GPU nodes reach the internet).
- **The 17 other pilot runs per selector:**
  - HO-6 + HO-8 (WS-B): the Qwen3 pools for all 5 static index views, and the frozen oracle. Akshay runs the embeddings on Delta and sends WS-B `data/cache/qwen3-emb/`; WS-B builds the pools.
  - HO-7 (WS-A): `d0_queries` and `dcon`. `views generate` still refuses to run without `--mock`, and its `--tool-ids` doesn't read `pilot_tools.json`. Akshay runs generation on Delta once WS-A's code is in.
- **The second Gemini run** (oracle `d0`): waits on the oracle pools.

## Done (internal, not handoffs)
- DEC-1: pilot and FP4 both on NCSA Delta, vLLM bf16. Only Akshay can log in (Duo), so he submits every GPU job.
- DEC-9: the signature step (2026-11-26), on top of the formatting-only steps.
- Qwen3 on Ollama thinks unless `reasoning_effort: none` is sent (`think: false` doesn't work on the OpenAI-compatible endpoint). On vLLM: `chat_template_kwargs: {enable_thinking: false}`.
- Gemini check passes live (`gemini-2.5-flash`, thinking off).

## Notes for next session
- The first Delta session's output (from Akshay) gives what the job scripts need. Then write:
  1. a pilot job: start vLLM on one A40, wait until it answers, `run-block` for each selector, stop it;
  2. an embedding job running WS-B's `retrieval build --retriever qwen3-emb` command (from `docs/replication.md` §6), for all 5 views;
  3. a generation job running WS-A's command, once it exists;
  4. `docs/serving.md` section 9: submitting, checking, and getting results back.
- Confirm on Delta that vLLM 0.33.0 runs with Delta's CUDA, and fix `backend_version` if a different release is installed.
- Gemini answers "None" when the right tool isn't among the candidates (63% of BM25 pilot queries). Correct behavior, scored incorrect by design; mention it in the pilot results.
- Still to do: the kill-and-restart test against a live endpoint.
- After FP3: E-C1, DEC-6, DEC-2.
