# FP3 report — Tasks and data (draft, WS-A)

*Draft for the shared report. Numbers come from `docs/data_audit.md`. Items marked [confirm] need the team's agreement before submission.*

## Catalog and queries

The tool catalog is ToolRet (Shi et al., 2025): 44,453 tools in three categories (Web 37,292, Code 3,794, Customized 3,367), released as `mangopy/ToolRet-Tools`. Each tool is a JSON document with a name, a description, and, depending on its source dataset, parameters, return values, or example code. This document is the original description condition, `d0`.

The queries are ToolRet's 7,961 retrieval tasks (`mangopy/ToolRet-Queries`), drawn from 35 source datasets. Each query is labeled with one or more catalog tools (1.77 on average).

We use the released data as is. Its counts differ from the 43,215 tools and 7,615 queries in FP2, which quoted the ToolRet paper. [confirm]

We exclude one query because its text is empty (`mnms_query_17`), which leaves 7,960. We also drop the `instruction` field from every query: ToolRet generated the instructions with access to the gold tools, so using them would leak the label into the query.

## Expanded descriptions

Tool-REX (Lu et al., ICLR 2026; `Lux1997/Tool-REX-Tools`, the dataset Tool-DE's code loads) adds a `tool_profile` object to each ToolRet document, with four LLM-generated fields: `function`, `tags`, `when_to_use`, and `limitation`.

- `function` and `tags` cover 99.97% of tools.
- `when_to_use` covers 36.6% and `limitation` 26.8%.
- 11 released documents are malformed JSON, and one has an empty profile. These 12 tools keep `d0` in every expanded view.

## Labels

ToolEQ (Zhu et al., 2026), the equivalence labels proposed in FP2, has not been publicly released. For FP3 and until it is available, the gold set G(q) is the labeled tool alone. Accuracy therefore does not credit functionally equivalent tools. This biases every condition down by the same rule. [confirm]

## Splits

Selection uses single-tool queries only (web 2,466, code 1,401, customized 535). The splits are stratified by category, ordered by a seeded hash of the query ID (`global_seed` 6983), and recorded in a hashed manifest:

| Split | Queries | Use |
|---|---|---|
| dev | 300 (100 per category) | prompt tuning, the error-feedback rewrite |
| test | 600 (200 per category), disjoint from dev | all reported results (locked until the freeze) |
| api_subset | 200 from test (67 / 67 / 66) | the API reference model |
| pilot | 30 from dev (10 per category) | this FP3 pilot |

Retrieval metrics are computed over all 7,960 queries.

## Description views

Every view is the tool's ToolRet JSON document plus extra keys, serialized the way Tool-REX serializes its released documents. Tool names and parameters never change across views (checked for all 44,453 tools).

| View | Built as | Words per tool (median / mean) |
|---|---|---|
| `d0` | ToolRet document | 49 / 69.7 |
| `d0_func` | `d0` + `function` | 60 / 80.8 |
| `d0_tags` | `d0` + `tags` | 58 / 78.9 |
| `d0_whenlim` | `d0` + `when_to_use` + `limitation` | 54 / 77.0 |
| `dfull` | `d0` + all four fields: Tool-REX's released document, byte for byte | 74 / 96.0 |
| `d0_pad` | `d0` + neutral filler, matched exactly to each tool's `dfull` length in words | 74 / 96.0 |
| `d0_queries` | `d0` + 5 LLM-written example queries (adapted from Re-Invoke) | pilot tools only |
| `dcon` | name + a concise, disambiguating LLM rewrite of the description + parameters | pilot tools only |

`d0_pad` controls for length. Comparing `dfull` with `d0_pad` on the oracle pool separates the effect of the profile's content from the effect of its length.

The generated views (`d0_queries`, `dcon`) are produced for the pilot tools only, on local Qwen3-8B. Their generation prompts receive only the tool's documentation, and every prompt is checked against all split queries before it is sent. One catalog document contains a test query's text verbatim; it is logged rather than removed.

## Not in FP3

- Full-catalog generation of `d0_queries` and `dcon` (about 86k calls on the FP4 backend).
- The error-feedback view `d_errfb`, which needs the tuned selector prompt and the DEC-6 dev run.
- ToolEQ equivalence labels.
