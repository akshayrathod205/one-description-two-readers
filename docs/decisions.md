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
- Status: proposed (2026-12-07, WS-C; the team confirms)
- Owner: WS-C
- Decision (proposed): `gemini-3.5-flash-lite` (`configs/models.yaml`, `api` group) with `reasoning_effort: minimal`, through Gemini's OpenAI-compatible endpoint with the same client, prompt, parser and `max_tokens` (64) as the Qwen3 selectors. The snapshot is the model ID: Google publishes no versioned ID or weights digest for it. Used for the `fp4_api` block (37 runs × 200 `api_subset` queries = 7,400 calls).
- Why:
  - `gemini-2.5-flash` (the FP3 cost check, run 2026-11-29/30) was shut down on 2026-12-01; its ID now routes to `gemini-3.5-flash-lite`, the replacement Google names (deprecations page, read 2026-12-07). The pilot records are 2.5 Flash; the `gemini` entry must not be run again.
  - First choice was `gemini-2.5-flash-lite`, the only current Gemini model whose thinking turns off (`reasoning_effort: none`; "Reasoning cannot be turned off for Gemini 3 or Gemini 4 models", Google's OpenAI-compatibility page). Google refuses it to projects that never used it: 404 "This model models/gemini-2.5-flash-lite is no longer available to new users" (checked 2026-12-07).
  - So the API model runs with **minimal thinking, not off**, unlike the Qwen3 selectors; the paper says so. Checked 2026-12-07: `odtr selection check-endpoint --selector gemini-3.5-flash-lite` passes (3/3 correct, no thinking text, 3 completion tokens each), and a direct call at `max_tokens` 64 finished with `finish_reason: stop` and `total_tokens` = prompt + completion (52 + 3), i.e. no hidden thinking tokens counted on these toy prompts. Watch `completion_tokens` and `finish_reason` in the block's records: a cut answer is recorded as a failure, never scored.
  - Cost: with the pilot's prompt sizes (about 2,900–6,300 tokens, ~4,500 on average), the block is about 33M input tokens: ≈ $10–11 at $0.30 / 1M input and $2.50 / 1M output (outputs are a few tokens). Prices from Google's pricing page, read 2026-12-07; cite the page on the day of the run (Rule 9).
- Alternative, if the team wants a stronger reference model: `gemini-3.6-flash` (minimal thinking, ≈ $25–30 at $0.75 / $3.75 per 1M until 2026-12-31).
- Date: proposed 2026-12-07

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
  - **ToolRet's per-query `instruction` field is never used in the study.** It is used only to check the replication, by the retrievers marked `replication_only` (`bm25s-inst`, `qwen3-emb-inst`, `tool-embed-inst`), whose caches are never pooled.
- Why:
  - FP2 and `docs/data_audit.md` §4: ToolRet generated the per-query instructions with access to the gold tools, so they leak the label into the query.
  - E-B1 Part 1 shows that Tool-REX's Table 2 used them: bm25s with the instruction reproduces their BM25 `d0` row within 0.2 points; without it, 14 points lower (`docs/replication.md` §5). Qwen3 and Tool-Embed confirm it (2026-12-09): with the instruction, Qwen3 is within 0.4 points of their `d0` and `dfull` rows and Tool-Embed within 0.6 of its `dfull` row; without it, both are 14–18 points lower. So the gate is checked in their setting, and the study's numbers are not comparable with Table 2.
  - Tool-Embed: its own stored prompt, rather than Tool-REX's generic code path (which reaches it by HF name with first-token pooling; `docs/replication.md` §3). With the instruction, this setting reproduces their Tool-Embed row, so the choice does not set the study apart from the paper.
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
    - **Fallback for what is still unusable:** a tool whose output is cut at 1024 tokens or does not parse gets its `d0` text in that view (`odtr views generate --fallback-d0`), so every view covers the whole catalog (Rule 8). The log keeps the failure, so each fallback is traceable; the count per view is reported in `docs/data_audit.md` and the paper. An endpoint error is never a fallback: it is called again with `--retry-failed`. Exception (2026-12-10): a context-length overflow is not retryable, so it falls back to d0 too (5 tools, webtools_music_tool_7/8/12/22/31).
    - **One setting per log:** generation refuses to resume a log written with another `max_tokens` or another prompt (`LogMismatchError`), so the full-catalog run starts a fresh log and never reuses the pilot's 512-token entries.
    - **`dcon` prompt revised** (`prompts/gen_dcon.txt`, 2026-12-06): the not-use clause is now a separate instruction, written only when the documentation states a restriction, with generic warnings named as unwanted; an input is called required only when the documentation marks it required (two pilot errors, audit §9). The pilot `dcon` added a not-use clause to 97% of tools. The generation pilot (E-A1 Part 1) checks the new rate before the prompts are frozen.
    - **Generation pilot (E-A1 Part 1), Delta jobs 25071778 and 25071785 (2026-12-08):** 200/200 for each view at `max_tokens` 1024, no failures, nothing cut (longest output 472 tokens), no `d0` fallbacks. `dcon` not-use statements fell from 97% of texts to 5 of 200, only 1 of them unsupported by the documentation. Review in `docs/data_audit.md` §9 ("FP4 generation pilot").
    - **Generation prompts frozen (WS-A, 2026-12-09):** `prompts/gen_example_queries.txt` and `prompts/gen_dcon.txt` as they are. A filler sentence ("no restrictions are specified", 3 of 200 `dcon` texts) is reported as a known artifact rather than fixed, because a prompt change needs a fresh log and a new pilot. The full catalog is generated with these prompts.
- Why: Delta became available (DEC-1), and the same weights in full precision are closer to what FP4 will use than a 4-bit local model. It is also the model WS-C serves for the 8B selector, so the pin is shared.
- Date: 2026-11-27 (was: local Qwen3-8B on Ollama, proposed 2026-11-17); pilot run and the failure decision added 2026-11-30; FP4 full-catalog policy proposed 2026-12-06

## DEC-6: Selector whose dev failures feed the error-feedback rewrite
- Status: decided (WS-A with WS-C; proposed 2026-12-09, WS-C ran it and handed over the records 2026-12-11)
- Owner: WS-A with WS-C
- Decision:
  - **Qwen3-8B (`qwen3-8b-vllm`)**: the `dec6` block in `configs/matrix.yaml`, `d0` prompt view, dev oracle pool, the tuned selector prompt.
  - **The DEC-6 run (HO-10):** Delta job 25170453 (2026-12-10), rerun after the card cap (DEC-9 step 5) so the failures come from the frozen setup; clean commit `cda5468`. 300 records, 0 errors, 120 correct (0.400), 6 parse failures; `records.jsonl` SHA-256 `0b6bc05c…a0df2`. It replaces job 25135926, which predates the cap.
  - `odtr views errfb-guidelines` takes these records (dev only, Rule 3): at most 50 of the 180 failures, taken from each category in turn (17 code, 17 customized, 16 web), with tool texts cut like the selector's cards. Details in `docs/data_audit.md` §9.
- Why:
  - The 8B's failures say more about descriptions and less about model capacity or output format: after the DEC-9 return-type fix it has 6 parse failures on 300 dev queries, against 9 for 1.7B (E-C1 r1).
  - It still fails often enough: oracle accuracy about 0.40 on `d0` leaves about 180 failures, far more than the 50 cases the guidelines step reads.
  - It is the same model as the generator (DEC-5), so one pinned model serves both.
  - Caveat for the paper: `d_errfb` is tuned to the 8B's errors, so in the H2 (model scale) analysis a gain from `d_errfb` that is larger for 8B may partly come from that choice.
  - Balanced cases: sorted by query ID, the first 50 failures were 39 code, 11 web and 0 customized; taking categories in turn keeps the guidelines from ignoring customized and web tools.
- Date: 2026-12-09; decided, with the run and the balanced cases, 2026-12-11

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
  2. Match exactly against the candidate names. If none matches, use a case-insensitive match, but only if it is unique. Failing both, do the same two matches against the candidate names without a trailing call signature, e.g. `solve` for a candidate named `solve(x, y)`, again only if unique (added 2026-11-26: 562 catalog names carry a signature, and both Gemini and Qwen answered such tools with the bare name). **Extended 2026-12-08:** the signature may end with a return type, e.g. `describe_object(image_patch: ImagePatch, object_name: str) -> str` (525 more catalog names, nearly all craft_Vqa). In E-C1 r1 (dev, oracle pools, `d0` and `dfull`), Qwen3-8B answered 8 of these with the bare name, 6 of them the gold tool; re-parsing r1 with the extended rule cuts parse failures from 14 to 6 per 8B run (13–14 to 9 for 1.7B), raises 8B accuracy by 6 queries per run (0.383→0.403 on `d0`, 0.400→0.420 on `dfull`), and changes no answer that already parsed.
  3. Failing that, drop trailing sentence punctuation (`.,;:!`) and repeat step 2.
  4. **Shared names (added 2026-12-07, for FP4; `disambiguate`):** candidates in one pool whose names are equal ignoring case are shown on their cards as `name [1]`, `name [2]`, … in pool order, and the parser matches those shown names, so either tool can be named. A bare shared name stays a parse failure. Cards in pools without a shared name are unchanged.
     - Why: in the FP3 pilot, 29 of 57 parse failures named a name two candidates shared (21 of them on one query, `rotbench_query_150`), and 19 pilot pools (5 queries, 84 of 1,380 records) had one. In the FP4 pools, 277/3,300 dev and 557/6,600 test pools (8.4%) have one. Showing tool IDs instead was rejected: IDs name the source dataset (`toolbench_…`), which the description experiment must not show.
     - Re-parsing the pilot's outputs with this rule changes nothing (0 of 57): the outputs were written for cards without suffixes and give the bare shared name. The effect shows only in new runs (E-C1 on dev).
  5. **Card length cap (added 2026-12-10, agreed by the team; `cap_card_text`, `selection.card_max_chars` in `configs/base.yaml`):** a candidate's text longer than 6,000 characters is cut to its first 6,000 and ends with ` [...]`, for every view and every selector.
     - Why: 5 tools (`webtools_music_tool_7/8/12/22/31`) have 40,000–68,000-token documentation, more than Qwen3's 32,768-token context on its own. Without a cap, 13–14 of 600 test prompts in each BM25 cell (1–2 for Qwen3 and Tool-Embed, 2 for the oracle) would not fit and would be error records, biasing BM25 down, and Gemini (larger context) would not fail on them.
     - Characters, not tokens, so the text is the same for every selector, Gemini included. The densest catalog text is 1.87 characters per Qwen token, so a cut card is at most about 3,200 tokens and ten always fit. Checked with a Qwen tokenizer on all 18,900 dev and test prompts (pools of 2026-12-10, every view): none over the limit, the largest 19,654 tokens.
     - Cuts 145–147 of 44,453 tools per view (0.3%); the median text is 114 tokens and the 99th percentile 751.
     - Applied when the prompt is built, so view files, indexes and pools are unchanged. E-C1 r1 and the first DEC-6 run (2026-12-09/10) were run without it: 20 of their 300 dev oracle pools contain a card it cuts.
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
- Status: proposed 2026-12-13 (WS-0; the code is WS-A's, `src/odtr/agent.py`, PR #44)
- Owner: WS-0
- Decision:
  - **Two architectures, reported side by side.** The *pipeline* is the controlled study: a retriever returns 10 tools and the LLM picks one. The *agent* is a LangGraph loop in which the LLM writes its own searches over the whole catalog, may search again, and ends with `select_tool` or `no_suitable_tool` (scored incorrect: every query has a gold tool).
  - **Agent setup:** Gemini 3.5 Flash-Lite (the DEC-2 entry, the same model as the API pipeline block); search is `bm25s` with the Tool-REX settings (`retrieval.retrievers.bm25s`), k = 10, at most 3 searches; cards use the selector's card template, card cap (DEC-9 step 5) and parser.
  - **Conditions:** three (index view, prompt view) pairs: `d0`/`d0`, `dfull`/`dfull`, `dfull`/`d0` (the split case), on the 200-query `api_subset`, the same queries as the `fp4_api` block, so the two architectures are compared on identical requests. Run after the freeze (Rule 4 locks `api_subset`).
  - **Measures:** accuracy; `gold_seen` (a gold tool appeared in any search: the search reader); accuracy when gold was seen (the choosing reader); searches, model calls and tokens per request.
  - **Not frozen:** `agent.py` (its prompt and search settings) is not in `configs/FROZEN.json`. Every agent run records the prompt's SHA-256, the settings and the view hashes, so results stay traceable.
  - **Dev trial** (Samarth, 2026-12-13, 300 dev requests with the default views): accuracy 0.277, `gold_seen` 0.40, accuracy when seen 0.692, 1.42 searches and about 4,000 input tokens per request, 51 `no_suitable_tool`.
- Why:
  - The professor asked for an agentic system; the agent asks the study's question where an LLM drives the search, as in a real tool-using agent.
  - Varying the views on one agent, instead of building several agents, keeps the comparison controlled and fits the time left.
  - The dev trial shows the search is the agent's bottleneck (the gold tool appears in 40% of requests; once seen it is chosen 69% of the time), so description edits for the search reader may matter more in the agent than in the pipeline.
  - BM25 only: dense search in the loop needs query embedding on the laptop; left out for time, stated as a limitation.
- Date: 2026-12-13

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

## DEC-15: FP4 scope after the Delta queue delay
- Status: decided 2026-12-13 (team)
- Owner: team
- Decision:
  - **`d_errfb` is cut from FP4** (`TEAM.md` §3 cut order, item 2) and reported as future work. Its Delta generation chain is cancelled; the DEC-6 records and the guidelines (in Delta job 25189404's archive) are kept for the write-up.
  - FP4 has 8 views. `configs/matrix.yaml`: 33 runs per selector (21 unified, 8 oracle, 4 split), so 99 Qwen runs on 600 test queries and 33 Gemini runs on the 200-query `api_subset`.
  - The freeze hashes the 8 views (`CUT_VIEWS` in `src/odtr/manifest.py`); there is still one freeze.
  - After the freeze, three things run in parallel: the Qwen chains on Delta (8B first), the Gemini pipeline block (`fp4_api`) and the agent (DEC-11), both from a laptop.
  - **Cutoff: Tuesday 2026-12-15, morning.** The paper uses the Qwen runs finished by then. If none, the Gemini pipeline and agent results are the core and RQ2 (model size) is reported as not completed.
- Why:
  - The A40 queue made each job wait 12 to 24 hours: `d_errfb` finished 2 of about 6 jobs in two days and would have missed the deadline, holding up the freeze and every final run behind it.
  - With the other views and all their pools done (HO-8), cutting `d_errfb` lets the freeze and the laptop runs happen at once, whatever the queue does.
- Date: 2026-12-13
