# Decisions

One entry per decision in `PLAN.md` §5. The owner fills in the entry; the team agrees at a sync.

"Proposed" means the entry is written but the team has not yet agreed to it. Proposals for FP3 are on the agenda of the team meeting on 2026-11-17. Change the status to "decided" once agreed.

## DEC-1: Compute and inference backend
- Status: decided (FP4 GPU access approval pending)
- Owner: WS-C
- Decision:
  - **Pilot and FP4 runs:** NCSA Delta, through the professor's ACCESS allocation (access granted by 2026-11-26). vLLM 0.33.0, bf16, Qwen3 pinned by Hugging Face commit (`qwen3-*-vllm` in `configs/models.yaml`). Running the pilot here too (changed 2026-11-26) removes the 4-bit Rule 6 exception, so pilot and FP4 numbers come from the same setup. Only Akshay can log in (NCSA Duo), so he submits every GPU job.
  - **Local development:** Ollama 0.19.0 with 4-bit (Q4_K_M) Qwen3, pinned by tag and digest. Results from it are not reported.
  - GPU type, vLLM version, Slurm or not, and the Hugging Face commits are recorded in `docs/serving.md` and `configs/models.yaml` once access is granted.
- Thinking off (PLAN.md Phase 6), checked 2026-11-18:
  - On Ollama's OpenAI-compatible endpoint, `reasoning_effort: "none"` disables Qwen3 thinking. `think: false` does not.
  - On vLLM: `chat_template_kwargs: {enable_thinking: false}`.
  - `odtr selection check-endpoint` verifies it.
- Why: the team aims to finish FP3 by 2026-11-23 (progress report that day; compute-blocked work may run until the extended deadline, 2026-11-30), and the pilot (about 1,320 calls) fits on a 16 GB laptop. FP4 needs about 200k calls at full precision on one fixed server, which needs a GPU.
- Date: 2026-11-18

## DEC-2: API reference model
- Status: open (deferred until after FP3)
- Owner: WS-C
- Decision: The team has Gemini API access. FP3 includes only a small Gemini check (about 60 calls) to measure cost per call. The model and snapshot for the full API block are chosen after FP3.
- Why:
- Date:

## DEC-3: Dense retriever for oracle and split pools
- Status: decided (2026-11-28, FP3 pilot; the dev oracle pools are frozen from it)
- Owner: WS-B
- Decision: Qwen3-Embedding-0.6B, for both the oracle pools and the split-condition pools.
- Why: `PLAN.md` §5: Tool-Embed was trained on expanded documents, so the general embedder is the neutral choice. It also runs on an M-series Mac. Tool-REX reports Qwen3-Embedding-0.6B on both the original and the expanded documents (Table 2), so it is checked in both parts of the replication gate. Tool-Embed-0.6B is not reported on the original documents at all (`docs/replication.md` §2).
- Config: `retrieval.oracle_retriever: qwen3-emb` in `configs/base.yaml`; pinned at `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` in `configs/models.yaml`.
- Result: dev oracle pools built from the `qwen3-emb` `d0` ranking and frozen, manifest `sha256:3775393ad4bb28f4f0540eaff42f8338d76a9bcac5991a926681450b8ebc243e` (`docs/replication.md` §7). Changing the retriever now would need a new oracle and a new digest.
- Result (FP4, HO-6, 2026-12-06): the test oracle pools added from the same cache, with dev unchanged. The new manifest is `sha256:66074147706914dd0799a60f0887f8007ad4d9341c769a25647d4d22b04d5cc2`; it records the dev freeze under `extends` (`docs/replication.md` §7).
- Date: 2026-11-28 (proposed in the FP3 sprint plan)

## DEC-4: Query instructions for the dense embedders
- Status: decided by WS-B (2026-12-05); for the team's thumbs-up at the Sunday sync
- Owner: WS-B
- Decision:
  - **Qwen3-Embedding-0.6B and Tool-Embed-0.6B:** queries get the fixed instruction `"Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"`, the `prompts.query` stored with each model (`config_sentence_transformers.json` at the pinned revisions: the same string for both). Documents get none. Max sequence length 8192 for both. Unchanged from the FP3 pilot for Qwen3, so the pilot pools and the dev oracle stand, and the test oracle is frozen from the existing cache.
  - **ToolRet's per-query `instruction` field is never used in the study.** It is used only to check the replication, by the retrievers marked `replication_only` (`bm25s-inst`, `qwen3-emb-inst`), whose caches are never pooled.
