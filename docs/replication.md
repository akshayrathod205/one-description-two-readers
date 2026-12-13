# Replication of Tool-REX retrieval numbers (E-B1)

Owner: WS-B. This file holds the reported numbers we must match (`PLAN.md` Phase 4 gate), the retrieval setup they came from, our results, and the oracle-pool gold-injection rates (Phase 5).

**Gate.** Our Recall@10 and nDCG@10 must be within 1 point of the reported value for every retriever the paper reports. Part 1 is `d0` and unblocks the oracle pools. Part 2 is `dfull` and is required before the freeze. If a value is outside tolerance, stop and report it. Nothing is tuned to close a gap without team approval. The replication runs in Tool-REX's setting, with retrievers marked `replication_only` in `configs/base.yaml` (`bm25s`, `bm25s-inst`, `qwen3-emb-inst`, `tool-embed-inst`); their caches are never pooled and no pipeline run uses them. The DEC-11 agent is the one exception: its in-loop search is BM25 with the `bm25s` settings (`src/odtr/agent.py`), built from the view files on the laptop, not from these caches.

Status (2026-12-09; details in §5):
- **E-B1 Part 1 (`d0`): passed.** Both retrievers reproduce Tool-REX's `d0` rows in their setting, with ToolRet's per-query instruction before each query: BM25 (`bm25s-inst`) within 0.2 points in every cell, Qwen3-Embedding-0.6B (`qwen3-emb-inst`) within 0.4. Without the instruction, both score about 14 points lower. So Tool-REX's Table 2 was computed with the instruction, which leaks the gold label (FP2, `docs/data_audit.md` §4). The study does not use it (DEC-4).
- **E-B1 Part 2 (`dfull`):**
  - Qwen3: passed, within 0.4 points in every cell, Web included.
  - Tool-Embed-0.6B: passed (`tool-embed-inst`, 2026-12-09), within 0.6 points in every cell, Web included. In the study setting it is 17.5 points lower: the same instruction effect.
  - BM25: Code and Customized within 0.5; Web 2.3 points high, proposed as explained by the data release (team decision, §5).
- **FP4 scope (2026-12-13):** `d_errfb` is cut (DEC-15). Every remaining index view has caches and dev and test pools for all three retrievers (§7), so retrieval is complete for the freeze.
- **The study's settings are unchanged** (DEC-4), so the FP3 pilot pools stand, and the test oracle is frozen from the existing Qwen3 `d0` cache (§7).

## 1. Sources

All sources were read on 2026-11-15.

| What | Source |
|---|---|
| Paper | "Tools are under-documented: Simple Document Expansion Boosts Tool Retrieval", arXiv:2510.22670v1 (26 Oct 2025; the arXiv text still calls the method "Tool-DE"); ICLR 2026, https://openreview.net/forum?id=g9D9MgG7iW |
| Code | https://github.com/EIT-NLP/Tool-REX at commit `7ac8eac8215efc4d743e0b0247a3b94577d02d28`. `github.com/EIT-NLP/Tool-DE` redirects there |
| ToolRet code | https://github.com/mangopy/tool-retrieval-benchmark at commit `c4181d914a227134705ecb6bab13fbd92ccd2938` |
| Expanded documents | HF dataset `Lux1997/Tool-REX-Tools`, sha `89a6d1eb463976a12febbbda0c4df6377d1bc067`. Queries: `Lux1997/Tool-REX-Queries`, sha `199fc50f6423ce24958a34e78a90ae5f9e80ccdf` |
| Qwen3-Embedding-0.6B | `Qwen/Qwen3-Embedding-0.6B`, sha `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` (pinned in `configs/models.yaml`) |
| Tool-Embed-0.6B | `Lux1997/Tool-Embed-0.6B`, sha `103d16d3593dec6c6f2217be620febb846932f6a` (pinned in `configs/models.yaml`) |

## 2. Reported numbers (paper Table 2, p. 6)

The columns are N@10 = nDCG@10, R@10 = Recall@10 and C@10 = "Comprehensiveness"@10 (1 if every target tool is in the top 10). The values below were transcribed from the paper and checked against its text. Only the rows for our three retrievers are copied.

| Documents | Retriever | Web N / R | Code N / R | Customized N / R | Avg. N / R |
|---|---|---|---|---|---|
| ToolRet (`d0`) | BM25s | 26.18 / 34.13 | 41.90 / 56.47 | 41.16 / 48.61 | 36.41 / 46.40 |
| ToolRet (`d0`) | Qwen3-Embedding-0.6B | 38.22 / 46.17 | 48.60 / 62.29 | 42.58 / 49.93 | 43.13 / 52.80 |
| Tool-DE (`dfull`) | BM25s | 28.46 / 35.85 | 45.16 / 58.59 | 44.43 / 50.08 | 39.35 / 48.17 |
| Tool-DE (`dfull`) | Qwen3-Embedding-0.6B | 38.87 / 47.24 | 48.62 / 62.72 | 42.40 / 48.71 | 43.30 / 52.89 |
| Tool-DE (`dfull`) | Tool-Embed-0.6B | 42.41 / 53.07 | 49.89 / 64.11 | 51.99 / 60.29 | 48.10 / 59.16 |

C@10, for reference only:

| Row | Web | Code | Customized | Avg. |
|---|---|---|---|---|
| BM25s, `d0` | 22.8 | 55.36 | 38.90 | 39.02 |
| Qwen3-Embedding-0.6B, `d0` | 28.47 | 60.06 | 40.38 | 42.97 |
| BM25s, `dfull` | 24.04 | 57.21 | 38.98 | 40.08 |
| Qwen3-Embedding-0.6B, `dfull` | 29.78 | 60.36 | 38.94 | 43.03 |
| Tool-Embed-0.6B, `dfull` | 35.06 | 62.26 | 46.12 | 47.81 |

Notes:
- **Tool-Embed-0.6B is not reported on the original documents.** The `d0` block has only "Tool-Embed-original-0.6B", a different model trained without expansion. Part 1 can therefore check only BM25 and Qwen3-Embedding-0.6B; Tool-Embed is checked only in Part 2.
- **"Avg." is the unweighted mean of the three categories**, for example (26.18 + 41.90 + 41.16) / 3 = 36.41. `odtr retrieval evaluate` reports this as `macro_categories`.

