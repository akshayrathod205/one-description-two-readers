# Data audit (WS-A)

Owner: WS-A. Answers the questions in `PLAN.md` Phase 1. FP3 sprint: questions 1, 3, 5, and 6 first.

Raw data lives under `$ODTR_DATA_ROOT/raw/` on each member's machine and is never committed (Rule 10).

## 1. Sources

| Dataset | Source | Revision | Local path under `$ODTR_DATA_ROOT` | Status |
|---|---|---|---|---|
| ToolRet tools (catalog, view `d0`) | Hugging Face dataset [`mangopy/ToolRet-Tools`](https://huggingface.co/datasets/mangopy/ToolRet-Tools) | commit `e06c38c75612b6536bd959e08cdd345894aba6a7` (2025-03-08) | `raw/toolret/tools/` | Downloaded 2026-11-18 |
| ToolRet queries | not yet located | — | — | **Missing** |
| Tool-REX expanded profiles | repo `github.com/EIT-NLP/Tool-DE` (per `PLAN.md` §2); the data files are not yet located | — | — | **Missing** |
| ToolEQ equivalence labels | arXiv 2609.08327 (per `PLAN.md` §2); no release location found yet | — | — | **Missing** |

The dataset card for ToolRet-Tools cites Shi et al., *Retrieval Models Aren't Tool-Savvy*, arXiv 2503.01763.

### ToolRet-Tools files

The three files below are the Git LFS objects of the Hugging Face clone, copied without modification. Each SHA-256 matches its LFS object ID. `raw/toolret/tools/SOURCE.json` records the same information.

| File | Rows | SHA-256 |
|---|---|---|
| `web/tools-00000-of-00001.parquet` | 37,292 | `57faceebd778b2cb74571dca0e71e8bc8078c11ba05dce0efc562e818d3950e6` |
| `code/tools-00000-of-00001.parquet` | 3,794 | `a5b1a8111a40128b1429fe53a490e627fd2832ebe2e641db5eeb695ecb4f0d9a` |
| `customized/tools-00000-of-00001.parquet` | 3,367 | `e3d0cf64f5d5321751401677c820c5e8c7df79bfd67a85c01e275fe573cbde41` |

The row counts match the `num_examples` field in the dataset card.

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

## 3. Audit questions (`PLAN.md` Phase 1)

### Q1. Tool and query counts

**Tools: 44,453, not 43,215.**
- Per category: web 37,292, code 3,794, customized 3,367.
- All 44,453 IDs are unique, and no ID appears in more than one category.
- `PLAN.md` §2 and FP2 both say 43,215, a difference of 1,238. The cause is not yet known. Tool-REX may cover a filtered subset; check once its data is located. **Needs a team decision**: which catalog defines the study (the full ToolRet corpus, or the tools that Tool-REX covers).

**Queries: not answered.** The ToolRet queries are not part of ToolRet-Tools, and their source is not yet located.

### Q2. Tool-REX coverage and join rate
Not answered: Tool-REX data not yet located.

### Q3. Is Tool-REX's full expanded document released? (DEC-7)
Not answered: Tool-REX data not yet located.

### Q4. ToolEQ coverage
Not answered: ToolEQ data not yet located.

### Q5. Single-tool queries per category
Not answered: needs the ToolRet queries.

### Q6. Are tool names unique?

**No.**
- Taking the JSON `name` field exactly as written, 535 names are shared by more than one tool, which covers 1,116 tools. 158 of those names occur in more than one category.
- Ignoring case and surrounding whitespace, 1,014 names are shared.
- Examples: `Odds` (6 tools), `search` (5), `Matches` (5), `auto-complete` (4), `search_country` (4).
- **Consequence for parsing (DEC-9, WS-C):** a name returned by the selector cannot be mapped to a tool ID through the whole catalog. It has to be mapped within the 10 candidates shown. Two candidates in the same pool can also share a name. The options are:
  - make names unique in the views, for example by adding a suffix to duplicates, which must be identical across all nine views (Rule 8);
  - or show the selector an identifier that is unique within the pool.
- Raise this with WS-C before the contracts freeze (HO-0).

### Q7. Re-Invoke query-generation prompt
Not answered yet.

## 4. Other observations

- 994 tools have an empty or missing `description` (web 993, code 1). For example, all 33 `mnms` tools have no `description` key. Their `d0` text is the rest of the JSON, so this is not an empty-text failure for the view builder, but it is worth knowing for `dcon` generation.
- 52 `documentation` strings are exact duplicates of another tool's.
- The largest web document is 14,613 words, which would dominate a selector prompt. Check the length distribution of `d0` once views are built, and decide whether `d0` needs truncation. A truncation rule would apply to every view, so it is a team decision.

## 5. View statistics
Not started (Phase 3a).

## 6. Generated samples
Not started (Phase 3b).
