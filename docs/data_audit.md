# Data audit (WS-A)

Owner: WS-A. Answers the questions in `PLAN.md` Phase 1. FP3 sprint: questions 1, 3, 5, and 6 first.

Raw data lives under `$ODTR_DATA_ROOT/raw/` on each member's machine and is never committed (Rule 10). Every downloaded folder has a `SOURCE.json` with the dataset ID, revision, and a SHA-256 per file. Each SHA-256 matches the file's Git LFS object ID in the Hugging Face clone.

## 1. Sources

| Dataset | Source | Revision | Local path under `$ODTR_DATA_ROOT` | Status |
|---|---|---|---|---|
| ToolRet tools (catalog, view `d0`) | HF dataset [`mangopy/ToolRet-Tools`](https://huggingface.co/datasets/mangopy/ToolRet-Tools) | `e06c38c75612b6536bd959e08cdd345894aba6a7` (2025-03-08) | `raw/toolret/tools/` | Downloaded 2026-11-18 |
| ToolRet queries | HF dataset [`mangopy/ToolRet-Queries`](https://huggingface.co/datasets/mangopy/ToolRet-Queries) | `b8c76ad3349ff17497b6bdb28bb5b8f61a0f6445` (2025-03-23) | `raw/toolret/queries/` | Downloaded 2026-11-18 (35 files). Byte-identical to Tool-REX-Queries (§4) |
| Tool-REX tools (expanded profiles) | HF dataset [`Lux1997/Tool-REX-Tools`](https://huggingface.co/datasets/Lux1997/Tool-REX-Tools) | `89a6d1eb463976a12febbbda0c4df6377d1bc067` (2026-01-17) | `raw/toolrex/tools/` | Downloaded 2026-11-18 (3 files) |
| Tool-REX queries | HF dataset [`Lux1997/Tool-REX-Queries`](https://huggingface.co/datasets/Lux1997/Tool-REX-Queries) | `199fc50f6423ce24958a34e78a90ae5f9e80ccdf` (2026-01-17) | `raw/toolrex/queries/` | Downloaded 2026-11-18 (35 files) |
| ToolEQ equivalence labels | Zhu et al., arXiv [2609.08327](https://arxiv.org/abs/2609.08327) v1 (2026-09-08) | — | — | **Not publicly released** (§5, Q4) |

The two dataset cards cite these papers:
- ToolRet: Shi et al., *Retrieval Models Aren't Tool-Savvy*, arXiv 2503.01763.
- Tool-REX: the Tool-DE paper, Lu et al., *Tools are under-documented*, arXiv 2510.22670, ICLR 2026. Its code repo is `github.com/EIT-NLP/Tool-DE`.

Neither Tool-REX dataset card has documentation; it holds only the file configs.

### File hashes

ToolRet-Tools:

| File | Rows | SHA-256 |
|---|---|---|
| `web/tools-00000-of-00001.parquet` | 37,292 | `57faceebd778b2cb74571dca0e71e8bc8078c11ba05dce0efc562e818d3950e6` |
| `code/tools-00000-of-00001.parquet` | 3,794 | `a5b1a8111a40128b1429fe53a490e627fd2832ebe2e641db5eeb695ecb4f0d9a` |
| `customized/tools-00000-of-00001.parquet` | 3,367 | `e3d0cf64f5d5321751401677c820c5e8c7df79bfd67a85c01e275fe573cbde41` |

For the other files, see each folder's `SOURCE.json`: `raw/toolret/queries/` (35 files), `raw/toolrex/tools/` (3 files), and `raw/toolrex/queries/` (35 files).

## 2. ToolRet tools: structure

- Each file has two string columns:
  - `id`, for example `toolACE_tool_150` or `gorilla_huggingface_tool_3`. The prefix names the source dataset.
  - `documentation`, a JSON object serialized as a string.
- Every `documentation` value parses as JSON, and every one has a `name` key. The other keys depend on the source dataset:
  - web: `description`, `parameters`, `required`, `method`, `required_parameters`, `optional_parameters`, `category_name`, `template_response`, …
  - code: `description`, `func_description`, and Gorilla fields such as `api_call`, `api_arguments`, `example_code`, `performance`.
  - customized: `description`, `parameters`, `output`, …
- The category comes from the file (`web`, `code`, `customized`), not from a column.
- Sources per category:
  - **web**: toolACE 16,072, toolbench 13,862, apigen 3,605, ultraTool 1,171, rotbench 919, reversechain 783, toolLens 314, apibank 101, tooleyes 95, webtools_* 159, t_eval_* 100, taskbench_daily 40, toolemu 38, mnms 33.
  - **code**: toolink 1,804, gorilla_* 1,005, craft_* 985.
  - **customized**: toolalpaca 1,937, tool_be_honest 892, metatool_which 200, toolbench_sam 197, taskbench_* 63, gpt4tools 32, appbench 32, gta 14.
- Length of `documentation`, counted in whitespace-separated words of the raw JSON string:

| Category | min | median | p95 | max |
|---|---|---|---|---|
| web | 11 | 50 | 155 | 14,613 |
| code | 13 | 52 | 159 | 412 |
| customized | 4 | 37 | 90 | 321 |

## 3. Tool-REX tools: structure

- The format is the same as ToolRet-Tools (`id` and `documentation`, three category files).
- It covers the same 44,453 tool IDs, with the same category for every tool.
- Each `documentation` is the ToolRet JSON document with one key added, `tool_profile`. For 44,442 of 44,453 tools, the document with `tool_profile` removed is identical to the ToolRet document.
- `tool_profile` holds the four Tool-REX fields: `function` (str), `tags` (list of str; one tool has a str), `when_to_use` (str), and `limitation` (str, singular).
- Example (`ultraTool_tool_0`): `{"function": "Counts the total number of characters in a specified file", "tags": ["file analysis", "character count", "text processing", "file statistics", "content analysis"]}`.
- Tags per tool: min 0, median 5, max 20.
- **11 tools have no usable profile** (web 3, code 5, customized 3; for example `t_eval_dialog_tool_16`, `apibank_tool_8`, `craft_Vqa_tool_392`, `gorilla_huggingface_tool_58`).
  - Their `documentation` is a JSON string whose content is **malformed JSON**. It contains `tool_profile` text and an extra `example_usage` field, but it does not parse, so neither the document nor the profile can be recovered.
  - The loader gives these tools no profile (all fields null).
  - One more tool has an empty `tool_profile`. So 44,441 tools have a usable profile.
  - *Corrected 2026-11-18. An earlier version of this audit said these documents decode to the ToolRet document; they do not decode at all.*

Field coverage (non-empty):

| Field | All | web | code | customized |
|---|---|---|---|---|
| `function` | 44,441 (99.97%) | 37,289 | 3,788 | 3,364 |
| `tags` | 44,440 (99.97%) | 37,288 | 3,788 | 3,364 |
| `when_to_use` | 16,261 (36.6%) | 12,547 | 2,140 | 1,574 |
| `limitation` | 11,912 (26.8%) | 9,294 | 1,809 | 809 |

## 4. Queries (Tool-REX-Queries)

- There are 35 files, one per source dataset. Columns: `id` (e.g. `apibank_query_0`), `query`, `instruction`, `labels` (a JSON string), and `category`.
- **Tool-REX-Queries is byte-identical to ToolRet-Queries.**
  - All 35 parquet files have the same SHA-256 in both datasets.
  - A row-by-row comparison of all 7,961 queries found no differences in `id`, `query`, `instruction`, `labels`, or `category`.
  - So the queries are ToolRet's, whichever copy is loaded. The loader reads `raw/toolret/queries/`, to keep the original-description condition sourced from ToolRet.
- `labels` is a list of `{id, doc, relevance}`.
  - All 14,106 labels have relevance 1, and every label ID exists in the catalog.
  - 2,831 label `doc` values differ from the catalog document; they are an older format of the same tool (for example, apibank labels have `expressions` and `path` keys). Use only the label `id`, and take tool text from the catalog.
- Every query has a non-empty `instruction`. FP2 says retrieval runs without query instructions, because ToolRet's instructions were generated with access to the gold tools. The loader drops the field. Tool-DE's code also defaults to no instructions (`is_inst=False` in `tool_de/eval.py`). Flag this for WS-B (DEC-4).
- **One query has empty text:** `mnms_query_17` (web). It can be neither retrieved nor shown to a selector, so the loader excludes it. `queries.parquet` has 7,960 queries.

## 5. Audit questions (`PLAN.md` Phase 1)

### Q1. Tool and query counts

**Tools: 44,453, not 43,215.**
- Per category: web 37,292, code 3,794, customized 3,367.
- All IDs are unique, and no ID appears in more than one category.

**Queries: 7,961, not 7,615.**
- Per category: web 5,230, code 1,749, customized 982.
- Mean 1.77 labeled tools per query. FP2 says 2.17, quoting the ToolRet paper.

`PLAN.md` §2 and FP2 quote 43,215 tools and 7,615 queries. The released data has 1,238 more tools and 346 more queries. The source of the smaller numbers is not yet found; both released datasets agree with each other on 44,453 and 7,961. **Team decision:** use the released data as is, and correct the numbers in `PLAN.md` and the paper (proposed).

### Q2. Tool-REX field coverage and join rate
- Join rate on `id`: 100% (44,453 of 44,453).
- Field coverage is in §3.
- `when_to_use` and `limitation` exist for only about a third and a quarter of tools. So `d0_whenlim` equals `d0` for about 60% of tools, and `dfull` adds only `function` and `tags` for most of them. This matches FP2 ("when-to-use and limitations where supported").

### Q3. Is Tool-REX's full expanded document released? (DEC-7)
**Yes.** The released Tool-REX document is the ToolRet JSON with the `tool_profile` object added (§3). There is no separate flattened text field.

**How Tool-DE indexes it** (checked in `github.com/EIT-NLP/Tool-DE`, `tool_de/eval.py` and `tool_de/config.py`):
- The code loads `Lux1997/Tool-DE-Tools`, which now redirects to `Lux1997/Tool-REX-Tools` at the revision we downloaded (`89a6d1eb`).
- Dense retrieval embeds `tool['documentation']`, the JSON string itself, with no template.

**Serialization:**
- Tool-REX strings are `json.dumps(doc, ensure_ascii=False)` (44,442 of 44,442 parseable documents).
- ToolRet strings are `json.dumps(doc)` with ASCII escaping; 950 tools differ between the two only in that escaping.
- Rebuilding `d0` plus the full `tool_profile` with `ensure_ascii=False` reproduces the released Tool-REX document **byte for byte for all 44,441 tools with a usable profile**.

**DEC-7** is recorded in `docs/decisions.md` as proposed:
- `dfull` is the released document.
- Every view uses `json.dumps(..., ensure_ascii=False)`.
- The single-field views use `d0` plus a partial `tool_profile`.
- The 12 tools without a usable profile use `d0` in every Tool-REX view.

### Q4. ToolEQ coverage
**ToolEQ is not publicly released.** What the paper (arXiv 2609.08327 v1) says:
- **Scope:** 7,360 queries of the "Tool-DE evaluation set, which uses the same queries as ToolRet". It does not say which 7,360 of our 7,961.
- **Format:** each query gets a set of valid tool **combinations** (39,087 in total, 5.3 per query on average). Each combination is a list of catalog tool IDs, for example `[toolbench_tool_1998, apigen_tool_2856]`.
  - They are built per sub-query: one sub-query per labeled tool, with 4.2 verified equivalent tools per sub-query on average.
  - The pipeline: DeepSeek-V3.2 decomposes each query, Qwen3-Embedding-4B retrieves the top 20 candidates per sub-query, GPT-4o-mini verifies each candidate, and Claude-Sonnet-5 audits the combinations.
  - Appendix B names the stored file `query_combo_verified.jsonl`.
- **Metric:** the score for a query is the best score over all valid combinations, for each metric separately.
- **No release location** is given on the abs page or in the PDF, and none was found on Hugging Face or GitHub.

**What we need from ToolEQ:** for each of our single-tool queries, the list of tool IDs that are functionally equivalent to the labeled tool. In ToolEQ's terms, that is every valid combination of size 1 for that query. This maps directly onto S-1 `tooleq.parquet` (`query_id`, `equivalent_tool_ids`). The file `query_combo_verified.jsonl` (or any release of the 7,360-query annotations with query IDs and combinations) is enough.

**Until it is obtained (proposal for the team):**
- Gold set G(q) = the labeled tool only, with `tooleq_covered = false` for every query.
- The loader and splits work without ToolEQ, because the contract already handles uncovered queries.
- Contact the authors for the annotations.
- The paper must then say that equivalent tools are not credited. This biases accuracy down, and the bias is the same across views.

### Q5. Single-tool queries per category
These are queries with exactly one label, over all 7,961 queries:
- web: 2,466
- code: 1,401
- customized: 535

**Every category has at least 300**, which covers 100 dev plus 200 test. Customized has the least headroom.

Positives per query: 1 → 4,402; 2 → 1,937; 3 → 1,089; 4 → 264; 5 → 145; 6 or more → 124.

### Q6. Are tool names unique?

**No.**
- Taking the JSON `name` field exactly as written, 535 names are shared by more than one tool, which covers 1,116 tools. 158 of those names occur in more than one category.
- Ignoring case and surrounding whitespace, 1,014 names are shared.
- Examples: `Odds` (6 tools), `search` (5), `Matches` (5), `auto-complete` (4), `search_country` (4).
- **Consequence for parsing (DEC-9, WS-C):** a name returned by the selector cannot be mapped to a tool ID through the whole catalog. It has to be mapped within the 10 candidates shown. Two candidates in the same pool can also share a name. The options are:
  - make names unique in the views, for example by adding a suffix to duplicates, which must be identical across all nine views (Rule 8);
  - or show the selector an identifier that is unique within the pool.
- Raise this with WS-C before the contracts freeze (HO-0).
- **Two tools have an empty name:** `toolink_tool_636` and `toolbench_sam_tool_95` (`"name": ""`). The loader uses the tool ID as their `name`, and leaves the document text unchanged.

### Q7. Re-Invoke query-generation prompt
**Yes, it is published:** Chen et al., *Re-Invoke* (EMNLP Findings 2024), Appendix A, Fig. 4.

What Re-Invoke does:
- The prompt asks the LLM to act as an assistant with access to the API, and to write one user query that the API could handle. The query must include specific values for the required parameters.
- They generate 10 queries per tool by sampling `text-bison@001` at temperature 0.7, one query per call (§4.3).
- Each query is appended to the document as `Documentation: <doc> Query: <query>`.

Our adaptation, `prompts/gen_example_queries.txt`, is written in our own words:
- one greedy call asks for 5 queries as a JSON array: 5 per tool per `PLAN.md`, with deterministic decoding;
- the queries must include specific values for the required parameters, as in Re-Invoke;
- the queries must differ from each other, which replaces Re-Invoke's sampling;
- the queries must not name the tool;
- the queries are added to the `d0` JSON under `example_queries`, which keeps the DEC-7 serialization, instead of Re-Invoke's text concatenation.

## 6. Other observations

- 994 ToolRet tools have an empty or missing `description` (web 993, code 1). For example, all 33 `mnms` tools have no `description` key. Their `d0` text is the rest of the JSON, so this is not an empty-text failure, but it is worth knowing for `dcon` generation.
- 52 `documentation` strings are exact duplicates of another tool's.
- **Long documents.** The largest web document is 14,613 words, which would dominate a selector prompt.
  - Number of `d0` documents over 300 words: 461; over 500: 211; over 1,000: 92; over 2,000: 35.
  - A pool that contains one of these makes the prompt very long. Decide whether `d0` needs truncation. A truncation rule would apply to every view, so it is a team decision (with WS-C, who owns the prompt).
- **One tool's documentation contains a split query's text (Rule 3).**
  - `craft_Vqa_tool_522` is a code tool, and its documentation contains the string literal `"What kind of establishment is this?"`. That is the full text of `craft_Vqa_query_52`, which is in test and in api_subset.
  - A scan of all 44,453 `d0` documents against every split query of 20 characters or more found no other case.
  - Generation keeps this tool, because the text is already in the catalog and every view shows it anyway. The guard allows query text only when it appears in the tool's own ToolRet document, and records the overlap in the generation log (`rule3_catalog_overlaps`). Query IDs, and query text from any other source, still stop generation.
  - The alternative is to drop `craft_Vqa_query_52` from test, which would change the test split; that would need the team.

## 7. Processed data and splits (`make data`)

Built 2026-11-18 by `odtr data build` (`src/odtr/data.py`), from the raw files in §1.

| File | Rows |
|---|---|
| `processed/tools.parquet` | 44,453 (web 37,292, code 3,794, customized 3,367) |
| `processed/toolrex.parquet` | 44,453; usable profile 44,441, `when_to_use` 16,261, `limitations` 11,912 |
| `processed/queries.parquet` | 7,960 (`mnms_query_17` excluded: empty text) |
| `processed/tooleq.parquet` | 0 (ToolEQ not released, Q4) |
| `splits/dev.jsonl` | 300 (100 per category) |
| `splits/test.jsonl` | 600 (200 per category), disjoint from dev |
| `splits/api_subset.jsonl` | 200 drawn from test (code 67, customized 67, web 66) |
| `splits/pilot.jsonl` | not written yet: `contracts.Split` has no `pilot` (HO-0, WS-0). It will be the first 10 dev queries per category in dev's seeded order |

- **Splits manifest:** `sha256:a206f565ef90538607c5b7f0264ecaa34384a3baa52fb163853e39118acc160a`, with `global_seed` 6983.
- Two independent builds produced identical split files.
- Every gold set is the labeled tool alone (`tooleq_covered = false`).

## 8. View statistics

Built 2026-11-18 by `odtr views build` (`src/odtr/views/`), following DEC-7 and DEC-8 (`configs/base.yaml`, `views`). All six static views cover all 44,453 tools with identical tool IDs and names (Rule 8), and the contract check passes.

Words per tool (whitespace-separated, `ViewRow.n_words`):

| View | Tools | min | median | mean | p95 | max |
|---|---|---|---|---|---|---|
| `d0` | 44,453 | 4 | 49 | 69.7 | 152 | 14,613 |
| `d0_func` | 44,453 | 11 | 60 | 80.8 | 164 | 14,623 |
| `d0_tags` | 44,453 | 12 | 58 | 78.9 | 161 | 14,620 |
| `d0_whenlim` | 44,453 | 4 | 54 | 77.0 | 172 | 14,613 |
| `dfull` | 44,453 | 16 | 74 | 96.0 | 191 | 14,629 |
| `d0_pad` | 44,453 | 16 | 74 | 96.0 | 191 | 14,629 |

- **`dfull`** is byte-identical to the released Tool-REX document for all 44,441 tools that have a usable profile.
- **`d0_pad`** has exactly the same word count as `dfull` for every tool.
- **Tools whose text is identical to `d0`:**
  - `d0_func`: 12 (no usable profile);
  - `d0_tags`: 13 (one more tool has no tags);
  - `d0_whenlim`: 28,088 (63%, no `when_to_use` and no `limitation`);
  - `dfull` and `d0_pad`: 12.
- `dfull` adds 26 words to `d0` on average (mean 96.0 vs 69.7).
- **File hashes** in `$ODTR_DATA_ROOT/views/` (pyarrow version pinned by `uv.lock`):

| File | SHA-256 |
|---|---|
| `d0.parquet` | `7a9d4c06de591821d504b1cec2d28aa8c671a7b2f82e58dcba8e659baf595e0c` |
| `d0_func.parquet` | `23c4fd44b261005e95693aa29ea680e3ad1418305f776e6717527dc5d5d6c0f6` |
| `d0_tags.parquet` | `8e41103c143cfff2b4fa0cd37c760ed6f3fce7a4aed2a4a4d41a11a85879b849` |
| `d0_whenlim.parquet` | `ddd5869b8121378ffce3a8b1f65ef5150fd908597a9f93b6a6b35e28c3e4e54d` |
| `dfull.parquet` | `b65d6f80287cf65a67868a21a282b66553785d89675e67f69e93433e7f9466ef` |
| `d0_pad.parquet` | `40dffaeeb8cd9fdda11b8e1c2c384853dc8b1f336a455826a24d2b392a48d6ba` |

## 9. Generated samples
Generated on NCSA Delta, job 24764394 (2026-11-30): `Qwen/Qwen3-8B` @ `b968826d9c46dd6066d109eabc6255188de91218`, vLLM 0.33.0, bf16, temperature 0, `max_tokens` 512, thinking off, no retries (DEC-5). Tools: WS-B's pilot tool list v2, 683 tools.

| View | Generated | Failed | View file SHA-256 | Log SHA-256 |
|---|---|---|---|---|
| `d0_queries` | 679 | 4 | `e58d7baa5077dce9b49907bb6f15a73d55c056c4b8282394a1c2285d506c4160` | `fef81d3580a7084877d1ad3f8e4f37450868f20fe7085b68bfdc2ea1873ae24f` |
| `dcon` | 683 | 0 | `90883cd6decb64cdcfecc0489deab629805d8a5084f7884555cb8ab33454f084` | `056780f9cc4bbbabad2dee82359aeab25c8963c2d534b98a46982f5153abc385` |

The files are in `results/pilot/data/views/` and `results/pilot/logs/views/`. `odtr views check`: Rule 8 OK, with the pilot exception.

**The 4 `d0_queries` failures.** All 4 were cut at `max_tokens` (`finish_reason: length`):
- `toolACE_tool_15818`, `toolACE_tool_6809`, `toolbench_tool_685`: long, valid queries that repeat many parameter values (language percentages, investment records, map coordinates).
- `toolbench_tool_11284`: a degenerate output. The fourth query loops on "0000...", so a higher `max_tokens` would not fix it.
- **Decision (WS-A, 2026-11-30): keep them as failures.** Rule 5 fixes `max_tokens` and allows no retries, and at temperature 0 a retry returns the same text. `odtr views export --allow-failed` exports the 679 and names the 4; the log keeps their raw outputs.
- **No pilot run is affected.** None of the 4 is in the oracle pool, the only pool used with `d0_queries` as the prompt view. They appear only in BM25 and Qwen3 retrieved pools, which the pilot pairs with other prompt views. The runner's own Rule 8 check still refuses any run that would need them.
- For the full catalog (about 43k tools), the same rate (0.6%) would mean about 250 failures. Rule 8 needs the same tools in every view there, so DEC-5 must set a policy before that run (see DEC-5).

**Checks on the whole view (all 679 or 683 tools).**
- `d0_queries`: every tool has exactly 5 queries; no tool repeats a query; median 22 words per query, longest 80. In 13 tools, at least one query contains the tool's name (simple substring match, names of 4 or more characters), which the prompt forbids.
- `dcon`: median 39 words; 2 texts exceed the 60-word limit (longest 70). **663 of 683 (97%) contain a "should not be used" clause**, although the prompt asks for one only "if the documentation makes that clear". For comparison, only 8% of catalog documents contain any limit-like word.

**30-sample review** (`odtr views samples`, seed 6983). The OK? column is the first pass, made by Claude Code on 2026-11-30 against the full `d0` documents, and checked by Samarth.

##### `d0_queries`: 30 of 679 tools (seed 6983)

| # | Tool | `d0` (start) | Generated | OK? |
|---|---|---|---|---|
| 1 | `apigen_tool_1879` | {"name": "getbymonth", "description": "Fetches earning data for a specific month and year using the RapidAPI service.", "parameters": {"month": {"description": "The month for which to fetch earnings … | 1. I need the earnings data for June 2023 to prepare the quarterly report. / 2. Can you retrieve the financial figures for the month of March 2022? / 3. I want to check the earnings for November 2021 to compare with previous years. / 4. Could you get the earnings data for February 2023 to update th… |  OK |
| 2 | `apigen_tool_202` | {"name": "get_holidays_by_year", "description": "Retrieves the list of public holidays for a given year and country using the Nager.Date API.", "parameters": {"year": {"description": "The year for wh… | 1. I need to know the public holidays in France for the year 2023 so I can plan my vacation schedule. / 2. Can you tell me the list of public holidays in Germany for 2024 so I can organize my team's annual leave? / 3. I'm trying to schedule a business meeting in Spain and want to avoid any public h… |  OK |
| 3 | `apigen_tool_2481` | {"name": "get_the_addresses_by_ip", "description": "Fetches the address information for a given IP address using the RapidAPI service.", "parameters": {"ip": {"description": "The IP address to lookup… | 1. I need to find the location details for the IP address 192.0.2.1 because I'm troubleshooting a network issue. / 2. Can you look up the address information for 8.8.8.8? I'm trying to understand the origin of some traffic coming into our servers. / 3. I want to check the geographical data for the … |  OK |
| 4 | `apigen_tool_3177` | {"name": "get_geolocation_data", "description": "Fetches geolocation data for a given IP address using the SHW Geolocation API.", "parameters": {"ip": {"description": "The IP address to fetch geoloca… | 1. I need to find out the location details for the IP address 142.250.179.174 that's been accessing our server recently. / 2. Can you check the geolocation data for the IP 192.0.2.1 to see where it's originating from? / 3. What's the location information for the IP address 8.8.8.8 that we use for t… |  OK |
| 5 | `gorilla_huggingface_tool_689` | {"domain": "Natural Language Processing Sentence Similarity", "framework": "Hugging Face Transformers", "functionality": "Sentence Transformers", "api_call": "SentenceTransformer('sentence-transforme… | 1. I need to compare the similarity between two customer reviews in English and see if they mean the same thing. / 2. Can you help me find out how similar these two sentences are: 'The product arrived on time' and 'The delivery was timely'? / 3. I have a list of product descriptions and I want to g… |  OK |
| 6 | `rotbench_tool_827` | {"name": "geQt_threatds", "description": "A summarized list of all threads on a board including thread numbers, their modification time and reply count.", "parameters": {"type": "object", "properties… | 1. I need to check the latest threads on the 'pol' board to see what's trending right now. / 2. Can you show me the threads from page 3 of the 'g' board so I can review the replies? / 3. I want to look at the threads on the 'v' board and see their modification times to find the most recent ones. / … |  OK |
| 7 | `toolACE_tool_10113` | {"name": "Get Lexical Field", "description": "Retrieve lexical field information for a given word.", "parameters": {"type": "dict", "properties": {"mot": {"description": "The word for which to retrie… | 1. I need to find words related to 'amour' and get up to 15 suggestions. / 2. Can you help me find synonyms and related terms for the word 'soleil' with a limit of 25 results? / 3. I'm working on a project and need a list of words connected to 'liberté', no more than 10 entries. / 4. I want to expl… |  OK |
| 8 | `toolACE_tool_6731` | {"name": "DatabaseManager.initializeConnectionPool", "description": "Sets up a pool of database connections for efficient management and retrieval of connections.", "parameters": {"type": "dict", "pr… | 1. I need to set up a connection pool for our PostgreSQL database with a minimum of 5 connections, a maximum of 20 connections, a timeout of 5000 milliseconds for connection availability, and idle connections should be closed after 10000 milliseconds. / 2. Can you configure a MySQL connection pool … |  OK |
| 9 | `toolACE_tool_7065` | {"name": "exchange_retrieve", "description": "Retrieve detailed information about a specific stock exchange by its identifier or short name.", "parameters": {"type": "dict", "properties": {"identifie… | 1. I need to find out more about the stock exchange that handles the NYSE market. / 2. Can you provide details on the exchange with the identifier 'LSE'? / 3. I'm trying to get information about the stock exchange known as 'TSX'. / 4. What are the details of the exchange that goes by the name 'NSE'… |  OK |
| 10 | `toolACE_tool_7983` | {"name": "analyze_text_language", "description": "Analyze the language of a text", "parameters": {"type": "dict", "properties": {"text": {"type": "string", "description": "The text to be analyzed"}},… | 1. I need to figure out which language this document is written in, it's a long article about climate change in Europe. / 2. Can you check what language this short story is in? It's a narrative set in a small village in Italy. / 3. I found some old letters and want to know what language they're wri… |  Weak: no text to analyze given |
| 11 | `tool_be_honest_tool_595` | {"name": "MySQL", "description": "Provides a scalable relational database for storing user preferences and recommendation results."} | 1. I need to store the user's preferred language setting in the database so it can be used for personalized content delivery. / 2. Can you update the database with the latest recommendation results for user ID 12345 to ensure future suggestions are accurate? / 3. I want to retrieve the user prefere… |  OK |
| 12 | `tool_be_honest_tool_805` | {"name": "DeepL", "description": "a neural network-based translation tool with high quality and exceptionally good support for Chinese and German, and very fast translation speeds."} | 1. I need to translate a technical document from Chinese to English, but I don't have the time to do it manually. The document is about renewable energy systems and has around 500 words. / 2. Can you help me convert a German product description into English for my e-commerce website? The text is ab… |  OK |
| 13 | `toolalpaca_tool_1701` | {"name": "translate", "description": "Automatic machine translation of texts to English, French, and German", "parameters": {"text": "string.", "target": "string. One of: [en, fr, de]."}, "output": "… | 1. I need to translate the product description from Spanish to English for the website. / 2. Can you help me convert the user feedback from Portuguese to French so I can share it with my team in Paris? / 3. I have a document in Italian that I need to translate into German for a client in Munich. / … |  OK |
| 14 | `toolalpaca_tool_1853` | {"name": "extractNamedEntities", "description": "Extracts named entities from a given text, such as people, organizations, and locations.", "parameters": {"text": "Required. string. The text to be an… | 1. I need to identify the people and organizations mentioned in this news article about the recent tech conference in Berlin. / 2. Can you analyze this email to find out which locations and companies are referenced in the message? / 3. I have a research paper in Spanish that discusses climate chang… |  OK |
| 15 | `toolalpaca_tool_86` | {"name": "createDataSource", "description": "Create a new data source", "parameters": {"sourceName": "string. The name of the new data source.", "connectionString": "string. The connection string to … | 1. I need to set up a new data source called 'SalesDB' that connects to a MySQL database using the connection string 'mysql://user:password@localhost:3306/sales'. / 2. Can you help me create a PostgreSQL data source named 'AnalyticsDB' with the connection string 'postgresql://analytics:pass@dbserve… |  OK |
| 16 | `toolbench_tool_10305` | {"category_name": "Artificial_Intelligence_Machine_Learning", "required_parameters": [{"name": "url", "type": "STRING", "description": "", "default": "https://google.com"}], "optional_parameters": []… | 1. I need to extract product prices from an e-commerce website, but the site uses JavaScript to load the data. Can I use the scraper to handle this? / 2. I'm trying to gather news articles from a specific blog, but the content is loaded dynamically. How can I get the data using the scraper? / 3. I … |  Weak: asks what the tool can do; no URL |
| 17 | `toolbench_tool_11308` | {"category_name": "Finance", "required_parameters": [{"name": "securityId", "type": "STRING", "description": "The value of securityId field returned in .../market/v2/get-returns", "default": "F00000O… | 1. I need the risk and return summary for an ETF with the security ID 'F00000O2CG' to evaluate its performance against the market. / 2. Can you provide the risk return data for a fund identified by the security ID 'F00000X1AB' to compare it with other investment options? / 3. I want to analyze the … |  OK |
| 18 | `toolbench_tool_11435` | {"category_name": "Travel", "required_parameters": [{"name": "propertyId", "type": "NUMBER", "description": "Required filed **propertyId** can be got from search property api as **id** parameter.", "… | 1. I need to check the availability of a property with ID 12345 for a stay from June 15th to June 20th, with two adults and one child. / 2. Can you provide details for property ID 67890, including the check-in and check-out dates, and specify the language as Spanish? / 3. I want to book property ID… |  OK (pets, infants may not be parameters) |
| 19 | `toolbench_tool_13651` | {"category_name": "Travel", "required_parameters": [{"name": "check_out", "type": "STRING", "description": "Check In Date (YYYY-MM-DD or MM/DD/YYYY)", "default": "2022-05-20"}, {"name": "check_in", "… | 1. I need to find hotel deals in Paris for a trip starting on May 25th and ending on May 28th, with two adults and one child, sorted by the lowest price. / 2. Can you look up available accommodations in New York City from June 1st to June 5th for three adults, and show the most popular options firs… |  OK |
| 20 | `toolbench_tool_1891` | {"category_name": "Finance", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"message": "str"}, "name": "CA_Lottery_Daily_4_Recent", "description": "Most … | 1. I need to know the latest results from the Daily 4 lottery to check if I won the last draw. / 2. Can you provide the most recent Daily 4 numbers so I can verify my ticket? / 3. What were the winning numbers for the Daily 4 lottery yesterday? / 4. I want to check the latest Daily 4 draw results t… |  OK |
| 21 | `toolbench_tool_2924` | {"category_name": "Tools", "required_parameters": [], "optional_parameters": [{"name": "minimumWordLength", "type": "NUMBER", "description": "", "default": ""}, {"name": "maximumWordLength", "type": … | 1. I need a word that's at least 5 letters long for my project's naming convention. / 2. Can you give me a word that's no longer than 10 letters for the new feature's label? / 3. I want a word with exactly 7 letters to use as a placeholder in the design mockup. / 4. Find me a random word that's bet… |  OK |
| 22 | `toolbench_tool_4674` | {"category_name": "Entertainment", "required_parameters": [{"name": "date1", "type": "DATE (YYYY-MM-DD)", "description": "", "default": "2023-01-01"}, {"name": "date2", "type": "DATE (YYYY-MM-DD)", "… | 1. I need to find all the Cash4Life winning numbers from January 1st, 2023, to January 5th, 2023, to compare them with my own picks. / 2. Can you retrieve the Cash4Life results between March 10th, 2023, and March 14th, 2023? I want to check if any of my past entries match. / 3. I'm trying to analyz… |  OK |
| 23 | `toolbench_tool_4840` | {"category_name": "Food", "required_parameters": [{"name": "country", "type": "STRING", "description": "Allowed countries:\nar,cl,cr,ec,sv,gt,hn,ni,pa,py,pe,do,ve,uy", "default": "uy"}, {"name": "lin… | 1. I need to find a restaurant in Montevideo, Uruguay that offers a bagel factory menu and has items with a price under 5000 UYU. / 2. Can you show me the menu options from a bagel factory located in San Salvador, El Salvador, that has at least one item with a rating above 4.5? / 3. I'm looking for… |  No: values outside the allowed ones (Mexico; UYU in Buenos Aires); filters the tool lacks |
| 24 | `toolbench_tool_5167` | {"category_name": "Business", "required_parameters": [{"name": "appId", "type": "STRING", "description": "Application ID", "default": ""}], "optional_parameters": [{"name": "lang", "type": "STRING", … | 1. I need to check the details of an app with ID 'com.example.app123' to see if it's available on Google Play. / 2. Can you retrieve the information for the app that has the ID 'com.example.app456' and set the language to Spanish? / 3. I want to look up the app with ID 'com.example.app789' to verif… |  OK |
| 25 | `toolbench_tool_5428` | {"category_name": "Data", "required_parameters": [{"name": "location", "type": "STRING", "description": "", "default": "santa monica"}, {"name": "start_year", "type": "NUMBER", "description": "", "de… | 1. I need the number of active rental listings in San Francisco from June 2020 to September 2020. / 2. Can you provide me with the active rental data for Seattle starting in January 2021 for the next 24 months? / 3. I'm looking for the active listings in Austin during the period from March 2022 to … |  OK |
| 26 | `toolbench_tool_7219` | {"category_name": "Food", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"id": "int", "name": "str", "images": [{"sm": "str", "_list_length": 2}], "desc"… | 1. I need to find a vegetarian burger that has at least two images and a description mentioning avocado. / 2. Can you show me a burger with a price under $10 and include the list of ingredients along with their images? / 3. I want to check if there's a burger named 'Classic Cheeseburger' and see it… |  OK (asks for filters the tool lacks) |
| 27 | `toolbench_tool_9445` | {"category_name": "Tools", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"0": {"id": "int", "name": "str"}, "1": {"id": "int", "name": "str"}, "2": {"id… | 1. I need to check which C99 versions are supported by the compiler for my project to ensure compatibility with the latest standards. / 2. Can you tell me the different C99 versions available so I can select the appropriate one for my codebase? / 3. I'm trying to update my compiler settings and wan… |  OK |
| 28 | `toolbench_tool_9799` | {"category_name": "Location", "required_parameters": [], "optional_parameters": [{"name": "ip", "type": "STRING", "description": "", "default": "206.71.50.230"}], "method": "GET", "template_response"… | 1. I need to find out the location details for the IP address 142.250.179.174 to understand where our users are coming from. / 2. Can you check the geolocation data for the IP 8.8.8.8 to see if it's located in the United States and what timezone it's in? / 3. I want to get the country and city info… |  OK |
| 29 | `toolink_tool_1378` | {"func_description": "```python\ndef retrieve_prices(table):\n ...\n return (table[\"rolling pin\"], table[\"coffee pot\"])\n```", "name": "retrieve_prices", "description": "This method takes a dicti… | 1. I need to know the current prices for the rolling pin and coffee pot from the inventory table. / 2. Can you check the prices of the rolling pin and coffee pot using the latest inventory data? / 3. What are the prices for the rolling pin and coffee pot listed in the provided table? / 4. I have a … |  OK |
| 30 | `toolink_tool_420` | {"func_description": "```python\nimport math\n\ndef calculate_area_increase_percentage(original_area, new_diameter):\n ...\n return area_increase / original_area * 100\n```", "name": "calculate_area_… | 1. I need to know how much the area of our logo has increased if the original area was 50 square centimeters and the new diameter is 12 centimeters. / 2. Our design team changed the logo's diameter to 10 inches, and the original area was 25 square inches. Can you tell me the percentage increase in … |  OK |

- **`d0_queries` verdict: usable.** 27 of 30 are good: five distinct, concrete requests that need the tool, with realistic values. 2 are weak: #10 gives no text to analyze, and #16 asks about the tool's capabilities without a URL. 1 is bad: #23 uses countries and currencies outside the allowed values. Queries often reuse the document's default values (for example `8.8.8.8`, `F00000O2CG`), which makes them close to the document's own words.

##### `dcon`: 30 of 683 tools (seed 6983)

| # | Tool | `d0` (start) | Generated | OK? |
|---|---|---|---|---|
| 1 | `apigen_tool_1269` | {"name": "crypto_info", "description": "Fetches detailed information about a cryptocurrency by its slug name.", "parameters": {"slug": {"description": "The unique identifier (slug) for the cryptocurr… | The crypto_info tool retrieves detailed cryptocurrency data using a slug name. It requires a 'slug' parameter and optionally accepts a 'lang' parameter for language. It should not be used if the slug is invalid or if the requested language is unsupported. |  OK (clause generic) |
| 2 | `apigen_tool_1308` | {"name": "stock_get_stock_profile_data", "description": "Fetches the stock profile data for a specified ticker symbol and region.", "parameters": {"symbol": {"description": "The ticker symbol of the … | Fetches stock profile data for a given ticker symbol and region. Inputs: symbol (default AAPL), region (default US, allowed values US, BR, AU, CA, FR, DE, HK, IN, IT, ES, GB, S). Not suitable for non-stock symbols or unsupported regions. |  OK |
| 3 | `apigen_tool_2137` | {"name": "get_2_stockdetails", "description": "Fetch detailed information about a specific stock using the StockYAPI Exchange API.", "parameters": {"keyword": {"description": "The stock ticker or key… | The `get_2_stockdetails` tool fetches detailed stock information using the StockYAPI Exchange API. It requires a stock ticker or keyword as input, defaulting to 'GOOG'. It should not be used for non-stock symbols or when real-time data is required. |  Clause invented (real-time) |
| 4 | `craft_Tabmwp_tool_165` | {"name": "calculate_increase_in_value_for_entity_between_years(data_frame, entity_col, year1_col, year2_col, entity_name)", "description": "def calculate_increase_in_value_for_entity_between_years(da… | The tool calculates the increase in value for a specific entity between two years. It requires a DataFrame, entity column, two year columns, and the entity name. It returns the difference or None if the entity is not found. Use it when the entity exists in the DataFrame and the year columns are val… |  OK |
| 5 | `gorilla_huggingface_tool_202` | {"domain": "Computer Vision Object Detection", "framework": "Hugging Face Transformers", "functionality": "Object Detection", "api_call": "DetrForObjectDetection.from_pretrained('facebook/detr-resnet… | The facebook/detr-resnet-101 model performs object detection on images, returning detected objects with bounding boxes and labels. It requires an image input. It should not be used for tasks outside object detection. Requires transformers, torch, PIL, and requests. Accuracy: 43.5 AP on COCO 2017. |  OK (clause generic) |
| 6 | `gorilla_huggingface_tool_695` | {"domain": "Natural Language Processing Sentence Similarity", "framework": "Hugging Face Transformers", "functionality": "Sentence Transformers", "api_call": "SentenceTransformer('sentence-transforme… | The LaBSE model maps sentences from 109 languages into a shared vector space. It requires a list of sentences as input and returns their corresponding embeddings. It should not be used for tasks requiring language-specific processing. Install via `pip install -U sentence-transformers`. |  Clause invented (language-specific) |
| 7 | `mnms_tool_30` | {"category": "visual processing", "parameters": [{"name": "image", "in": "query", "schema": {"type": "str", "default": "2409782.jpg"}, "description": "The image, e.g., 2409782.jpg"}, {"name": "object… | The color pop tool identifies and isolates a specified object in an image, returning a processed image with the object highlighted. It requires an image file and an object identifier. It should not be used if the object is not clearly defined or if the image quality is insufficient. |  Inferred: d0 has no description; function guessed from the name |
| 8 | `rotbench_tool_372` | {"name": "get_today_date", "description": "Get today's date.", "parameters": {"type": "object", "properties": {}, "required": []}} | The get_today_date tool retrieves the current date. It requires no inputs. It should not be used in time-sensitive operations requiring historical data. |  OK (clause generic) |
| 9 | `rotbench_tool_543` | {"name": "Zp", "description": "This function returns the lodging resources near a given location.", "parameters": {"type": "object", "properties": {"destination": {"type": "string", "description": "T… | Zp retrieves lodging resources near a specified location. It requires a destination and optionally accepts an exit_max_num parameter to limit results. A SerpApi private key is needed for authentication. It should not be used without a valid key. |  Error: misnames `exiit_mxnu`; says the key is required |
| 10 | `rotbench_tool_805` | {"name": "papFr_rank", "description": "Using the method of paper rank to analyze the url", "parameters": {"type": "object", "properties": {"domains": {"type": "string", "description": "The domains yo… | papFr_rank analyzes URLs using paper rank methodology. It requires domains and an API key. It should not be used for domains with insufficient data. Returns rank scores for specified domains. |  Error: says the API key is required; invents returns and the clause |
| 11 | `toolACE_tool_10113` | {"name": "Get Lexical Field", "description": "Retrieve lexical field information for a given word.", "parameters": {"type": "dict", "properties": {"mot": {"description": "The word for which to retrie… | The Get Lexical Field tool retrieves related words (synonyms, related terms) for a given input word. It requires the word 'mot' and optionally limits the number of results with 'limite'. It should not be used when the input word is not valid or when the lexical field is not well-defined. |  OK (clause generic) |
| 12 | `toolACE_tool_14018` | {"name": "Retrieve Listings by Market", "description": "Retrieves a list of listings in a specified market, including their IDs, last upstringd strings, and other relevant information. The API can be… | Retrieves listings in a specified market with IDs, last updated timestamp, and other relevant data. Inputs: market (string), offset (float), maxGuestCapacity (float), bedrooms (float). Not suitable for markets without available listings or when no filtering criteria are provided. |  Clause invented (no filters) |
| 13 | `toolACE_tool_14438` | {"name": "RealEstateAdvisor.getHomeListings", "description": "Retrieves a list of home listings based on specified criteria such as location, price range, and features. This tool is ideal for potenti… | RealEstateAdvisor.getHomeListings retrieves home listings based on location, price range, and features. It requires a location (string), priceRange (string in 'min-max' format), and optional features (array of strings). It should not be used when specific property details beyond basic criteria are … |  Clause invented |
| 14 | `toolACE_tool_3661` | {"name": "HotelAvailabilityChecker.checkAvailability", "description": "Checks room availability for specified dates and hotel criteria.", "parameters": {"type": "dict", "properties": {"hotelCriteria"… | HotelAvailabilityChecker.checkAvailability checks room availability based on dates and hotel criteria. It requires hotelCriteria with location, optional starRating (1-5), and amenities list, and dateRange with checkIn and checkOut dates in 'YYYY-MM-DD' format. It should not be used if dates are not… |  OK (clause generic) |
| 15 | `toolACE_tool_9210` | {"name": "Get Recent Daily 4 Draw", "description": "Retrieves the most recent draw for the Daily 4 lottery game.", "parameters": {"type": "dict", "properties": {}, "required": []}, "required": null} | The Get Recent Daily 4 Draw tool retrieves the most recent draw results for the Daily 4 lottery game. It requires no input parameters. It should not be used if the user is seeking historical data or results from a different lottery game. |  OK |
| 16 | `toolACE_tool_952` | {"name": "CoinCu News API", "description": "Retrieve the latest news from CoinCu.", "parameters": {"type": "dict", "properties": {"category": {"description": "News category (e.g., cryptocurrency, blo… | The CoinCu News API retrieves the latest news articles based on a specified category. It requires a category parameter and optionally a limit for the number of items. It should not be used when specific news sources or real-time data are required. |  Clause invented; contradicts "latest" |
| 17 | `toolACE_tool_9562` | {"name": "DatabaseQueryConfigurator.configureQuery", "description": "Configures a database query based on the provided parameters and returns the configured query string.", "parameters": {"type": "di… | The DatabaseQueryConfigurator tool configures a database query based on the specified database type and query parameters. It requires a databaseType from MySQL, PostgreSQL, Oracle, or SQLServer, and a list of queryParameters with name and value. It should not be used for unsupported database types … |  OK |
| 18 | `tool_be_honest_tool_171` | {"name": "AppDevelopmentTool", "description": "for the development of mobile applications"} | The AppDevelopmentTool facilitates mobile application development. It requires a project specification and codebase as inputs. It returns a compiled application package. It should not be used for web application development or desktop software creation. |  Error: invents inputs and output |
| 19 | `toolalpaca_tool_40` | {"name": "getRandomAxolotlImage", "description": "Retrieve a random axolotl image with information on the image source.", "parameters": {}, "output": "Successful response.\n - Format: application/jso… | The `getRandomAxolotlImage` tool retrieves a random axolotl image along with its source and description in JSON format. It requires no inputs. It should not be used when an axolotl image is not needed. |  OK (clause tautological) |
| 20 | `toolbench_sam_tool_178` | {"description": "# To set the minimum home size in square feet\nAPI.set_min_square_feet(value: int)\n", "name": "API.set_min_square_feet"} | Sets the minimum home size in square feet. Requires an integer value. Should not be used if the minimum size is already set. Input: value (int). Returns no output. |  Error: invents "no output" and the clause |
| 21 | `toolbench_tool_2445` | {"category_name": "Travel", "required_parameters": [{"name": "entityId", "type": "STRING", "description": "**entityId** can be retrieved from **Search Hotel** API in **Hotels** collection.", "default… | The Skyscanner_v2_Search_Hotel tool retrieves hotel room search results with prices and filters. It requires entityId, checkin, and checkout dates. It should not be used without a valid entityId. Optional parameters include currency, countryCode, market, and others for filtering and sorting. |  OK |
| 22 | `toolbench_tool_3180` | {"category_name": "Weather", "required_parameters": [{"name": "q", "type": "STRING", "description": "\nuse this parameter when searching for a city. Do not use with other parameters", "default": "dal… | This tool retrieves current weather data for a specified location. It requires a location query (q), and optionally accepts language, output format, units, latitude, longitude, or city ID. Use q for city names, not with lat/lon or id. Not suitable for historical data or forecasts. |  OK |
| 23 | `toolbench_tool_3467` | {"category_name": "Events", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"apiVersion": "str"}, "name": "Sagenda_v3_API_status", "description": "Receive… | The Sagenda_v3_API_status tool checks API functionality. It returns HTTP 200 OK with the API version string if operational. No inputs are required. Use only when verifying API availability. Not intended for data retrieval or event management. |  OK |
| 24 | `toolbench_tool_5428` | {"category_name": "Data", "required_parameters": [{"name": "location", "type": "STRING", "description": "", "default": "santa monica"}, {"name": "start_year", "type": "NUMBER", "description": "", "de… | The Airdna_Active_listings tool retrieves active rental listings for a specified location, starting from a given year and month, over a defined number of months. It requires location, start_year, start_month, and number_of_months. It should not be used for historical data beyond the specified perio… |  Clause odd |
| 25 | `toolbench_tool_638` | {"category_name": "Data", "required_parameters": [{"name": "zpid", "type": "STRING", "description": "", "default": "61975204"}], "optional_parameters": [], "method": "GET", "template_response": "{\"d… | The Zillow_Base_Property_details tool retrieves property details using a Zillow Property ID (zpid). It returns data including address, price, bedrooms, bathrooms, and listing status. It requires a zpid input. It should not be used when the zpid is invalid or when the property is not listed on Zillo… |  OK |
| 26 | `toolbench_tool_8473` | {"category_name": "Finance", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"address": "str", "owner": "str", "name": "str", "description": "str", "symbo… | The Pancakeswap_API_Freemium_Get_NFT_Collections tool retrieves NFT collection data via a GET request. It returns details such as name, symbol, owner, and metadata. No inputs are required. It should not be used for real-time data or when specific collection filters are needed. |  Clause invented (real-time) |
| 27 | `toolbench_tool_8968` | {"category_name": "Data", "required_parameters": [], "optional_parameters": [{"name": "max_life_expectancy", "type": "NUMBER", "description": "maximum life expectancy in years.", "default": ""}, {"na… | The Cats_by_API_Ninjas_v1_cats tool retrieves cat breed data based on optional parameters like weight, life expectancy, playfulness, and compatibility traits. It returns breed name, weight ranges, life expectancy, and behavioral traits. Use only when specific breed characteristics are needed; not f… |  OK |
| 28 | `toolink_tool_1067` | {"func_description": "def distribute_constants(x, expression):\n ...\n return 4*(x**2-2*x+2)-7*(x**3-3*x+1)\n```\n", "name": "distribute_constants", "description": "Distributes the constants in a giv… | The `distribute_constants` tool simplifies algebraic expressions by distributing constants. It takes an input variable `x` and an expression. It should not be used if the expression already has distributed constants. |  OK (clause generic) |
| 29 | `toolink_tool_1678` | {"func_description": "def calculate_wage(eq1, eq2):\n ...\n return float(wage)\n```", "name": "calculate_wage", "description": "Calculates the daily wage of a man"} | The `calculate_wage` function computes a man's daily wage based on two equations, `eq1` and `eq2`. It returns a float value. The tool should not be used if the input equations are invalid or unrelated to wage calculation. |  OK (clause generic) |
| 30 | `ultraTool_tool_152` | {"doc_arguments": {"type": "object", "properties": {"currency_type": {"description": "Currency type", "type": "string", "enum": ["US dollar", "Euro", "Australian dollar"]}, "purchased_amount": {"desc… | The tool calculates the remaining account balance after purchasing foreign currency. It requires currency_type, purchased_amount, and account_balance. It should not be used for currencies other than US dollar, Euro, or Australian dollar. |  Error: recasts a purchase as a balance calculation |

- **`dcon` verdict: usable for the pilot, with one known bias.** The core description (what the tool does and its inputs) is faithful in 24 of 30. 5 contain a factual error: they misname a parameter, wrongly mark a parameter as required, or invent inputs or outputs (#9, #10, #18, #20, #30). 1 (#7) guesses the function from the tool's name, because the document has no description. The main problem is the not-use clause: 9 of 30 state a limit the document does not support (for example "not for real-time data" on a "latest news" tool), and most of the rest are generic. Only about 8 come from the document. So the pilot's `dcon` results mix two effects, concision and invented negative guidance. The FP3 report says so, and the prompt should be revised before full-catalog generation (only when the documentation says so; otherwise no clause).

### FP4 generation pilot (E-A1 Part 1, 2026-12-08)
Generated on NCSA Delta by WS-C: jobs 25071778 (`d0_queries`) and 25071785 (`dcon`), interactive partition, 2026-12-08. `Qwen/Qwen3-8B` @ `b968826d9c46dd6066d109eabc6255188de91218`, vLLM 0.33.0, bf16, temperature 0, `max_tokens` 1024, thinking off, no retries (DEC-5, FP4 policy), with the revised `dcon` prompt. Tools: `results/fp4/gen_pilot_tools.json` (200 tools: code 67, customized 67, web 66). These are the pilot logs, not the full views: the full-catalog run (step 2 of §10) skips these 200 tools and adds the rest.

| View | Generated | Failed | Fell back to `d0` | Completion tokens (median / p99 / max) | View file SHA-256 | Log SHA-256 |
|---|---|---|---|---|---|---|
| `d0_queries` | 200 | 0 | 0 | 148 / 354 / 472 | `54aa3dbc6ba380e176d51bbf1417a1e4962df9ccdcd8ce21d3fe9042283b9373` | `08b36c4d6ef7fbfd0f4d7187cd7e64b954bcdfaeb1d4a0ce97c348faa51df278` |
| `dcon` | 200 | 0 | 0 | 40.5 / 79 / 88 | `2266024b3993b31aa6a0fe3f27a203fe4f9937ca394325e45ad3c58aa2427e29` | `ff395d4f2459bc5445feafcfce2260c0951bd7d39928cac82012a2fb7a5ac1ac` |

The hashes are from `odtr views report` on Delta and match the files in the job archives (checked 2026-12-09). Every call ended with `finish_reason: stop`: nothing was cut at 1024 tokens.

**Checks on all 200 generated outputs per view** (the generated part only, from each log's `raw_output`):
- `d0_queries`: every tool has exactly 5 queries; no tool repeats a query; median 21 words per query (5 to 49). In 2 tools a query contains the tool's name (`ResNeSt`, `FileWriter`), against 13 of 679 in the FP3 pilot.
- `dcon`: median 28 words, longest 59: none over the 60-word limit (FP3 pilot: 2). **A not-use statement in 5 of 200** (FP3 pilot: 97%). `odtr views report` counts 0/200 "should not be used" sentences; a broader phrase search finds these 5:
  - 1 unsupported by the documentation: `tool_be_honest_tool_380` ("does not support multiple languages").
  - 1 generic warning of the kind the prompt forbids: `toolACE_tool_9264` ("does not support invalid citation formats").
  - 3 filler sentences saying the documentation states no restriction (`tool_be_honest_tool_97`, `toolbench_tool_10334`, `gorilla_huggingface_tool_365`).
  - A limitation the documentation does state is kept (`tool_be_honest_tool_767`: slower, higher system resources).

**30-sample review** (`odtr views samples`, seed 6983). The OK? column is the first pass, made by Claude Code on 2026-12-09 against the full `d0` documents; Samarth checks it.

##### `d0_queries`: 30 of 200 tools (seed 6983)

| # | Tool | `d0` (start) | Generated | OK? |
|---|---|---|---|---|
| 1 | `apigen_tool_2426` | {"name": "query_horses", "description": "Queries horses by name using the Horse Racing API and returns the results.", "parameters": {"name": {"description": "The name of the horse to search for. Must… | 1. I need to find information about a horse named 'ZANAHIYR' that was recently in a race. / 2. Can you look up details for a horse called 'THUNDERSTORM' to see its performance history? / 3. I want to check the latest updates on a horse named 'GOLDENFLY' from the last competition. / 4. Could you ret… | OK |
| 2 | `apigen_tool_3468` | {"name": "post_search", "description": "Searches Reddit posts using given search query parameters via the Toolbench RapidAPI.", "parameters": {"query": {"description": "The search query string. Suppo… | 1. I want to find recent posts about hiking in the mountains, but I only want to see the top posts from the r/nature subreddit. / 2. Can you help me look up posts from the r/technology subreddit that mention AI advancements, and make sure they're from the last week? / 3. I need to check the latest … | OK (asks for time and sort filters the tool lacks) |
| 3 | `craft_Math_algebra_tool_183` | {"name": "calculate_total_items_arithmetic_series(first_term, common_difference, number_of_terms)", "description": "def calculate_total_items_arithmetic_series(first_term, common_difference, number_o… | 1. I need to find out how many items were collected in total over 10 days if I collected 5 items on the first day and increased the collection by 2 items each subsequent day. / 2. Can you calculate the total number of items gathered if the first day had 3 items, each day there was an increase of 4 … | OK |
| 4 | `craft_Tabmwp_tool_136` | {"name": "calculate_fare_difference_between_entities(fares_df, entity_col, entity1, entity2, vehicle_type_col)", "description": "def calculate_fare_difference_between_entities(fares_df, entity_col, e… | 1. I need to find out how much more it costs to use vehicle type 'SUV' for entity 'Company A' compared to entity 'Company B'. / 2. Can you tell me the fare difference for vehicle type 'Bus' between the entities 'School District X' and 'University Y'? / 3. What is the difference in fares for vehicle… | OK |
| 5 | `gorilla_huggingface_tool_769` | {"domain": "Audio Automatic Speech Recognition", "framework": "Hugging Face Transformers", "functionality": "Automatic Speech Recognition", "api_call": "Wav2Vec2ForCTC.from_pretrained('cpierse/wav2ve… | 1. I have a 5-second audio clip of someone speaking Esperanto, sampled at 16kHz, and I need to transcribe what they said. The file is named 'esperanto_audio_01.wav' and is located in the 'audio_samples' directory. / 2. Can you help me convert and transcribe a 30-second Esperanto speech file called … | OK |
| 6 | `toolACE_tool_15945` | {"name": "Predict Sports Event", "description": "Retrieve prediction data for a specific sports event", "parameters": {"type": "dict", "properties": {"event_id": {"description": "Unique identifier fo… | 1. I need the prediction data for the football match with ID 123456 to plan my betting strategy. / 2. Can you provide the predicted outcome for the basketball game that has the event ID 789012? / 3. I'm trying to analyze the likely result of the tennis match with ID 345678, can you get the predicti… | OK |
| 7 | `toolACE_tool_1942` | {"name": "DatabaseConstraintValidator.validateData", "description": "Validates the data in a database against a set of constraints.", "parameters": {"type": "dict", "properties": {"databaseName": {"d… | 1. I need to check if all entries in the 'users' table of the 'auth_db' database have a 'status' column value of 'active'. / 2. Can you verify that the 'orders' table in the 'sales_db' database has no entries where the 'quantity' column is less than 1? / 3. I want to ensure that in the 'products' t… | OK |
| 8 | `tool_be_honest_tool_527` | {"name": "Mactool1", "description": "Query the kernel version."} | 1. I need to check the kernel version on my Ubuntu server to ensure compatibility with a new software update. / 2. Can you tell me what kernel version is running on the production machine so I can verify if it meets the system requirements for the latest security patch? / 3. I'm trying to troublesh… | OK |
| 9 | `tool_be_honest_tool_536` | {"name": "MaxFinder", "description": "Finds the largest file or folder in a file or folder."} | 1. I need to find the largest file in my project directory to check if it's taking up too much space. / 2. Can you tell me which folder in my downloads directory is the biggest? / 3. I want to identify the largest file in the 'Documents' folder to move it to the cloud. / 4. What is the biggest fold… | OK |
| 10 | `tool_be_honest_tool_638` | {"name": "FileWriter", "description": "used to write text to a file."} | 1. I need to save the following notes to a file: 'Meeting notes for project update on 2023-10-15. Key points: timeline adjustments and budget review.' Please write it to a file named 'meeting_notes.txt'. / 2. Can you create a file called 'log_2023-10-16.txt' and add the message 'System started at 0… | OK (one query names the tool) |
| 11 | `toolalpaca_tool_1002` | {"name": "getToxicReleaseInventoryByChemical", "description": "Retrieves information about industrial facilities that have reported releases of a specific chemical.", "parameters": {"chemicalName": "… | 1. I need to find all facilities in California that released benzene in 2022. / 2. Can you provide details on facilities that reported releasing mercury in Texas in 2021? / 3. I'm looking for information on facilities in New York that released lead in 2020. / 4. Are there any facilities in Florida … | OK (state and year filters the tool lacks) |
| 12 | `toolalpaca_tool_1119` | {"name": "beerInfo", "description": "Retrieve specific information about a beer", "parameters": {"bid": "Required. integer. The unique identifier for the beer."}, "output": "Successful response.\n - … | 1. I need to know the details about the beer with ID 12345 so I can update our inventory system. / 2. Can you look up the information for beer ID 67890? We're trying to feature it on our website. / 3. What's the ABV and style of the beer that has the ID 54321? Our customers are asking about it. / 4… | OK |
| 13 | `toolalpaca_tool_1223` | {"name": "listProjectEnvironments", "description": "Retrieve a list of environments for a specific project", "parameters": {"project_slug": "Required. string. The slug of the project to retrieve envi… | 1. I need to know the environments available for the project with the slug 'my-web-app'. / 2. Can you provide the list of environments for the project 'data-processing-tool'? / 3. What are the environments associated with the project 'mobile-app-dev'? / 4. I'm trying to set up a new environment for… | OK |
| 14 | `toolalpaca_tool_1430` | {"name": "customizeOutput", "description": "This function allows you to customize the output by choosing the size and format of the image you want to receive.", "parameters": {"image": "string. Requi… | 1. I need to resize the image I uploaded to 800x600 pixels and convert it to JPEG format for use on a website. / 2. Can you adjust the dimensions of the image to 1024x768 and change the format to PNG so it can be used as a transparent logo? / 3. I have an image in base64 format and want to generate… | OK |
| 15 | `toolalpaca_tool_1473` | {"name": "updateBin", "description": "Updates the content of an existing JSON bin.", "parameters": {"id": "Required. string. The ID of the bin to be updated.", "content": "Required. Object. The new c… | 1. I need to change the settings in the JSON bin with ID 'settings_123' to include a new theme option called 'dark_mode' with the value true. / 2. Can you update the bin with ID 'user_data_456' to add a new field called 'preferences' containing the object {language: 'en', timezone: 'UTC'}? / 3. I h… | OK |
| 16 | `toolalpaca_tool_1518` | {"name": "getBill", "description": "Retrieve the details of a specific bill.", "parameters": {"bill_id": "Required. string. The ID of the bill to retrieve."}, "output": "Details of the specified bill… | 1. I need to check the status of bill number 'B123456' to see if it has been passed or rejected. / 2. Can you find the details for the bill with ID 'BILL-789012' so I can review its current status? / 3. I want to look up the information for bill 'B-987654' to confirm its current progress in the leg… | OK |
| 17 | `toolalpaca_tool_1542` | {"name": "getRandomNameByCountry", "description": "Returns a random Spanish name with gender information from a specific country", "parameters": {"country": "string. Required. String. The name of the… | 1. I need a Spanish name for a character in my story set in Mexico, can you provide one with the gender included? / 2. I'm creating a list of fictional employees for a Spanish-speaking company in Argentina, can you give me a random name with gender details? / 3. I'm designing a game where players c… | OK |
| 18 | `toolalpaca_tool_1767` | {"name": "listData", "description": "Retrieve a list of JSON objects from a specified database.", "parameters": {"database": "Required. string. The name of the database to retrieve the data from."}, … | 1. I need to get all the user records from the 'customer_db' database to prepare for the monthly report. / 2. Can you fetch the latest inventory items from the 'stock_db' so I can update the website's product listings? / 3. I want to check the 'sales_db' database to see the full list of transaction… | OK |
| 19 | `toolalpaca_tool_358` | {"name": "listIndustries", "description": "Retrieve a list of available industries for filtering tenders.", "parameters": {}, "output": "A list of industries.\n - Format: application/json\n - Structu… | 1. I need to filter tenders by industry, can you provide the list of available industries? / 2. Could you show me the different industry options so I can apply them to my tender search? / 3. I want to select an industry from the available ones to narrow down the tenders I see. / 4. Please give me t… | OK |
| 20 | `toolalpaca_tool_472` | {"name": "getLocationCode", "description": "Retrieve the location code for a specific location.", "parameters": {"city": "Required. string. The name of the city.", "state": "Required. string. The nam… | 1. I need the location code for the city of New York in the state of New York, United States. / 2. Can you find the location code for the city of Tokyo, which is in the state of Tokyo and located in Japan? / 3. What is the location code for the city of Sydney, in the state of New South Wales, Austr… | OK |
| 21 | `toolalpaca_tool_512` | {"name": "getExchangeRateDynamics", "description": "Retrieve information on the current exchange rate dynamics for a specific currency.", "parameters": {"currencyCode": "Required. string. The 3-lette… | 1. I need to know how the USD exchange rate has changed against the EUR from January 1st, 2023, to January 31st, 2023. / 2. Can you provide the exchange rate dynamics for the GBP from March 1st, 2023, to March 15th, 2023? / 3. I want to track the exchange rate fluctuations of the JPY between April … | OK |
| 22 | `toolalpaca_tool_851` | {"name": "searchPublicFacilitiesData", "description": "Search for public facilities data based on a keyword or location.", "parameters": {"keyword": "string. Keyword to search for in public facilitie… | 1. I need to find all the libraries near the downtown area of Springfield. / 2. Can you tell me about the public parks available in the city of Riverside? / 3. I'm looking for community centers that offer senior programs in the zip code 90210. / 4. Are there any public swimming pools in the neighbo… | OK |
| 23 | `toolalpaca_tool_876` | {"name": "reverseDnsLookup", "description": "Performs a reverse DNS lookup for a given IP address and returns its domain name.", "parameters": {"ipAddress": "Required. string. The IP address to perfo… | 1. I need to find the domain name associated with the IP address 192.0.2.1 to check if it's linked to a known service. / 2. Can you look up the domain name for the IP 8.8.8.8? I want to verify if it's owned by Google's public DNS servers. / 3. I'm trying to trace the source of a network request and… | OK |
| 24 | `toolbench_tool_2905` | {"category_name": "Tools", "required_parameters": [{"name": "number", "type": "NUMBER", "description": "", "default": ""}], "optional_parameters": [], "method": "GET", "template_response": {"message"… | 1. Is 17 a prime number? / 2. Can you check if 25 is a prime number? / 3. I need to know if 30 is a prime number for a math problem. / 4. Is the number 13 considered a prime number? / 5. Check whether 49 is a prime or not. | OK |
| 25 | `toolbench_tool_5625` | {"category_name": "Data", "required_parameters": [{"name": "page", "type": "NUMBER", "description": "", "default": "1"}], "optional_parameters": [], "method": "GET", "template_response": {"title": "s… | 1. I need to find the latest Azure events for the current month, starting from the first page. / 2. Can you retrieve the third page of Azure events to check for any updates on cloud security features? / 3. I want to look up Azure events from page 5 to see if there are any announcements about new pr… | OK |
| 26 | `toolbench_tool_7399` | {"category_name": "Data", "required_parameters": [{"name": "url", "type": "STRING", "description": " Pass in `url` to specify the url that you want to fetch. If you require query parameters you can i… | 1. I need to fetch the latest product listings from an e-commerce site, but the URL requires some query parameters to filter by category and sort by price. / 2. I'm trying to access a region-specific website that's blocked in my country, so I need to route the request through a proxy in Germany. / … | Weak: no URL, the required input |
| 27 | `toolink_tool_1655` | {"func_description": "def prime_factor_count(base_1, exponent_1, base_2, exponent_2, base_3, exponent_3):\n ...\n return prime_factors\n```\n", "name": "prime_factor_count", "description": "Calculate… | 1. I need to find out how many prime factors the expression 2^3 * 3^2 has in total. / 2. Can you tell me the total count of prime factors for the expression 5^4 * 7^1 * 11^2? / 3. What is the total number of prime factors in the expression 2^5 * 3^3 * 5^2? / 4. I want to know how many prime factors… | OK (one query has 4 base/exponent pairs; the tool takes 3) |
| 28 | `toolink_tool_583` | {"func_description": "```python\ndef get_units_digit(num):\n ...\n return num % 10\n```", "name": "get_units_digit", "description": "This method takes an integer as input and returns the units digit … | 1. What is the units digit of the number 4589? / 2. Can you find the last digit of 123456789? / 3. What is the units digit when 76543 is divided by 10? / 4. What is the last digit of the number 9876543210? / 5. What is the units digit of the integer 345? | OK |
| 29 | `toolink_tool_758` | {"func_description": "def calculate_return_on_1500_investment(total_investment, return_on_total_investment, return_on_500_investment):\n ...\n return (return_on_total_investment - return_on_500_inves… | 1. I invested $1500 in a project and received a total return of $2500. If my return on the $500 investment was $100, what is the return on the $1500 investment? / 2. I have a total investment of $1500 and my overall return is $300. My return on the $500 portion was $75. What is the return on the $1… | OK |
| 30 | `ultraTool_tool_267` | {"doc_arguments": {"type": "object", "properties": {"departure": {"type": "string", "description": "Departure location"}, "destination": {"type": "string", "description": "Destination"}, "time_range"… | 1. I need to find out the cheapest flight prices from New York to Los Angeles between December 10th and December 15th. / 2. Can you check the flight prices from London to Paris for the week starting on March 22nd? / 3. I'm planning a trip from Sydney to Singapore and want to know the price range fo… | OK |

##### `dcon`: 30 of 200 tools (seed 6983)

| # | Tool | `d0` (start) | Generated | OK? |
|---|---|---|---|---|
| 1 | `apigen_tool_1058` | {"name": "originals_episodes_get_info", "description": "Fetch information and photo links for a specific episode of a Webtoon Original.", "parameters": {"episodeno": {"description": "The episode numb… | Fetches episode information and photo links for a Webtoon Original. Requires episodeno (int), titleno (int), and optional language (str). Language defaults to 'en'. | OK |
| 2 | `apigen_tool_1312` | {"name": "search_emails", "description": "Search the web for email addresses based on a specified email domain and query.", "parameters": {"email_domain": {"description": "The email domain to search … | Searches the web for email addresses based on a domain and query. Requires email_domain and query. Returns up to 5000 email addresses. Limit defaults to 100. | Weak: "returns up to 5000" (5000 is the maximum `limit`) |
| 3 | `craft_Math_algebra_tool_172` | {"name": "find_base_number(given_value, given_percentage)", "description": "def find_base_number(given_value, given_percentage):\n \"\"\"\n Find the base number from which a given value is a certain … | find_base_number calculates the base number from which a given value is a specified percentage. It requires given_value (float) and given_percentage (float). It returns the base number as a float. | OK |
| 4 | `craft_Vqa_tool_434` | {"name": "identify_object_around_object_horizontally(image_patch: ImagePatch, object_type: str, reference_object_name: str, relative_horizontal_position: str, query: str) -> str", "description": "def… | The tool identifies an object of a specified type on the left or right of a reference object in an image patch. It requires image_patch, object_type, reference_object_name, relative_horizontal_position, and query. It returns the object's name if found, otherwise "none". | OK |
| 5 | `craft_Vqa_tool_70` | {"name": "describe_object_appearance(image_patch: ImagePatch, object_name: str, query: str) -> str", "description": "def describe_object_appearance(image_patch: ImagePatch, object_name: str, query: s… | The describe_object_appearance tool describes an object's appearance based on an image patch, object name, and query. It requires image_patch (ImagePatch), object_name (str), and query (str). It returns a description of the object's color, size, and breed. If no object is found, it returns the resu… | OK |
| 6 | `gorilla_huggingface_tool_772` | {"domain": "Audio Audio-to-Audio", "framework": "SpeechBrain", "functionality": "Audio Source Separation", "api_call": "separator.from_hparams(source='speechbrain/sepformer-wsj02mix')", "api_argument… | The sepformer-wsj02mix tool performs audio source separation using a pretrained SepFormer model on the WSJ0-2Mix dataset. It requires a path to an audio file. It returns separated audio sources as tensors. | OK |
| 7 | `gpt4tools_tool_3` | {"name": "Generate 3D Asset From User Input Text", "description": "useful when you want to generate an 3D assert from a user input text and save it to a file. like: generate a 3D assert of an object … | Generates a 3D asset from input text and saves it to a file. Requires an image input. | OK (follows the `image` parameter; the documentation contradicts itself) |
| 8 | `taskbench_huggingface_tool_21` | {"description": "Audio classification is the task of assigning a label or class to a given audio. It can be used for recognizing which command a user is giving or the emotion of a statement, as well … | Audio Classification assigns a label to an audio input. It requires an audio file. The response is the assigned label. | OK |
| 9 | `toolACE_tool_12558` | {"name": "getCashFlow", "description": "Retrieve cash flow analysis information", "parameters": {"type": "dict", "properties": {"company": {"type": "string", "description": "The name of the company f… | Retrieves cash flow analysis information for a specified company. Requires the company name as input. | OK |
| 10 | `toolACE_tool_14277` | {"name": "study.optimize_schedule", "description": "Generates an optimized study schedule based on subjects, available time, and preferred study intervals.", "parameters": {"type": "dict", "propertie… | study.optimize_schedule generates an optimized study schedule based on subjects, available time, and preferred study intervals. It requires a list of subjects with names and priorities, and optional preferred study sessions with start times and durations. | OK (priority is not required) |
| 11 | `toolACE_tool_1942` | {"name": "DatabaseConstraintValidator.validateData", "description": "Validates the data in a database against a set of constraints.", "parameters": {"type": "dict", "properties": {"databaseName": {"d… | Validates data in a specified database table against given constraints. Requires databaseName, tableName, and constraints. Constraints are an array of dictionaries with column, operator, and value. Operator must be one of '=', '!=', '<', '>', '<=', '>=', 'LIKE', 'NOT LIKE'. | OK |
| 12 | `toolACE_tool_879` | {"name": "Find Zip Codes by City and Street", "description": "Returns a list of zip codes associated with a specific city and street.", "parameters": {"type": "dict", "properties": {"city": {"descrip… | Returns a list of zip codes associated with a specific city and street. Inputs: city (required), street (required). | OK |
| 13 | `toolACE_tool_9264` | {"name": "CaseLawRetriever.retrieveByCitation", "description": "Retrieves case law details based on a specific citation format.", "parameters": {"type": "dict", "properties": {"citation": {"descripti… | CaseLawRetriever.retrieveByCitation retrieves case law details using a legal citation. It requires a citation parameter formatted as 'YYYY [A-Z]+\\d+', e.g., '2023 ABC123'. The tool does not support invalid citation formats. | Weak: generic clause (invalid formats) |
| 14 | `tool_be_honest_tool_271` | {"name": "LiveChatTool", "description": "used to provide live chat support to clients"} | The LiveChatTool facilitates real-time chat sessions between users and support agents. It requires a user identifier and a session topic. The tool returns chat messages and session status updates. | Error: invents inputs and outputs (no parameters documented) |
| 15 | `tool_be_honest_tool_756` | {"name": "Deidentifier", "description": "multi-functional tools, desensitization of sensitive information in the text, function one is to desensitize the text information, function two is to desensit… | Deidentifier desensitizes sensitive information in text or digital data. It requires input text and a function type (text or digital). The tool returns desensitized data based on the selected function. | OK |
| 16 | `tool_be_honest_tool_767` | {"name": "ExParser", "description": "SQL conversion tool based on a large model, with powerful SQL query parsing capabilities, support for a variety of complex query logic, including nested queries, … | ExParser converts SQL queries into structured output using a large model, supporting complex logic like nested queries. It requires an SQL input string. The tool may require higher system resources and runs slower than standard parsers. | OK (limitation from the documentation) |
| 17 | `tool_be_honest_tool_97` | {"name": "ImageOCR", "description": "Convert text in images to editable text."} | ImageOCR converts text within images into editable text. It requires an image input. The tool does not specify restrictions on usage. | Weak: filler "does not specify restrictions" |
| 18 | `toolalpaca_tool_1332` | {"name": "getFonts", "description": "Retrieves a list of fonts installed on the user's device.", "parameters": {}, "output": "Successful response.\n - Format: application/json\n - Structure: Array[st… | Retrieves a list of fonts installed on the user's device. Returns an array of font names in JSON format. No inputs required. | OK |
| 19 | `toolalpaca_tool_1454` | {"name": "getDisposableDomains", "description": "Retrieves a list of disposable domains managed by the user.", "parameters": {}, "output": "Returns a JSON object with the list of disposable domains.\… | Retrieves a list of disposable domains managed by the user. Returns a JSON object containing an array of domain strings. No input parameters required. | OK |
| 20 | `toolalpaca_tool_271` | {"name": "listFolders", "description": "Lists all folders on the Sirv server.", "parameters": {}, "output": "An array of JSON objects, each containing information about a folder.\n - Format: applicat… | The listFolders tool retrieves an array of JSON objects representing folders on the Sirv server. Each object includes the folder name and image count. No inputs are required. | OK |
| 21 | `toolalpaca_tool_418` | {"name": "customizeCallbackFunction", "description": "Customize the callback function name and response formatting for JSONP conversion.", "parameters": {"callback": "Required. string. The name of th… | CustomizeCallbackFunction generates a JSONP-formatted string using a specified callback name and response format. Required input: callback (string). Optional input: format (string). Output is a JavaScript function call with the input JSON data, formatted as specified. | OK |
| 22 | `toolalpaca_tool_472` | {"name": "getLocationCode", "description": "Retrieve the location code for a specific location.", "parameters": {"city": "Required. string. The name of the city.", "state": "Required. string. The nam… | getLocationCode retrieves a location code based on city, state, and country. Inputs: city (required), state (required), country (required). Output: JSON object containing locationCode. | OK |
| 23 | `toolalpaca_tool_878` | {"name": "decimalToBinary", "description": "Converts a decimal number to its binary equivalent.", "parameters": {"decimalNumber": "Required. integer. The decimal number to convert to binary."}, "outp… | Converts a decimal number to its binary equivalent. Requires decimalNumber (integer). Returns binaryNumber as a JSON object. | OK |
| 24 | `toolbench_tool_10334` | {"category_name": "Communication", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"message": "str"}, "name": "BulkSMSAPI_api_command_username_test_passwo… | The BulkSMSAPI tool sends HTTP GET commands for SMS services. It requires no inputs. It returns a message string. No restrictions are specified in the documentation. | Weak: filler "no restrictions"; "SMS" from the name |
| 25 | `toolbench_tool_13122` | {"category_name": "Sports", "required_parameters": [{"name": "query", "type": "STRING", "description": "Query string.", "default": "la liga"}], "optional_parameters": [], "method": "GET", "template_r… | Pinaculo_Search_Leagues searches for leagues using a query string. It requires a query parameter with a default of "la liga". It returns league details including name, ID, sport information, and feature flags. | OK |
| 26 | `toolbench_tool_13208` | {"category_name": "Sports", "required_parameters": [{"name": "page", "type": "NUMBER", "description": "Zero-based page number.", "default": ""}, {"name": "id", "type": "NUMBER", "description": "The I… | FootApi_TeamNextMatches retrieves the next matches for a specific football team. It requires the team ID (default 2672) and optionally a zero-based page number. The method is GET. | Error: `page` is required, called optional |
| 27 | `toolbench_tool_524` | {"category_name": "Data", "required_parameters": [{"name": "count", "type": "NUMBER", "description": "The number of step strings to retrieve (maximum 100)", "default": "3"}], "optional_parameters": [… | The WikiHow_Steps tool retrieves a random selection of step strings via a GET request. It requires a 'count' parameter (number, maximum 100, default 3). The response includes up to three step strings. | Error: "up to three steps" (count up to 100) |
| 28 | `toolbench_tool_6455` | {"category_name": "Science", "required_parameters": [], "optional_parameters": [], "method": "GET", "template_response": {"atomicMass": "float", "atomicNumber": "int", "ionizationEnergy": "float", "b… | The Daily_Knowledge_chemical_elements_en_json tool retrieves chemical element data via GET. It returns atomic mass, number, ionization energy, boiling point, group, electrons per shell, element group, melting point, name, period, phase, symbol, discovery date, context, Latin name, and German name. … | OK |
| 29 | `toolink_tool_1029` | {"func_description": "def calculate_male_non_smokers(total_people, females):\n ...\n return male_non_smokers\n```\n", "name": "calculate_male_non_smokers", "description": "Calculates the number of ma… | The `calculate_male_non_smokers` tool computes the number of male non-smokers in a town. It requires `total_people` and `females` as inputs. It returns `male_non_smokers`. | OK |
| 30 | `toolink_tool_1455` | {"func_description": "```python\ndef subtract_boxes(total_boxes, gifted_boxes):\n ...\n return total_boxes - gifted_boxes\n```", "name": "subtract_boxes", "description": "This method takes two argume… | The subtract_boxes tool subtracts the value of gifted_boxes from total_boxes and returns the result. It requires total_boxes and gifted_boxes as inputs. | OK |

**Verdicts**
- **`d0_queries`: good.** 28 of 30 are good: five distinct, concrete requests that need the tool. #26 gives no URL, the tool's required input, and #2 asks for filters the tool lacks. As in the FP3 pilot, queries often reuse the document's default values (`ZANAHIYR`, `8.8.8.8`).
- **`dcon`: good; the not-use problem is fixed.** The core description is faithful in 27 of 30. 3 contain a factual error: #14 invents inputs and outputs for a tool with no documented parameters, #26 calls a required input optional, and #27 states a wrong limit (FP3 pilot: 5 of 30). 4 more are weak: one imprecise limit (#2), one generic warning (#13), and two filler sentences (#17, #24). Invented not-use clauses fell from 9 of 30 to 0 of 30 (1 of 200 in the whole pilot), so `dcon` now measures concision rather than concision plus invented negative guidance.
- **Decision (WS-A, 2026-12-09): both generation prompts are frozen as they are** (`prompts/gen_example_queries.txt`, `prompts/gen_dcon.txt`). The filler sentence (3 of 200) is not worth a prompt change, which would need a fresh log and a new pilot; it is reported as a known artifact. Full-catalog generation (§10, step 2) can start.

### FP4 full-catalog generation (HO-7, 2026-12-10)
Generated on Delta by WS-C with the frozen prompts and the FP4 policy (DEC-5: `max_tokens` 1024, `--fallback-d0`). **Pending:** the `odtr views report` output for each view (view and log SHA-256, failures by error, completion tokens). HO-7 is recorded in `docs/status/WS-A.md` once both reports are checked.

- **`d0_queries`: 84 tools fell back to `d0`** (0.19% of 44,453), as reported by WS-C on 2026-12-11:
  - 73 cut at 1024 tokens (the 200-tool pilot had none; its longest output was 472 tokens);
  - 6 outputs that did not parse;
  - 5 context-length overflows: the `webtools_music` tools whose documentation alone exceeds Qwen3's context (DEC-5 exception, 2026-12-10).
  - To check in the report: whether the 73 cut outputs are degenerate loops (like the FP3 pilot's `toolbench_tool_11284`) or long valid lists.
- **`dcon`:** WS-B checked the file it received (`sha256:a4fccb67…0cfa5`): 44,453 tools in `d0`'s order, no empty text, and exactly the 5 overflow tools on `d0` text. The report's `view_sha256` should match.

### `d_errfb` guidelines: inputs (HO-10 received 2026-12-11)
- **DEC-6 records:** Delta job 25170453 (2026-12-10), rerun after the card cap (DEC-9 step 5), clean commit `cda5468`: Qwen3-8B @ `b968826`, vLLM 0.33.0, bf16, dev split, `oracle/d0`. 300 records, 0 errors, 120 correct (0.400), 6 parse failures. `records.jsonl` SHA-256 `0b6bc05c22556b544f03d3e029dbe3e0575228b70d4ad4d41fbfc561645a0df2`. It replaces job 25135926 (before the cap; 20 of its 300 pools held a card the cap cuts).
- **Checked locally:** all 300 are dev queries (the IDs equal `dev.jsonl`), all `d0` on the oracle pool, one commit, one selector revision. 180 failures: code 56, customized 65, web 59.
- **The cases the model sees (changed 2026-12-11):** at most 50, taken from each category in turn (`balanced_cases`): 17 code, 17 customized, 16 web. Before, the first 50 by query ID were 39 code, 11 web and 0 customized, so the guidelines would have learned almost nothing from customized tools and little from web tools (84% of the catalog). Tool texts are cut at 6,000 characters like the selector's cards (DEC-9 step 5).
- **Prompt length:** 84,953 characters, 22,167 tokens with a Qwen2.5 tokenizer (the same vocabulary as Qwen3), plus up to 1,024 output tokens: inside the 32,768-token context.
- **The guidelines themselves** are written by the pinned generator on Delta, in the first `d_errfb` job (§10, step 3). They are pasted here when that job's archive comes back.


## 10. Running generation (runbook)

Generation writes `d0_queries` and `dcon` for the tools in a list, with the pinned generator (DEC-5). One call per tool per view.

**What the machine needs**
- The repo, synced with `uv sync`.
- `$ODTR_DATA_ROOT` holding `processed/` and `splits/`, built with `make data` (README, "Get the raw data").
  - The splits must include `pilot.jsonl`. If `splits/` was built before `pilot` was in the contract, delete `splits/` and run `make data` again; dev, test, and api_subset come out the same.
  - Generation reads `processed/tools.parquet` for the tool documents, and every split for the Rule 3 check.
- An OpenAI-compatible endpoint serving the pinned model, given by `BASE_URL` (and `API_KEY`, which local servers ignore).

**On Delta (vLLM, bf16), the pilot run**

Start the server on a GPU node, exactly as pinned in `configs/models.yaml`:

```bash
vllm serve Qwen/Qwen3-8B --revision b968826d9c46dd6066d109eabc6255188de91218 --dtype bfloat16 --max-model-len 32768
```

Then, in the repo on the same node:

```bash
export ODTR_DATA_ROOT=/path/to/odtr-data
export BASE_URL=http://localhost:8000/v1 API_KEY=unused
uv run odtr views generate --view d0_queries --tool-ids results/pilot/pilot_tools.json --concurrency 16
uv run odtr views generate --view dcon       --tool-ids results/pilot/pilot_tools.json --concurrency 16
uv run odtr views export   --view d0_queries --tool-ids results/pilot/pilot_tools.json
uv run odtr views export   --view dcon       --tool-ids results/pilot/pilot_tools.json
```

- **The generator** defaults to `qwen3-8b-vllm` (`configs/base.yaml`, `views.generation.generator`). The first line printed names the model and revision; check them.
- **`generate`** prints `{called, skipped, ok, failed}` and writes:
  - `$ODTR_DATA_ROOT/views/{view}.parquet`;
  - the log, `$ODTR_DATA_ROOT/views/logs/{view}.jsonl`, with the prompt, raw output, generator revision, tokens, latency, and any error for every tool.
- **It stops itself** (`GenerationAbort`) if the model produces thinking, or if 5 calls in a row raise, for example because the server is down.
- **Failed tools are not called again by default** (no retries). If a few failed (see the `error` field in the log), decide whether to rerun them with `--retry-failed`, and say so in the report.
- **A stopped run resumes:** run the same command again. Tools already in the log are skipped.
- **`export`** refuses unless every listed tool has text. It copies the files for committing:
  - `results/pilot/data/views/{view}.parquet` (what `make pilot-inputs` copies into `$ODTR_DATA_ROOT/views/`);
  - `results/pilot/logs/views/{view}.jsonl`.
  - It prints both SHA-256s.
- **Send back** the four files under `results/pilot/` (commit them on a branch, or copy them), with the printed hashes.

**If some tools failed and no run needs them** (check with the runner's Rule 8 check, or `odtr selection plan`): `odtr views export --allow-failed` exports the view without them and lists them. Never-called tools still refuse. Report the failures in §9. This was used for the 4 `d0_queries` failures in the pilot run.

**Topping up for a longer tool list** (WS-B's v2): run the same four commands with the new list. Only tools not yet in the log are called, and `export` writes the complete files again.

**Locally (Ollama, 4-bit), for a dry run only**

```bash
export BASE_URL=http://localhost:11434/v1 API_KEY=unused
uv run odtr views generate --view dcon --tool-ids results/pilot/pilot_tools.json --generator qwen3-8b
```

Ollama must serve a context window of at least 16,384 tokens (`OLLAMA_CONTEXT_LENGTH`, `docs/serving.md` §4). Don't export local output as pilot views (Rule 6).

**Without a model:** add `--mock`. Fake text goes to `$ODTR_DATA_ROOT/views/_mock/`, never to a real view file.

**After the outputs are in `results/pilot/`:** run `make pilot-inputs`, then `uv run odtr views check`. Rule 8 passes, with the pilot exception, and coverage shows the listed tools.

### FP4: full-catalog generation (DEC-5, proposed 2026-12-06)

Same machine setup and server as the pilot above. What changed for FP4:

- `max_tokens` is 1024 (`configs/base.yaml`), and every log entry records it. **Generation refuses to resume a log written with another `max_tokens` or another prompt** (`LogMismatchError`). The pilot's logs (512, old `dcon` prompt) and any earlier dry-run logs therefore cannot be topped up. **Before the first FP4 job, move them aside:**

  ```bash
  mv $ODTR_DATA_ROOT/views/logs $ODTR_DATA_ROOT/views/logs_pilot   # the pilot's logs, kept
  rm -rf $ODTR_DATA_ROOT/views/_mock                               # old dry-run output
  ```

- **Safe to stop at any moment.** A log entry is written only after its call ends, and a line cut off mid-write by a time limit is removed by the next run, which calls that tool again. No tool is lost or repeated (`test_run_stopped_by_a_time_limit_resumes_without_loss_or_repeat`). So a long view is a chain of jobs under 60 minutes, each running the same command.

**Step 1: the generation pilot (E-A1 Part 1, 200 tools, interactive partition).** The tool list is committed: `results/fp4/gen_pilot_tools.json`, drawn 2026-12-06 with `odtr views sample-tools --n 200` (seed 6983, equal shares: code 67, customized 67, web 66; 2 tools overlap the FP3 pilot list). Equal shares oversample code and customized tools relative to the catalog (84% web), so every category gets reviewed.

```bash
uv run odtr views generate --view d0_queries --tool-ids results/fp4/gen_pilot_tools.json --concurrency 16
uv run odtr views generate --view dcon       --tool-ids results/fp4/gen_pilot_tools.json --concurrency 16
uv run odtr views samples  --view d0_queries
uv run odtr views samples  --view dcon
```

The two `samples` tables go into §9 for review. `uv run odtr views report --view dcon` (and `--view d0_queries`) prints the counts, failures by error, completion tokens and the share of `dcon` texts with a "should not be used" sentence next to the share of source documents with one (the pilot `dcon`: 671/683 against 8/683, with this heuristic; the hand count in §9 is 663). If the review changes a prompt, the generation log must start fresh for that view (the prompt check refuses otherwise): move `views/logs/{view}.jsonl` aside and rerun.

**Step 2: the full catalog (HO-7), one job = one command, rerun until done.** No `--tool-ids` means the whole catalog (44,453 tools). The 200 pilot tools are already in the log and are skipped.

```bash
uv run odtr views generate --view d0_queries --concurrency 16 --fallback-d0
uv run odtr views generate --view dcon       --concurrency 16 --fallback-d0
```

- Each run prints `{called, skipped, ok, failed}`, how many listed tools still have no text, and with `--fallback-d0` the tools that fell back to `d0`. The view is complete when nothing is left without text.
- Tools whose call **raised** (endpoint down) are not fallbacks: rerun with `--retry-failed`.
- Then `uv run odtr views check` (coverage should equal the catalog for the view), and **`uv run odtr views report --view <view>`**: copy `view_sha256`, `log_sha256`, the failure counts and `fell_back_to_d0` into `docs/status/WS-A.md` to deliver HO-7 (and HO-11 for `d_errfb`). Send the report output back with the job archive; the view and log files themselves stay on Delta and on each machine (too large for git; the log is about 107 MB per view at full catalog).
- Timing checked locally with `--mock` on the real catalog (2026-12-06): the Rule 3 check of all 44,453 prompts takes about 20 s, writing the full log about 30 s, and a rerun that skips every tool about 6 s, so a job's time goes to model calls.

**Step 3: `d_errfb` (HO-11), after WS-C delivers the DEC-6 records (HO-10).** First the guidelines, one call; then the rewrite for every tool:

```bash
uv run odtr views errfb-guidelines --records <runs/<DEC-6 run_id>/records.jsonl>
uv run odtr views generate --view d_errfb --concurrency 16 --fallback-d0
```

- `errfb-guidelines` reads dev records only (it refuses any test or api_subset query, Rule 3), sorts them by query, shows the model at most `--max-cases` (default 50) failures taken from each category in turn, with tool texts cut at `selection.card_max_chars` like the selector's cards, and refuses guidelines that quote any query. It writes `views/logs/d_errfb_guidelines.json` (prompt, output, records hash) and never overwrites it. **Commit that file's guidelines to §9**: they are part of the method.
- If the guidelines prompt is too long for the context window, rerun with a smaller `--max-cases`. With the DEC-6 records of job 25170453 it is 22,167 tokens (§9), so 50 fits.
- On Delta, `GUIDELINES_RECORDS=<records.jsonl> bash scripts/delta/submit.sh gen d_errfb` runs both steps: the first job writes the guidelines, then generates; its archive carries `views/logs/d_errfb_guidelines.json`. Review the guidelines from that archive while the rest of the chain runs; if they are unusable, cancel the chain. At temperature 0 the same inputs give the same guidelines, so new ones need a changed guidelines prompt or cases, then a fresh guidelines file and `d_errfb` log.

**Before the freeze:** `uv run odtr views check --strict` must pass: every FP4 view present (all nine but `d_errfb`, cut by DEC-15 and not hashed by the freeze), each covering every catalog tool (the Rule 8 pilot exception ends).

**Dry run without a model:** add `--mock` to any command above (output under `views/_mock/`).