## 3. How Tool-REX ran retrieval, and how we differ

| Aspect | Tool-REX (source) | Ours (`src/odtr/retrieval.py`) |
|---|---|---|
| Document text | the raw ToolRet `documentation` string, no template (`tool_de/eval.py` L134) | the `text` of view `d0` from WS-A (S-3) |
| BM25 | **bm25s 0.2.5**, `BM25()` defaults: k1 = 1.5, b = 0.75, method "lucene"; corpus `bm25s.tokenize(..., stopwords="en")`, queries `bm25s.tokenize(qtext)` (the library default "english", the same list), no stemmer (`example/eval-BM25.py` L120-121, L141). The paper (p. 5) also names BM25s | Study: **Pyserini** LuceneSearcher with default parameters (`PLAN.md` §2): k1 = 0.9, b = 0.4, Porter stemming. E-B1 only: `bm25s` and `bm25s-inst`, bm25s 0.2.5 with their settings (`retrieval.bm25s_rank`) |
| BM25 query | `instruction + " " + query` when `is_inst` (eval-BM25.py L136-139, L177 sets `is_inst = True`) | Study: query text only. `bm25s-inst`: `"{instruction} {query}"` |
| Dense, Qwen3 branch | for local checkpoint paths: left padding; `Instruct: {task}\nQuery:{query}` with task "Given a web search query, retrieve relevant passages that answer the query" (or the item's own instruction when `is_inst`); max_length 8192; last-token pooling; L2 normalization; documents get no instruction (`tool_de/eval.py` L33-46, L86-103, L139-144) | sentence-transformers with each model's stored modules (last-token pooling plus Normalize, left padding); query instruction per DEC-4; documents get no instruction |
| Dense, HF model names | the Qwen3 branch is chosen only when the model name contains `"checkpoint"` (`load_model_tokenizer`). Names such as `Qwen/Qwen3-Embedding-0.6B` and `Lux1997/Tool-Embed-0.6B` miss it and fall back to the generic path: first-token (BOS) pooling, a 2048-token limit and an `"Instruct: {instruction}\nQuery: "` prefix (`tool_de/encode.py` L35-51, L78, L97; `eval.py` L123, L246-248). `example/embedding.py` runs Tool-Embed by its HF name | not replicated. We think it is unintended, but we can't confirm that. It matters for Tool-Embed in Part 2: if their Tool-Embed row came from this path, ours (last-token pooling, as the model's stored config says) can differ. Settled 2026-12-09: `tool-embed-inst` matches their row within 0.6 points (§5) |
| Index | FAISS `index_factory(dim, "Flat", METRIC_INNER_PRODUCT)`, top 100 (`eval.py` L323) | FAISS `IndexFlatIP`, top 100 (equivalent) |
| Corpus | the whole catalog: `load_tools(category="all")` concatenates the three categories, once, before the per-task loop (`eval.py`, `eval_retrieval`; `eval-BM25.py`, `_load_all_tools`) | the whole catalog (44,453 tools) |
| Averaging | per task, mean over that task's queries (`eval.py` L163-205). The example scripts take an unweighted mean over the 35 tasks; the paper's Avg. is the mean of the categories | `macro_tasks` in `odtr retrieval evaluate`: each task the mean over its queries, each category the mean over its tasks (`tasks/{category}`), Avg. the mean of the categories. A query's task is its ID without `_query_N` (35 tasks, Tool-REX's 35 dataset configs). Also reported: micro per category and `macro_categories` |
| Dense query, `is_inst` | Qwen3 branch: `Instruct: {instruction}\nQuery:{query}` with ToolRet's per-query instruction (`get_detailed_instruct`); `example/embedding.py` sets `is_inst=True`, the README's direct call `False` | Study: the model-card instruction (DEC-4). `qwen3-emb-inst`: their `is_inst` format, E-B1 only |
| Library pins | transformers 4.44.2, sentence-transformers 3.3.1, faiss-cpu 1.9.0.post1, bm25s 0.2.5 (`requirements.yml`) | sentence-transformers 6.3.0, faiss-cpu 1.16.0, pyserini 2.4.0 (`uv.lock`) |

## 4. Open questions

Resolved on 2026-12-05 (Tool-REX code read at the pinned commit; results in §5):

1. **BM25 implementation: resolved.** The study keeps Pyserini (`PLAN.md` §2). The replication adds bm25s 0.2.5 with Tool-REX's settings as `bm25s` / `bm25s-inst`, used only for E-B1 (team choice, 2026-12-05). With the instruction it reproduces their `d0` row (§5).
2. **Averaging unit: resolved.** Per task, then per category, then the mean of the categories (§3). The task is read from the query ID, so no contract change is needed (the drafted issue is dropped). The task-averaged numbers reproduce Tool-REX's BM25 row; micro averages do not.
3. **Query instruction (DEC-4): resolved.** Tool-REX's Table 2 used ToolRet's per-query instruction: only `bm25s-inst` reproduces their BM25 row. The study does not use it, because ToolRet generated it with access to the gold tools (FP2). DEC-4 keeps the model-card instruction for both embedders.
4. **Catalog size.** Confirmed by WS-A's audit (`docs/data_audit.md` Q1): 44,453 tools and 7,961 queries, not the 43,215 and 7,615 in `PLAN.md`. The team decides whether to correct `PLAN.md`. Tool-REX's Table 2 was computed on the released data, so the gate compares like with like.
6. **Query instructions in the data.** Every ToolRet query has an `instruction` field (`docs/data_audit.md`), and FP2 says not to use them. S-1 drops it; the replication reads it from the raw query files (`retrieval.load_toolret_instructions`, `raw/toolret/queries/` at the pinned revision). Resolved with Q3.
7. **ToolEQ is not released** (`docs/data_audit.md` Q4). Until it is, G(q) is the labeled tool only, so `--gold gq` and `--gold toolret` give the same numbers.
5. **Expanded document format (DEC-7, WS-A).** In Tool-REX-Tools, `documentation` is the original JSON object with an extra top-level `"tool_profile"` key (`function`, `tags`, `when_to_use`, `limitation`). For 11 tools it is a JSON string that itself contains JSON (encoded twice). Our `dfull` must reproduce this text for Part 2.

