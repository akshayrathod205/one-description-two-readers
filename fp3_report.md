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

The generated views (`d0_queries`, `dcon`) are produced for the pilot tools only, by Qwen3-8B (bf16, vLLM on NCSA Delta, temperature 0). `dcon` covers all 683 pilot tools. `d0_queries` covers 679: four outputs were cut at the fixed token limit and are kept as failures (no retries); none is in a pool used with that view. In a 30-tool review per view, 27 of 30 `d0_queries` and 24 of 30 `dcon` texts describe the tool faithfully. But `dcon` adds a "should not be used" clause to 97% of tools, often one the documentation does not support, so the pilot's `dcon` results mix concision with invented negative guidance. Their generation prompts receive only the tool's documentation, and every prompt is checked against all split queries before it is sent. One catalog document contains a test query's text verbatim; it is logged rather than removed.

## Not in FP3

- Full-catalog generation of `d0_queries` and `dcon` (about 86k calls on the FP4 backend).
- The error-feedback view `d_errfb`, which needs the tuned selector prompt and the DEC-6 dev run.
- ToolEQ equivalence labels.

---

# FP3 report — Retrieval and pools (draft, WS-B)

*Draft for the shared report. Numbers come from `docs/replication.md` §5–§7 and the committed pools in `results/pilot/data/pools/`.*

## Retrievers

Each retriever ranks the whole catalog (44,453 tools) for every query and keeps the top 100 per query and index view. Two retrievers are used in FP3:

- **BM25:** Pyserini's Lucene searcher with default parameters (k1 = 0.9, b = 0.4).
- **Dense:** Qwen3-Embedding-0.6B, pinned to a fixed Hugging Face revision, run through sentence-transformers in fp32.
  - Queries get the model card's instruction ("Given a web search query, retrieve relevant passages that answer the query"); documents get none.
  - Tools are truncated at 8,192 tokens.
  - Scores are cosine similarities from an exact FAISS inner-product search over normalized embeddings.

Both retrievers index the five static views: `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`. `d0_pad` is never indexed: it exists only to control length in the selector's prompt. The generated views are not indexed in FP3, because they cover only the pilot tools.

BM25 ran on a laptop. The Qwen3 embeddings ran on NCSA Delta, one NVIDIA A40 per view, about 12–15 minutes each. Before the rankings were used, we checked three things:
- each one records the hash of the exact view file it was built from, and these match ours;
- the recorded model and settings match the committed configuration;
- every ranking passes a structural check: 100 distinct catalog tools per query, ranked 1–100, with scores that never increase.

## Retrieval results

All 7,960 queries, scored against the ToolRet labels (ToolEQ is unreleased, so G(q) is the labeled tool).

| Index view | BM25 nDCG@10 | BM25 Recall@10 | Qwen3 nDCG@10 | Qwen3 Recall@10 |
|---|---|---|---|---|
| `d0` | 0.279 | 0.357 | 0.404 | 0.507 |
| `d0_func` | 0.302 | 0.384 | 0.404 | 0.507 |
| `d0_tags` | 0.302 | 0.386 | 0.402 | 0.503 |
| `d0_whenlim` | 0.282 | 0.365 | 0.402 | 0.507 |
| `dfull` | 0.308 | 0.396 | 0.401 | 0.505 |

Qwen3 is well ahead of BM25 on every view. The Tool-REX fields help BM25: the full profile raises nDCG@10 by 0.029 over the original descriptions, and `function` and `tags` account for most of that. For Qwen3, they leave quality essentially unchanged: within 0.003 on every view. The rankings themselves do change: on average, `dfull` shares 8.3 of its top 10 tools with `d0`. Tool-REX's own Qwen3 results show the same small, mixed changes.

For the study, this means the expansions are a real retrieval gain for the lexical retriever, and close to neutral for the dense one. That is the side of the trade-off the selector results are compared against.

## Candidate pools

The selector always sees 10 candidates. They are shown in an order shuffled once per query with a fixed seed, so the selector doesn't see the retriever's order. The ranking is kept with each pool for analysis.

- **Retrieved pools:** the top 10 of one retriever on one index view. There are 10 sets for the dev split (2 retrievers × 5 views), 300 queries each. They serve the unified runs, and, for Qwen3 `d0` and `dfull`, the split runs, where the selector reads a different view from the one that was indexed.
- **Oracle pools:** the top 10 of Qwen3 on `d0` (DEC-3). If the labeled tool isn't among them, it replaces the tenth candidate. These pools fix what the selector chooses from, so the prompt-only runs compare descriptions on the same candidates.
  - We use Qwen3 and not Tool-Embed because Tool-Embed was trained on expanded documents, which would favor the expanded views.
  - The oracle pools were built once and frozen with a hashed manifest (`sha256:3775393a…`). No code path rebuilds them.

How often the gold tool had to be injected into the dev oracle pools:

| Group | Pools | Gold injected | Rate |
|---|---|---|---|
| All | 300 | 171 | 57.0% |
| Code | 100 | 60 | 60.0% |
| Customized | 100 | 65 | 65.0% |
| Web | 100 | 46 | 46.0% |

**For the 30 pilot queries,** the gold tool is in the retrieved top 10 for:

| Retriever | `d0` | `d0_func` | `d0_tags` | `d0_whenlim` | `dfull` |
|---|---|---|---|---|---|
| BM25 | 11 | 12 | 12 | 11 | 12 |
| Qwen3 | 12 | 13 | 12 | 12 | 13 |

So in the unified runs, the selector can be right on at most 11–13 of the 30 pilot queries. In the oracle runs it always can, with the gold tool injected for 18 of the 30.

The tools that appear in any pilot query's pool form the **pilot tool list**: 683 tools. The generated views, `d0_queries` and `dcon`, are produced for exactly these tools. The runner refuses any run whose pool contains a tool missing from its prompt view.

All pools and the tool list are committed under `results/pilot/`. Anyone can reproduce a pilot run with them, without rebuilding retrieval.

## Problems found on the real data

- **Short BM25 rankings.** Lucene returns only tools that share a term with the query. On `d0`, 5 queries got fewer than 10 hits, and one got none. We fill the rest of the ranking with the remaining tools at their true BM25 score of 0, in tool-ID order, a tie-break independent of the labels. One dev query is affected.
- **Memory on long tools.** Some tool documents are over 8,000 tokens. Batches are now capped by total padded tokens. This changes only memory use, not the embeddings: on a sample, the embeddings matched plain batching exactly.
- **BM25 and FAISS in one process.** On macOS, the Java runtime behind Pyserini and FAISS crash when loaded in the same process, so the two retrievers always run as separate commands. The dense step needs no Java at all, which let it run on Delta.

## Not in FP3

- **The Tool-REX replication gate** (reproducing the paper's retrieval numbers within a point). It moves to after FP3. The pilot uses the retrievers without it. Three open questions stand in the way:
  - Tool-REX used a different BM25 library (bm25s, k1 = 1.5, b = 0.75, no stemming);
  - its averaging unit is probably per task;
  - the query instruction choice (DEC-4) is undecided.
- **Tool-Embed-0.6B,** the third retriever.
- **Test-split pools.** They are built at the freeze.
- **Retrieved pools on the generated views.** They need full-catalog generation.

## Readiness (WS-B)

Retrieval and pools are ready for the pilot: every pool all 22 runs need is built, validated and committed, and the oracle is frozen. For FP4, the remaining work is the replication gate (BM25 library, averaging, DEC-4), Tool-Embed, and the test pools at the freeze. Most of it needs team decisions and GPU time. The per-task averaging also needs each query's source task added to the data contract.