- Why:
  - FP2 and `docs/data_audit.md` §4: ToolRet generated the per-query instructions with access to the gold tools, so they leak the label into the query.
  - E-B1 Part 1 shows that Tool-REX's Table 2 used them: bm25s with the instruction reproduces their BM25 `d0` row within 0.2 points; without it, 14 points lower (`docs/replication.md` §5). So the gate is checked in their setting, and the study's numbers are not comparable with Table 2.
  - Tool-Embed: its own stored prompt, rather than Tool-REX's generic code path (which reaches it by HF name with first-token pooling; `docs/replication.md` §3).
- Date: 2026-12-05 (FP3 pilot setting since 2026-11-19)

## DEC-5: Generator LLM for generated views
- Status: proposed (FP3 pilot done; FP4 full-catalog policy proposed 2026-12-06, waiting for the team's thumbs-up)
- Owner: WS-A
- Decision:
  - **FP3 pilot:** Qwen3-8B in bf16 on vLLM on NCSA Delta (`qwen3-8b-vllm` in the `generator` group of `configs/models.yaml`: Hugging Face revision `b968826d9c46dd6066d109eabc6255188de91218`, vLLM 0.33.0).
    - It generates `d0_queries` and `dcon` only for the tools in WS-B's pilot tool list (`results/pilot/pilot_tools.json`: 683 tools in v2; v1 had 424 and was never generated).
    - Decoding: temperature 0, `max_tokens` 512, thinking off (`chat_template_kwargs: {enable_thinking: false}`), no retries.
    - Ran on Delta, job 24764394 (2026-11-30): `dcon` 683/683, `d0_queries` 679/683.
    - **The 4 `d0_queries` tools cut at `max_tokens` stay failures** (2026-11-30), with no retry and no higher limit for them, because Rule 5 fixes `max_tokens`. No pilot run needs them (they are not in the oracle pool). Listed in `docs/data_audit.md` §9.
  - **Local runs:** `qwen3-8b` (Ollama, 4-bit) is pinned for local runs and dry runs only. Its output is never committed as a pilot view.
  - **FP4, full catalog (proposed 2026-12-06, Samarth; the team confirms):**
    - **Generator:** the same pin as the pilot (`qwen3-8b-vllm`, bf16, temperature 0, thinking off, no retries), for `d0_queries`, `dcon` and `d_errfb`.
    - **`max_tokens` 1024 for every tool and every generated view** (`configs/base.yaml`, `views.generation.max_tokens`), up from 512. Rule 5 fixes one value per view, not 512. The pilot's 4 cut outputs (all `d0_queries`): 3 were five long but valid queries that needed more room (`toolACE_tool_15818`, `toolACE_tool_6809`, `toolbench_tool_685`); 1 degenerated into a run of zeros (`toolbench_tool_11284`). The pilot's 99th percentile is 422 completion tokens for `d0_queries` and 98 for `dcon` (max 128), so 1024 costs almost nothing extra and leaves only degenerate outputs cut.
    - **Fallback for what is still unusable:** a tool whose output is cut at 1024 tokens or does not parse gets its `d0` text in that view (`odtr views generate --fallback-d0`), so every view covers the whole catalog (Rule 8). The log keeps the failure, so each fallback is traceable; the count per view is reported in `docs/data_audit.md` and the paper. An endpoint error is never a fallback: it is called again with `--retry-failed`.
    - **One setting per log:** generation refuses to resume a log written with another `max_tokens` or another prompt (`LogMismatchError`), so the full-catalog run starts a fresh log and never reuses the pilot's 512-token entries.
    - **`dcon` prompt revised** (`prompts/gen_dcon.txt`, 2026-12-06): the not-use clause is now a separate instruction, written only when the documentation states a restriction, with generic warnings named as unwanted; an input is called required only when the documentation marks it required (two pilot errors, audit §9). The pilot `dcon` added a not-use clause to 97% of tools. The generation pilot (E-A1 Part 1) checks the new rate before the prompts are frozen.
- Why: Delta became available (DEC-1), and the same weights in full precision are closer to what FP4 will use than a 4-bit local model. It is also the model WS-C serves for the 8B selector, so the pin is shared.
- Date: 2026-11-27 (was: local Qwen3-8B on Ollama, proposed 2026-11-17); pilot run and the failure decision added 2026-11-30; FP4 full-catalog policy proposed 2026-12-06

## DEC-6: Selector whose dev failures feed the error-feedback rewrite
- Status: open (after FP3)
- Owner: WS-A with WS-C
- Decision:
- Why:
- Date:

## DEC-7: Definition of dfull
- Status: proposed (WS-A's decision; waiting for the team's thumbs-up)
- Owner: WS-A
- Decision:
  - **`dfull` is Tool-REX's released document** (`Lux1997/Tool-REX-Tools` @ `89a6d1eb`, which is the dataset Tool-DE's code loads as `Lux1997/Tool-DE-Tools`). That document is the ToolRet JSON document with a `tool_profile` object added. It is indexed and shown as the JSON string itself: Tool-DE embeds the `documentation` string directly, with no template.
  - **Serialization:** every view is `json.dumps(doc, ensure_ascii=False)`, the same serialization Tool-REX uses.
    - `d0` is the ToolRet document serialized this way. It differs from ToolRet's stored string only for the 950 tools that contain non-ASCII text, which ToolRet stored with `\uXXXX` escapes.
    - Rebuilding `d0` plus the full `tool_profile` reproduces the released document byte for byte for all 44,441 tools with a usable profile.
  - **Single-field views** (`d0_func`, `d0_tags`, `d0_whenlim`): the `d0` document plus a `tool_profile` that holds only that view's fields, in Tool-REX's key order (`function`, `tags`, `when_to_use`, `limitation`).
  - **Values are used exactly as released**, not the cleaned S-1 columns. The cleaning differs for 8 tools: 6 have an empty `limitation`, one has `tags` as a string, and one has a leading space. Built this way, `dfull` equals the released document for all 44,441 tools (checked on the full catalog, 2026-11-18).
  - **Tools without a usable profile:** 12 tools (11 malformed Tool-REX documents and one empty profile) use `d0` in every Tool-REX-derived view. A tool that lacks a field (for example `limitation`) gets `d0` plus whatever fields it has.