## 5. Our results

The gate uses `--gold toolret` (ToolRet labels only, as in the paper). The study's metrics use `--gold gq` (G(q) = labels + ToolEQ; the same while ToolEQ is unreleased). Commands (BM25 and dense retrievers always run as separate commands: on macOS the JVM and FAISS cannot share a process):

```bash
# needs the raw ToolRet queries for the -inst retrievers (README, "Get the raw data")
odtr retrieval build --retriever bm25s --retriever bm25s-inst --view d0 --view dfull   # CPU, ~1 min
odtr retrieval evaluate --retriever bm25s-inst --view d0 --gold toolret --out "$ODTR_DATA_ROOT/metrics/bm25s-inst_d0.json"
odtr retrieval build --retriever qwen3-emb-inst --view d0 --view dfull                 # GPU: §8
```

The numbers to compare are `macro_tasks` (Avg.) and `tasks/{category}` in the JSON.

### E-B1 Part 1 (`d0`), 2026-12-05

All 7,960 queries, `--gold toolret`, task-averaged as Tool-REX (§3). nDCG@10 / Recall@10, in points; Δ is ours minus Tool-REX's Table 2 (§2). Gate: |Δ| ≤ 1.

| Retriever (setting) | Web | Code | Customized | Avg. | Δ Avg. |
|---|---|---|---|---|---|
| **`bm25s-inst`** (Tool-REX's: bm25s, per-query instruction) | 26.36 / 34.22 | 41.90 / 56.49 | 41.16 / 48.60 | 36.47 / 46.44 | **+0.1 / +0.0** |
| `bm25s` (bm25s, no instruction) | 19.05 / 24.74 | 21.21 / 28.23 | 26.76 / 32.38 | 22.34 / 28.45 | −14.1 / −17.9 |
| `bm25` (study: Pyserini, no instruction) | 21.93 / 28.73 | 21.08 / 27.34 | 24.72 / 30.23 | 22.58 / 28.77 | −13.8 / −17.6 |
| `qwen3-emb` (study: model-card instruction) | 30.10 / 38.78 | 28.60 / 40.18 | 28.59 / 34.35 | 29.10 / 37.77 | −14.0 / −15.0 |
| **`qwen3-emb-inst`** (Tool-REX's `is_inst`: Qwen3, per-query instruction) | 38.03 / 45.82 | 48.66 / 62.55 | 42.53 / 49.87 | 43.08 / 52.75 | **−0.1 / −0.1** |

- `bm25s-inst` is within 0.2 points of Tool-REX in every cell, so the **BM25 part of the gate passes in Tool-REX's setting**. Their numbers depend on the instruction: without it the same library loses 14 points of nDCG@10.
- Pyserini and bm25s agree without the instruction (22.6 against 22.3), so the library choice moves the study's BM25 by less than a point at this level.
- `qwen3-emb-inst` is within 0.4 points of Tool-REX in every cell (largest: Web Recall@10, −0.35), so the **Qwen3 part of the gate passes** too (2026-12-09; Delta job 25071723, queries re-encoded against `qwen3-emb`'s document embeddings). Qwen3 without the instruction is 14 points below the paper, the size of the BM25 instruction effect: the instruction explains both gaps.
- Micro averages (per query) give different numbers (§5 tables below); only the task averages match.

### E-B1 Part 2 (`dfull`), 2026-12-05 (BM25) and 2026-12-09 (Qwen3, Tool-Embed)

Same settings as Part 1. Each "ours" row is followed by Tool-REX's (§2).

| Retriever | Web | Code | Customized | Avg. | Δ Avg. |
|---|---|---|---|---|---|
| `bm25s-inst` | 30.81 / 38.48 | 45.14 / 58.51 | 43.94 / 49.93 | 39.96 / 48.97 | +0.6 / +0.8 |
| Tool-REX BM25s | 28.46 / 35.85 | 45.16 / 58.59 | 44.43 / 50.08 | 39.35 / 48.17 | |
| **`qwen3-emb-inst`** | 38.79 / 46.88 | 48.74 / 62.87 | 42.24 / 48.72 | 43.26 / 52.82 | **−0.0 / −0.1** |
| Tool-REX Qwen3-Embedding-0.6B | 38.87 / 47.24 | 48.62 / 62.72 | 42.40 / 48.71 | 43.30 / 52.89 | |
| **`tool-embed-inst`** (Tool-REX's `is_inst`: Tool-Embed, per-query instruction) | 42.72 / 53.58 | 50.01 / 64.41 | 51.93 / 60.14 | 48.22 / 59.38 | **+0.1 / +0.2** |
| `tool-embed` (study: stored prompt, no per-query instruction; not comparable) | 32.06 / 41.93 | 21.78 / 31.05 | 37.91 / 45.70 | 30.58 / 39.56 | −17.5 / −19.6 |
| Tool-REX Tool-Embed-0.6B | 42.41 / 53.07 | 49.89 / 64.11 | 51.99 / 60.29 | 48.10 / 59.16 | |

**Qwen3 passes Part 2**: within 0.4 points in every cell (largest: Web Recall@10, −0.36; Delta job 25110066). **Tool-Embed passes Part 2**: within 0.6 points in every cell (largest: Web Recall@10, +0.51; Delta job 25140136, 2026-12-09, queries re-encoded against `tool-embed`'s document embeddings). Its study-setting row is 17.5 points lower, like Qwen3 and BM25 without the instruction (14 points). Matching with last-token pooling and 8,192 tokens also means Tool-REX's Tool-Embed row did not depend on its generic HF-name code path (first-token pooling, 2,048 tokens; §3), or that path gives the same result.

The job logs for Tool-Embed show `lm_head.weight | UNEXPECTED` when the model loads: the checkpoint stores a language-model head that an embedding model does not use. It appears in all six Tool-Embed jobs (the five study views and `tool-embed-inst`) and does not affect the embeddings.

BM25:

Web is 2.3 / 2.6 points high: **outside tolerance**; Code and Customized are within 0.5. Checked 2026-12-06:
- Tool-REX-Tools has a single data upload (`ce8f8215…`, 2026-01-17; `89a6d1eb…` only edits the README), and `Lux1997/Tool-DE-Tools` redirects to the same repository. So the expanded documents behind the paper's numbers (October 2025) are not published, and the gap cannot be traced from our side.
- Our `dfull` is byte-identical to the released `documentation` text, which is what Tool-REX's code indexes (`get_doc_text`), including the 11 documents encoded twice (§4, Q5). The difference is therefore in their data or code at the time of the paper, not in our view.
- Qwen3 and Tool-Embed both match on Web with the same released documents (above). This fits the explanation, but does not prove it: both barely respond to the Tool-REX fields (E-B2, below), so changed expansions would hardly move them, while BM25 gains about 4 points on Web from them.
- **Proposed (team decides, `PLAN.md` Phase 4 GATE):** record Part 2 for BM25 as passing on Code and Customized and explained on Web (a later release of the expansions), and say so in the paper.

### FP3: BM25 on the static index views (2026-11-19)

All 7,960 queries, `--gold toolret` (ToolEQ is empty, so `gq` gives the same numbers). Pyserini BM25 with default parameters, so not comparable to Tool-REX's bm25s row (§3). Summaries are in `$ODTR_DATA_ROOT/metrics/bm25_{view}.json`.

| View | nDCG@10 | Recall@10 | MRR@10 | nDCG@10 Web / Code / Customized | Mean of categories (nDCG@10) |
|---|---|---|---|---|---|
| `d0` | 0.279 | 0.357 | 0.290 | 0.304 / 0.251 / 0.192 | 0.249 |
| `d0_func` | 0.302 | 0.384 | 0.318 | 0.332 / 0.259 / 0.221 | 0.271 |
| `d0_tags` | 0.302 | 0.386 | 0.317 | 0.332 / 0.255 / 0.224 | 0.270 |
| `d0_whenlim` | 0.282 | 0.365 | 0.292 | 0.305 / 0.270 / 0.180 | 0.252 |
| `dfull` | 0.308 | 0.396 | 0.324 | 0.340 / 0.261 / 0.225 | 0.275 |

### FP3: Qwen3-Embedding-0.6B on the static index views (2026-11-28)

All 7,960 queries, `--gold toolret`. The FP3 pilot settings in §6 (fp32, query instruction pending DEC-4, max sequence length 8192). Embedded on NCSA Delta (one NVIDIA A40 per view, Slurm jobs 24730754–24730758, about 12–15 minutes per view) and evaluated on a Mac from the returned caches. Not a replication (§3, DEC-4). Summaries are in `$ODTR_DATA_ROOT/metrics/qwen3-emb_{view}.json`.

| View | nDCG@10 | Recall@10 | MRR@10 | nDCG@10 Web / Code / Customized | Mean of categories (nDCG@10) |
|---|---|---|---|---|---|
| `d0` | 0.404 | 0.507 | 0.425 | 0.440 / 0.355 / 0.296 | 0.364 |
| `d0_func` | 0.404 | 0.507 | 0.428 | 0.441 / 0.355 / 0.296 | 0.364 |
| `d0_tags` | 0.402 | 0.503 | 0.424 | 0.439 / 0.351 / 0.296 | 0.362 |
| `d0_whenlim` | 0.402 | 0.507 | 0.423 | 0.437 / 0.358 / 0.293 | 0.363 |
| `dfull` | 0.401 | 0.505 | 0.424 | 0.436 / 0.357 / 0.292 | 0.362 |

The Tool-REX fields raise BM25's nDCG@10 by up to 0.029 (`d0` to `dfull`), but leave Qwen3's within 0.003. The rankings do change: on average `dfull` shares 8.3 of its top 10 tools with `d0`, and 13% of queries (1,022 of 7,960) keep the same top-10 set. This agrees in direction with Tool-REX's own Qwen3 rows (§2), where `d0` to `dfull` changes each metric by at most about 1.5 points, some up and some down. The absolute numbers are checked in the replication gate after FP3.

The logs show a tokenizer warning for tools longer than 8,192 tokens (longest about 11,900). It comes from measuring lengths for batching; the model truncates each tool at 8,192 tokens, as configured.

### E-B2 on the static index views (2026-12-06)

`odtr retrieval compare` (study setting: `--gold gq`, all 7,960 queries, micro average). Mean with a 95% percentile CI from 10,000 paired bootstrap resamples over queries (seed `global_seed`), the paired delta against `d0` with its CI, and the queries fixed / broken at retrieval (some gold tool in the top 10: missed by `d0` and found by the view, or the reverse). Recall@10 counts the share of gold tools found, so it is not the fixed-minus-broken count. JSON: `$ODTR_DATA_ROOT/metrics/e-b2_static_views.json`. Tool-Embed and the generated views are in the sections below. `d_errfb` was cut from FP4 (DEC-15), so it has no E-B2 row.

| BM25 | Recall@10 [95% CI] | Δ vs `d0` [95% CI] | fixed / broken |
|---|---|---|---|
| `d0` | 0.357 [0.347, 0.367] | baseline | |
| `d0_func` | 0.384 [0.374, 0.393] | +0.026 [+0.023, +0.030] | 367 / 87 |
| `d0_tags` | 0.386 [0.377, 0.396] | +0.029 [+0.025, +0.034] | 408 / 95 |
| `d0_whenlim` | 0.365 [0.355, 0.374] | +0.008 [+0.004, +0.012] | 300 / 160 |
| `dfull` | 0.396 [0.386, 0.405] | +0.039 [+0.034, +0.044] | 578 / 151 |

| Qwen3-Embedding-0.6B | Recall@10 [95% CI] | Δ vs `d0` [95% CI] | fixed / broken |
|---|---|---|---|
| `d0` | 0.507 [0.497, 0.517] | baseline | |
| `d0_func` | 0.507 [0.497, 0.517] | +0.000 [−0.003, +0.003] | 129 / 128 |
| `d0_tags` | 0.503 [0.494, 0.513] | −0.003 [−0.006, −0.001] | 87 / 111 |
| `d0_whenlim` | 0.507 [0.497, 0.517] | +0.000 [−0.002, +0.003] | 84 / 77 |
| `dfull` | 0.505 [0.495, 0.515] | −0.002 [−0.005, +0.002] | 162 / 162 |

| Tool-Embed-0.6B | Recall@10 [95% CI] | Δ vs `d0` [95% CI] | fixed / broken |
|---|---|---|---|
| `d0` | 0.506 [0.497, 0.516] | baseline | |
| `d0_func` | 0.509 [0.499, 0.519] | +0.003 [+0.000, +0.005] | 88 / 61 |
| `d0_tags` | 0.508 [0.498, 0.518] | +0.002 [−0.001, +0.004] | 73 / 56 |
| `d0_whenlim` | 0.508 [0.498, 0.518] | +0.001 [−0.001, +0.003] | 58 / 41 |
| `dfull` | 0.514 [0.504, 0.523] | +0.007 [+0.004, +0.010] | 125 / 57 |

Tool-Embed added 2026-12-09 (Delta jobs 25071750–25071754; the BM25 and Qwen3 numbers reran identically). Its nDCG@10: `d0` 0.395, deltas +0.004 (`d0_func`), +0.001 (`d0_tags`), +0.001 (`d0_whenlim`), +0.005 (`dfull`).

nDCG@10 deltas: BM25 +0.023 (`d0_func`), +0.023 (`d0_tags`), +0.003 (`d0_whenlim`), +0.030 (`dfull`), all CIs above or at 0; Qwen3 within ±0.003, with `d0_tags` (−0.002) and `dfull` (−0.003) just below 0. So for the static views the H1 retrieval side holds for BM25 (every Tool-REX field helps, the full expansion most), while the general dense retriever is indifferent to them: the views reshuffle about 2–4% of its hits in both directions. Tool-Embed, trained on expanded documents, gains only a little from them (`dfull` +0.007 Recall@10, CI above 0; 125 fixed against 57 broken). In the study setting (no per-query instruction) it is level with Qwen3 overall (Recall@10 0.506 against 0.507 on `d0`).

### E-B2 on the generated views (from 2026-12-10)

Same method as above (`--gold gq`, all 7,960 queries, 10,000 paired bootstrap resamples, delta against `d0`). Each view is the full-catalog file from WS-A's generation on Delta (DEC-5: Qwen3-8B, `max_tokens` 1024, `d0` fallback). The view hash is recorded in each `indexes/{retriever}/{view}/source.json`.

- **`dcon`** (received 2026-12-10, `sha256:a4fccb67bbf0ef8873a84e5446243dd2bcc61cb6c2bfc61bfba4ef282690cfa5`): 44,453 tools, the same IDs, names and order as `d0`. 5 tools (`webtools_music_tool_7/8/12/22/31`) carry their `d0` text: their documentation is longer than the generator's context (DEC-5 exception, 2026-12-10).

`dcon`, each retriever against its own `d0` (BM25 2026-12-10; Qwen3 and Tool-Embed 2026-12-11, Delta jobs 25172922 and 25172925, same settings as the static views):

| Retriever | `d0` Recall@10 | `dcon` Recall@10 [95% CI] | Δ vs `d0` [95% CI] | fixed / broken |
|---|---|---|---|---|
| BM25 | 0.357 | 0.347 [0.338, 0.356] | −0.010 [−0.016, −0.004] | 411 / 439 |
| Qwen3-Embedding-0.6B | 0.507 | 0.490 [0.480, 0.500] | −0.017 [−0.021, −0.012] | 200 / 307 |
| Tool-Embed-0.6B | 0.506 | 0.503 [0.493, 0.513] | −0.003 [−0.008, +0.001] | 277 / 291 |

nDCG@10 deltas: BM25 −0.009 [−0.014, −0.005], Qwen3 −0.016 [−0.020, −0.013], Tool-Embed +0.001 [−0.002, +0.005].

- **The concise description costs BM25 and Qwen3, not Tool-Embed.** BM25 matches words, and `dcon` drops most of them (median 464 characters). The opposite of the Tool-REX fields (`dfull` +0.039).
- **Qwen3 loses more than BM25,** although it was indifferent to the Tool-REX fields (±0.003). So the general embedder does not need the extra fields, but it does use the detail in the original documentation that `dcon` leaves out.
- **Tool-Embed is flat** on `dcon`, as on the static views.
- The changes are large in both directions for every retriever: 507–850 queries (6–11%) gain or lose a gold tool in the top 10.
- Tool-REX's task averages (`--gold toolret`), nDCG@10 / Recall@10, `d0` → `dcon`: BM25 22.6 / 28.8 → 17.9 / 23.2; Qwen3 29.1 / 37.8 → 27.4 / 35.1; Tool-Embed 30.1 / 38.6 → 29.6 / 38.3.
- The embedding logs show the tokenizer length warning for the 5 fallback tools (`d0` text up to about 46,000 tokens), which are truncated at 8,192 as configured.

- **`d0_queries`** (received 2026-12-11, `sha256:6b784a13014d2fa656ae69d97156a628dfd5543fa37e9f4ed5c1c406a718a1db`): 44,453 tools, the same IDs, names and order as `d0`. 84 tools carry their `d0` text (DEC-5: 73 cut at 1,024 tokens, 6 unparsed, 5 longer than the generator's context).

| Retriever | `d0` Recall@10 | `d0_queries` Recall@10 [95% CI] | Δ vs `d0` [95% CI] | fixed / broken |
|---|---|---|---|---|
| BM25 | 0.357 | 0.433 [0.423, 0.443] | +0.076 [+0.069, +0.083] | 1,018 / 284 |
| Qwen3-Embedding-0.6B | 0.507 | 0.500 [0.491, 0.510] | −0.006 [−0.011, −0.002] | 253 / 262 |
| Tool-Embed-0.6B | 0.506 | 0.532 [0.522, 0.542] | +0.025 [+0.021, +0.030] | 348 / 121 |

BM25 2026-12-11; Qwen3 and Tool-Embed 2026-12-11, Delta jobs 25185842 and 25185844, same settings as the static views. nDCG@10 deltas: BM25 +0.063 [+0.057, +0.068], Qwen3 −0.005 [−0.009, −0.002], Tool-Embed +0.020 [+0.017, +0.023].

- **Example queries help BM25 the most of any view,** about twice the full Tool-REX expansion (`dfull` +0.039): they add the words users type.
- **They are the first view that clearly helps Tool-Embed** (+0.025, more than three times its `dfull` gain of +0.007).
- **Qwen3 is about level,** slightly below `d0` on Recall@10 in the study's micro average. Tool-REX's task averages move the other way for nDCG@10 (29.1 → 29.6), so the change is small either way.
- Tool-REX's task averages (`--gold toolret`), nDCG@10 / Recall@10, `d0` → `d0_queries`: BM25 22.6 / 28.8 → 26.4 / 33.8; Qwen3 29.1 / 37.8 → 29.6 / 37.4; Tool-Embed 30.1 / 38.6 → 32.2 / 41.7.

`d_errfb` was cut from FP4 (DEC-15, 2026-12-13): its generation could not finish in the Delta queue, so it is not indexed and E-B2 is complete with the seven index views above.

## 6. FP3 pilot retrieval settings

Not reported as a replication. These settings are recorded so they can be checked against the pools rebuilt after the gate.

| Setting | Pilot value | Where |
|---|---|---|
| BM25 | Pyserini, default parameters (needs JDK 21) | `configs/base.yaml` `retrieval.retrievers.bm25` |
| Dense retriever | Qwen3-Embedding-0.6B at `97b0c614…`, fp32, sentence-transformers 6.3.0 | `configs/models.yaml` |
| Query instruction | `Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:` (pending DEC-4); documents get none | `configs/base.yaml` |
| Max sequence length | 8192 (Tool-REX's Qwen3 path; model default 32768) | `configs/base.yaml` |
| Oracle and split pools | `qwen3-emb` `d0` ranking (proposed DEC-3); dev only | `odtr pools build --split dev` |
| Index views | `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull` | |
| Short BM25 rankings | Lucene returns only tools sharing a term with the query. On `d0`, 16 of 7,960 queries get fewer than 100 hits, 5 fewer than 10, and one (`metatool_which_query_150`) none; one dev query is affected (`toolbench_sam_query_121`, 4 hits). The rest of the ranking is the remaining tools at their true BM25 score of 0, in `tool_id` order (a tie-break independent of the gold labels) | `retrieval.fill_zero_scores` |
| Dense batching | At most 16 texts and 16,384 padded tokens per batch (`max_batch_tokens`), longest first. Memory only: on a 64-text sample the embeddings equal plain batching exactly (max difference 0.0) | `configs/base.yaml` |

Real data (2026-11-19): the splits manifest was `sha256:e8fdd0d5…` on macOS and `a206f565…` on Windows: same content, different line endings. Fixed on main (PR #9, `contracts.write_jsonl` now writes LF); with the `pilot` split added the manifest is `sha256:4001767e…` (rebuilt 2026-11-23; `dev.jsonl` unchanged byte for byte).

### Status (2026-11-28)

| Step | Status |
|---|---|
| BM25 caches, five static index views | Done; metrics in §5 |
| BM25 dev retrieved pools | Done; exported to `results/pilot/data/pools/retrieved/bm25/` (5 files, 300 queries each) |
| Qwen3 embeddings, all five static index views | Done on NCSA Delta (WS-C, 2026-11-28); metrics in §5 |
| Qwen3 dev retrieved pools | Done; exported to `results/pilot/data/pools/retrieved/qwen3-emb/` (5 files, 300 queries each) |
| Oracle pools (dev) | Frozen from `qwen3-emb` `d0`, `sha256:3775393ad4bb28f4f0540eaff42f8338d76a9bcac5991a926681450b8ebc243e`; exported to `results/pilot/data/pools/oracle/`; injection rates in §7 |
| Pilot tool list | v2: 683 tools from the 11 dev pool files (5 BM25, 5 Qwen3, oracle); a superset of v1 (424), so 259 new tools |

Pilot queries whose labeled tool is in the retrieved top 10 (from the exported pools):

| Retriever | `d0` | `d0_func` | `d0_tags` | `d0_whenlim` | `dfull` |
|---|---|---|---|---|---|
| BM25 | 11/30 | 12/30 | 12/30 | 11/30 | 12/30 |
| Qwen3 | 12/30 | 13/30 | 12/30 | 12/30 | 13/30 |

In the oracle pools the gold tool is injected for the other 18 of 30 pilot queries (those outside Qwen3 `d0`'s top 10).

Order of commands (BM25 and dense always as separate commands: on macOS the JVM and FAISS cannot share a process):

```bash
make data views
odtr retrieval build --retriever bm25 \
  --view d0 --view d0_func --view d0_tags --view d0_whenlim --view dfull
odtr retrieval evaluate --retriever bm25 --view d0 --gold toolret   # per view
odtr pools build-retrieved --split dev
odtr pools pilot-tools                                   # -> results/pilot/pilot_tools.json (WS-A)
odtr pools export                                        # retrieved pools only until the oracle exists
# once the Qwen3 caches exist (data/cache/qwen3-emb/{view}.parquet, five views):
odtr pools build-retrieved --split dev
odtr pools build-oracle --split dev                      # freezes the oracle (Rule 2)
odtr pools pilot-tools && odtr pools export && odtr pools report   # report -> §7
```

### Running the Qwen3 embeddings on a GPU (NCSA Delta)

All five static index views get Qwen3 rankings: `d0`, `d0_func`, `d0_tags`, `d0_whenlim`, `dfull`. The pools need only the ranking caches, `cache/qwen3-emb/{view}.parquet` (top 100 tools for each of 7,960 queries, about 6 MB each), not the embeddings. One person runs this step and sends the caches back to WS-B.

**Settings: leave every setting as committed.** Precision fp32 (`configs/models.yaml`, the pinned setting); batch size 16, at most 16,384 padded tokens per batch, max sequence length 8192 (`configs/base.yaml`). In fp32 the 0.6B model's weights take 2.4 GB, so any Delta GPU holds it easily, and batching affects only speed. Keeping the committed values means each `indexes/qwen3-emb/{view}/source.json` records exactly the settings in the repo, which WS-B checks on receipt. Do not change precision to bf16: it was only a workaround for a 4 GB laptop card, and it would be a team decision.

**No Java needed.** Pyserini (and the JVM) is imported only inside BM25 search; the dense path never loads it (`tests/test_retrieval.py::test_dense_path_never_loads_java`). Installing needs no JDK either: `uv.lock` has prebuilt Linux wheels for `pyjnius`, `faiss-cpu` and `torch`.

**Access.** Delta is reached only by SSH, with a Duo approval at every connection. So the run is a batch job: one session to set up and `sbatch`, after which the job runs without anyone logged in, and one later session to collect a single archive. Each `ssh`, `scp` or `rsync` asks for Duo again, so bundle everything into one transfer.

**Once, on the login node** (compute nodes may have no internet):

```bash
# uv, if `uv --version` fails: curl -LsSf https://astral.sh/uv/install.sh | sh
export UV_CACHE_DIR=<project or scratch dir>/uv-cache   # torch + CUDA wheels are several GB
git clone https://github.com/akshayrathod205/one-description-two-readers.git   # private: needs GitHub auth
cd one-description-two-readers                          # at main
uv sync --extra retrieval                               # Python 3.12 is fetched by uv if missing
export ODTR_DATA_ROOT=$PWD/data                         # or a project/scratch directory;
echo "ODTR_DATA_ROOT=$ODTR_DATA_ROOT" > .env           # export it again in each new session
export HF_HOME=<project or scratch dir>/hf              # the home quota is small
uv run python -c "from huggingface_hub import snapshot_download; \
  snapshot_download('Qwen/Qwen3-Embedding-0.6B', revision='97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3')"
```

Then the data, either way:
- rebuild it: raw data as in the README ("Get the raw data"), then `make data views`; or
- copy WS-B's `data/processed/` (34 MB) and `data/views/` (64 MB). Either should give the same files; the hashes below check that.

Check the inputs match WS-B's before running (first 12 hex digits of SHA-256):

| File | SHA-256 |
|---|---|
| `processed/queries.parquet` | `6fc1bff5426b` |
| `views/d0.parquet` | `7a9d4c06de59` |
| `views/d0_func.parquet` | `23c4fd44b261` |
| `views/d0_tags.parquet` | `8e41103c143c` |
| `views/d0_whenlim.parquet` | `ddd5869b8121` |
| `views/dfull.parquet` | `b65d6f80287c` |

```bash
cd "$ODTR_DATA_ROOT" && sha256sum processed/queries.parquet views/{d0,d0_func,d0_tags,d0_whenlim,dfull}.parquet | awk '{print substr($1, 1, 12), $2}'
```

**The job.** One command for all five views. The `#SBATCH` lines are a template: fill in the allocation and partition and check them against Delta's documentation. On a GPU node, the first thing to confirm is that torch sees the GPU; the `torch` 2.15 Linux wheels use CUDA 13, so the node's driver must support it.

```bash
#!/bin/bash
#SBATCH --job-name=odtr-qwen3-emb
#SBATCH --account=<allocation>
#SBATCH --partition=<NVIDIA GPU partition>
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=32g
#SBATCH --time=02:00:00
#SBATCH --output=qwen3-emb-%j.log
cd <repo>
export HF_HOME=<same as above> UV_CACHE_DIR=<same as above> HF_HUB_OFFLINE=1
export ODTR_DATA_ROOT=<same as above>               # odtr reads the variable, not .env
uv run --extra retrieval python -c "import torch; assert torch.cuda.is_available(), 'no GPU'; print(torch.cuda.get_device_name(0), torch.version.cuda)"
uv run --extra retrieval odtr retrieval build --retriever qwen3-emb \
  --view d0 --view d0_func --view d0_tags --view d0_whenlim --view dfull
```

Use an NVIDIA partition: the torch wheels are CUDA builds and will not use AMD GPUs. The log should show `encoder: Qwen/Qwen3-Embedding-0.6B on cuda:0, fp32` once per view, then progress every 50 batches (longest tools first, so the first estimates are pessimistic), then `cache qwen3-emb/{view}: 7960 queries x top 100`. If it says `on cpu`, stop the job: it fell back to the CPU. The two-hour limit is a generous guess; on a data-center GPU each view should take minutes (not yet measured). For comparison, the M4 Mac (16 GB) needs about 1.5–2.5 hours per view. A job that stops partway can simply be resubmitted: views already finished have their document embeddings saved (`indexes/qwen3-emb/{view}/doc_embeddings.npy`), so only their queries are re-encoded; the interrupted view starts over.

**Send back** to WS-B (`$ODTR_DATA_ROOT`-relative), about 30 MB in all:
- `cache/qwen3-emb/{d0,d0_func,d0_tags,d0_whenlim,dfull}.parquet`;
- `indexes/qwen3-emb/*/source.json` (required: it records the view hash, model and settings used);
- the job log.

Not the `doc_embeddings.npy` files (about 180 MB per view); they are not needed for the pools. One archive, fetched in one transfer (one Duo prompt):

```bash
# on Delta, after the job:
cd "$ODTR_DATA_ROOT" && tar czf ~/qwen3-emb-out.tgz cache/qwen3-emb indexes/qwen3-emb/*/source.json \
  -C <directory you ran sbatch from> qwen3-emb-<jobid>.log
# on your own machine:
scp <user>@<Delta login host>:qwen3-emb-out.tgz .
```

WS-B then runs on its own machine (no GPU needed), and opens a PR:

```bash
# copy the files into $ODTR_DATA_ROOT; compare each source.json view_sha256 with the table above
odtr retrieval evaluate --retriever qwen3-emb --view d0 --gold toolret     # per view; metrics -> §5
odtr pools build-retrieved --split dev                   # runs validate_cache on each cache
odtr pools build-oracle --split dev                      # freezes the oracle (Rule 2)
odtr pools pilot-tools && odtr pools export && odtr pools report   # v2 list to WS-A; report -> §7
```

## 7. Oracle pools: gold-injection rate per category

From `qwen3-emb` `d0` (DEC-3). Table from `odtr pools report`. "Gold injected" means the labeled tool was not in Qwen3's `d0` top 10 and replaced the tenth candidate.

- **dev** (FP3): frozen 2026-11-29T02:34:46Z, manifest `sha256:3775393ad4bb28f4f0540eaff42f8338d76a9bcac5991a926681450b8ebc243e`.
- **test** (FP4, HO-6): added 2026-12-06T01:40:44Z with `odtr pools build-oracle --split test`. The new manifest is **`sha256:66074147706914dd0799a60f0887f8007ad4d9341c769a25647d4d22b04d5cc2`**; it lists `dev.jsonl` with the same hash as before (`e6af2401…`, the file is unchanged) and records the dev freeze under `extends` (`pools.extend_manifest`). The runner reads both splits from this one directory and checks this manifest. DEC-4 kept the Qwen3 query instruction, so no Qwen3 cache was rebuilt first.
- Test retrieved pools: BM25 and Qwen3 on the five static index views, 600 queries each, built from the same caches as dev. All 22 pool files validate (`odtr pools validate`).
- Tool-Embed retrieved pools (2026-12-09, HO-8 in part): the five static index views, dev (300) and test (600). With them, all 32 pool files validate.
- BM25 retrieved pools on `dcon` (2026-12-10, HO-8 in part), dev (300) and test (600): 34 pool files validate. The earlier files are byte-identical.
- Qwen3 and Tool-Embed retrieved pools on `dcon` (2026-12-11), dev and test: all three `dcon` pool sets are done; 38 pool files validate.
- BM25 retrieved pools on `d0_queries` (2026-12-11), dev and test: 40 pool files validate.
- Qwen3 and Tool-Embed retrieved pools on `d0_queries` (2026-12-11), dev and test: 44 pool files validate. **Every index view now has pools for all three retrievers (HO-8 complete).** With `d_errfb` cut (DEC-15), this covers all 21 `unified` cells per selector in the FP4 blocks. Committed under `results/pilot/data/pools/`, where `make pilot-inputs` and the Delta jobs read them.

| Split | Group | Pools | Gold injected | Rate |
|---|---|---|---|---|
| dev | all | 300 | 171 | 57.0% |
| dev | code | 100 | 60 | 60.0% |
| dev | customized | 100 | 65 | 65.0% |
| dev | web | 100 | 46 | 46.0% |
| test | all | 600 | 321 | 53.5% |
| test | code | 200 | 106 | 53.0% |
| test | customized | 200 | 140 | 70.0% |
| test | web | 200 | 75 | 37.5% |

## 8. FP4 indexing: commands (code complete, 2026-12-06)

What still needs a GPU is run on NCSA Delta by Akshay (only he can log in). Every job is under one hour (`TEAM.md` §3). The Delta scripts belong to WS-C and take any dense retriever and views (`submit.sh embed <retriever> [views]`, `docs/serving.md` §9); the by-hand steps below do the same. Each step writes `cache/{retriever}/{view}.parquet` and `indexes/{retriever}/{view}/source.json`; send both back, and the job log.

| Step | Retriever and views | Where | Cost |
|---|---|---|---|
| E-B1 Part 1 and 2, Qwen3 | `qwen3-emb-inst`, `d0` and `dfull` | Delta (queries only: reuses `indexes/qwen3-emb/{view}/doc_embeddings.npy` if still there) | done 2026-12-07/08 (jobs 25071723, 25110066) |
| Tool-Embed, static views (Mon 7) | `tool-embed`, `d0 d0_func d0_tags d0_whenlim dfull` | Delta, one job per view | done 2026-12-08 (jobs 25071750–25071754) |
| E-B1 Part 2, Tool-Embed | `tool-embed-inst`, `dfull` | Delta (queries only: reuses `indexes/tool-embed/dfull/doc_embeddings.npy`) | done 2026-12-09 (job 25140136, about 2 minutes of encoding) |
| Generated views (Tue 8, after HO-7) | `qwen3-emb` and `tool-embed`, `d0_queries dcon` | Delta, right after generation (the full views are made there) | ~0.5 GPU-hours |
| Generated views, BM25 (Tue 8) | `bm25`, `d0_queries dcon` | WS-B's Mac (Pyserini needs JDK 21, which `setup.sh` does not install on Delta): Akshay sends `views/d0_queries.parquet` and `views/dcon.parquet` | CPU, minutes |
| `d_errfb` | all three, `d_errfb` | cut from FP4 (DEC-15, 2026-12-13); not run | — |

On Delta, by hand (after `source scripts/delta/env.sh`, in a job on one A40; `HF_HUB_OFFLINE=1` in the job, so download first on the login node):

```bash
# login node, once: Tool-Embed at its pinned revision, and the raw ToolRet queries (E-B1 only)
uv run --no-sync python -c "
from huggingface_hub import snapshot_download
from odtr.config import load_models
e = load_models()['embedders']['tool-embed-0.6b']
print(snapshot_download(e['model_id'], revision=e['revision']))
snapshot_download('mangopy/ToolRet-Queries', repo_type='dataset',
                  revision='b8c76ad3349ff17497b6bdb28bb5b8f61a0f6445',
                  local_dir='$ODTR_DATA_ROOT/raw/toolret/queries')"
# in the job: one retriever, the views of that job
uv run --no-sync odtr retrieval build --retriever qwen3-emb-inst --view d0 --view dfull
uv run --no-sync odtr retrieval build --retriever tool-embed --view d0      # one view per job
# or with WS-C's scripts (they read the retriever from configs/base.yaml):
bash scripts/delta/submit.sh embed tool-embed-inst dfull
```

The log must show `encoder: <model> on cuda:0, fp32` per view. On the Mac, once the archives are back:

```bash
odtr retrieval evaluate --retriever qwen3-emb-inst --view d0 --gold toolret --out "$ODTR_DATA_ROOT/metrics/qwen3-emb-inst_d0.json"
odtr retrieval evaluate --retriever tool-embed --view dfull --gold toolret --out "$ODTR_DATA_ROOT/metrics/tool-embed_dfull.json"
odtr retrieval evaluate --retriever tool-embed-inst --view dfull --gold toolret --out "$ODTR_DATA_ROOT/metrics/tool-embed-inst_dfull.json"
odtr retrieval build --retriever bm25 --view d0_queries --view dcon       # generated views, Mac
odtr retrieval compare --retriever bm25 --retriever qwen3-emb --retriever tool-embed --out "$ODTR_DATA_ROOT/metrics/e-b2.json"   # E-B2
odtr pools build-retrieved --split dev --split test                         # skips E-B1-only caches
odtr pools validate && odtr pools export --split dev --split test           # commit results/pilot/data/pools/
```
