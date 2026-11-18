# Decisions

One entry per decision in `PLAN.md` §5. The owner fills in the entry; the team agrees at a sync.

"Proposed" means the entry is written but the team has not yet agreed to it. Proposals for FP3 are on the agenda of the team meeting on 2026-11-17. Change the status to "decided" once agreed.

## DEC-1: Compute and inference backend
- Status: decided (FP4 GPU access approval pending)
- Owner: WS-C
- Decision:
  - **FP3 pilot:** local Ollama 0.19.0, with 4-bit (Q4_K_M) Qwen3-8B and Qwen3-1.7B (the Rule 6 exception). Pinned by tag and digest in `configs/models.yaml`.
  - **FP4 reported runs:** the external GPUs arranged with the professor (2026-11-18). Approval takes a few days. Serving: vLLM, bf16, as planned.
  - GPU type, vLLM version, Slurm or not, and the Hugging Face commits are recorded in `docs/serving.md` and `configs/models.yaml` once access is granted.
- Thinking off (PLAN.md Phase 6), checked 2026-11-18:
  - On Ollama's OpenAI-compatible endpoint, `reasoning_effort: "none"` disables Qwen3 thinking. `think: false` does not.
  - On vLLM: `chat_template_kwargs: {enable_thinking: false}`.
  - `odtr selection check-endpoint` verifies it.
- Why: FP3 is due 2026-11-23 (target: submit 2026-11-22), and the pilot (about 1,320 calls) fits on a 16 GB laptop. FP4 needs about 200k calls at full precision on one fixed server, which needs a GPU.
- Date: 2026-11-18

## DEC-2: API reference model
- Status: open (deferred until after FP3)
- Owner: WS-C
- Decision: The team has Gemini API access. FP3 includes only a small Gemini check (about 60 calls) to measure cost per call. The model and snapshot for the full API block are chosen after FP3.
- Why:
- Date:

## DEC-3: Dense retriever for oracle and split pools
- Status: proposed
- Owner: WS-B
- Decision: Qwen3-Embedding-0.6B, for both the oracle pools and the split-condition pools.
- Why: `PLAN.md` §5: Tool-Embed was trained on expanded documents, so the general embedder is the neutral choice. It also runs on an M-series Mac.
- Date:

## DEC-4: Query instructions for the dense embedders
- Status: open (after FP3; belongs to the replication gate)
- Owner: WS-B
- Decision:
- Why:
- Date:

## DEC-5: Generator LLM for generated views
- Status: open (FP3 part proposed)
- Owner: WS-A
- Decision: For the FP3 pilot, local Qwen3-8B on Ollama, generating `d0_queries` and `dcon` only for the tools in the pilot pools (a few hundred calls). If that is too slow, use Gemini. The generator for full-catalog generation is chosen after FP3.
- Why:
- Date:

## DEC-6: Selector whose dev failures feed the error-feedback rewrite
- Status: open (after FP3)
- Owner: WS-A with WS-C
- Decision:
- Why:
- Date:

## DEC-7: Definition of dfull
- Status: open (WS-A decides by 2026-11-18)
- Owner: WS-A
- Decision: Use Tool-REX's released expanded document if it exists; otherwise, our concatenation of `d0` and the four fields with Tool-REX's template.
- Why:
- Date:

## DEC-8: Length-matched padding scheme
- Status: open (WS-A decides by 2026-11-19)
- Owner: WS-A
- Decision:
- Why:
- Date:

## DEC-9: Output parse rule
- Status: proposed
- Owner: WS-C
- Decision (implemented in `parse_output`, `src/odtr/selection.py`):
  1. Remove formatting around the answer: whitespace, quotes, backticks, `**`, and a leading "Tool name:" label (copied from our card template).
  2. Match exactly against the candidate names. If none matches, use a case-insensitive match, but only if it is unique.
  3. Failing that, drop trailing sentence punctuation (`.,;:!`) and repeat step 2.
  - No substring or fuzzy matching. Anything else is a parse failure, scored incorrect and kept.
  - Used untuned for the FP3 pilot; fixed after the DEC-6 run and frozen at the freeze.
- Why: the proposal in `PLAN.md` §5, plus steps for formatting a model adds around a correct name. Each added step only removes formatting; none chooses between candidates.
- Date:

## DEC-10: Where raw traces live for FP4
- Status: open (after FP3; FP3 sample records go in `results/pilot/`)
- Owner: WS-D
- Decision:
- Note: `PLAN.md` §5 still lists a Hugging Face dataset as one option. The team dropped Hugging Face for sharing files during the work (DEC-13); whether it stays an option for publishing FP4 traces is still to decide. Revisit the options list when deciding DEC-10.
- Why:
- Date:

## DEC-11: Agentic scope
- Status: parked until after FP3
- Owner: WS-0
- Decision:
- Why:
- Date:

## DEC-12: FP3 pilot scope
- Status: proposed
- Owner: team
- Decision:
  - **Queries:** the `pilot` split, 30 dev queries (10 per category), one trial each.
  - **Selectors:** Qwen3-8B and Qwen3-1.7B on local Ollama.
  - **Retrievers:** BM25 and Qwen3-Embedding-0.6B.
  - **Conditions:** 22 runs per selector (`PLAN.md` Phase 9), plus a Gemini check of about 60 calls.
  - **Rule 8 pilot exception:** `d0_queries` and `dcon` cover only the pilot tools.
  - **No freeze for FP3.** The freeze moves to M4.
  - **Repo:** made public before submission.
- Why: FP3 asks for a harness and a pilot of at least 10 tasks per condition, not the full experiment or the freeze.
- Date:

## DEC-13: How data moves between members
- Status: proposed
- Owner: team
- Decision: Git only, with no artifact store (Hugging Face was dropped).
  - Code is shared through git, and each member rebuilds cheap stages locally with `make`.
  - Small outputs that are slow to rebuild (pilot pools, pilot generated views, pilot records) are committed under `results/pilot/`, and `make pilot-inputs` copies them into `$ODTR_DATA_ROOT`.
  - Large files stay on each machine.
- Why: Setting up a storage service costs time we don't have. The only expensive outputs that others need are small.
- Date:
