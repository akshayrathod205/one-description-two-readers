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
Not answered yet.

## 6. Other observations

- 994 ToolRet tools have an empty or missing `description` (web 993, code 1). For example, all 33 `mnms` tools have no `description` key. Their `d0` text is the rest of the JSON, so this is not an empty-text failure, but it is worth knowing for `dcon` generation.
- 52 `documentation` strings are exact duplicates of another tool's.
- The largest web document is 14,613 words, which would dominate a selector prompt. Check the `d0` length distribution once views are built, and decide whether `d0` needs truncation. A truncation rule would apply to every view, so it is a team decision.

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
Not started (Phase 3a).

## 9. Generated samples
Not started (Phase 3b).