- Why:
  - Using the released document is what the replication gate (E-B1 Part 2) compares against.
  - One serialization for every view means views differ only in content, never in escaping. This keeps Rule 1's "only the view changes" literal.
- Date: 2026-11-18

## DEC-8: Length-matched padding scheme
- Status: proposed (WS-A's decision; waiting for the team's thumbs-up)
- Owner: WS-A
- Decision:
  - **Length unit:** whitespace-separated words of the view text, the same count as `ViewRow.n_words`. No tokenizer is involved, so the padding is the same for every selector.
  - **Target:** each tool's own `dfull` length. `d0_pad` has exactly as many words as `dfull` for all 44,453 tools.
  - **Placement:** one key, `"padding"`, added at the end of the `d0` JSON document, in the same position `tool_profile` takes in `dfull`.
  - **Filler:** the fixed sentence "This sentence is filler and carries no information.", repeated and cut to the needed word count. It is the same text for every tool, contains nothing about any tool, and is fully deterministic.
  - **Tools whose `dfull` is no longer than `d0`:** the 12 without a usable profile keep `d0` unchanged.
  - The configuration lives in `configs/base.yaml` under `views.padding`.
- Why:
  - `dfull` vs `d0_pad` on the oracle pool separates the effect of the profile's content from the effect of its length (`PLAN.md` Phase 8).
  - Words are the unit the view files already record, and they don't depend on any one model's tokenizer.
  - An obviously empty sentence avoids adding anything a selector could read as tool information.
- Date: 2026-11-18

## DEC-9: Output parse rule
- Status: proposed
- Owner: WS-C
- Decision (implemented in `parse_output`, `src/odtr/selection.py`):
  1. Remove formatting around the answer: whitespace, quotes, backticks, `**`, and a leading "Tool name:" label (copied from our card template).
  2. Match exactly against the candidate names. If none matches, use a case-insensitive match, but only if it is unique. Failing both, do the same two matches against the candidate names without a trailing call signature, e.g. `solve` for a candidate named `solve(x, y)`, again only if unique (added 2026-11-26: 562 catalog names carry a signature, and both Gemini and Qwen answered such tools with the bare name).
  3. Failing that, drop trailing sentence punctuation (`.,;:!`) and repeat step 2.
  - No substring or fuzzy matching. Anything else is a parse failure, scored incorrect and kept.
  - Used untuned for the FP3 pilot; fixed after the DEC-6 run and frozen at the freeze.
- Why: the proposal in `PLAN.md` §5, plus steps for formatting a model adds around a correct name. Each added step only removes formatting or a signature the card shows; none chooses between candidates.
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
  - **Selectors:** Qwen3-8B and Qwen3-1.7B, bf16 on vLLM on NCSA Delta (changed 2026-11-26 from 4-bit on local Ollama; see DEC-1).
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
