# Replication of Tool-REX retrieval numbers (E-B1)

Owner: WS-B. This file holds the reported numbers we must match (`PLAN.md` Phase 4 gate), the retrieval setup they came from, our results, and the oracle-pool gold-injection rates (Phase 5).

**Gate.** Our Recall@10 and nDCG@10 must be within 1 point of the reported value for every retriever the paper reports. Part 1 is `d0` and unblocks the oracle pools. Part 2 is `dfull` and is required before the pilot. If a value is outside tolerance, stop and report it. Nothing is tuned to close a gap without team approval.

Status: **not run; deferred until after FP3** (`PLAN.md` Phase 4, FP3 sprint note). The FP3 pilot pools are built without the gate, and the FP3 report says the replication is pending. After the gate passes, the pilot pools are compared with rebuilt pools (M4). The gate still needs WS-A's real data (HO-2, HO-3) and the open questions in §4.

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
| BM25 | **bm25s 0.2.5**, `BM25()` defaults: k1 = 1.5, b = 0.75, method "lucene"; `bm25s.tokenize(..., stopwords="en")`, no stemmer (`example/eval-BM25.py` L120-121, L141). The paper (p. 5) also names BM25s | **Pyserini** LuceneSearcher with default parameters (`PLAN.md` §2): k1 = 0.9, b = 0.4, Porter stemming. **Different; see §4, Q1** |
| BM25 query | `instruction + " " + query` when `is_inst` (eval-BM25.py L136-139, L177 sets `is_inst = True`) | query text only |
| Dense, Qwen3 branch | for local checkpoint paths: left padding; `Instruct: {task}\nQuery:{query}` with task "Given a web search query, retrieve relevant passages that answer the query" (or the item's own instruction when `is_inst`); max_length 8192; last-token pooling; L2 normalization; documents get no instruction (`tool_de/eval.py` L33-46, L86-103, L139-144) | sentence-transformers with each model's stored modules (last-token pooling plus Normalize, left padding); query instruction per DEC-4; documents get no instruction |
| Dense, HF model names | names such as `Qwen/Qwen3-Embedding-0.6B` miss the branch above and fall back to first-token (BOS) pooling, a 2048-token limit and a `"Instruct: \nQuery: "` prefix (`tool_de/encode.py` L35-51, L78, L97; `eval.py` L123, L246-248) | not replicated. We think it is unintended, but we can't confirm that |
| Index | FAISS `index_factory(dim, "Flat", METRIC_INNER_PRODUCT)`, top 100 (`eval.py` L323) | FAISS `IndexFlatIP`, top 100 (equivalent) |
| Averaging | per task, mean over that task's queries (`eval.py` L163-205). The example scripts take an unweighted mean over the 35 tasks; the paper's Avg. is the mean of the categories | per query, then per category (micro) and the mean of the categories. **No per-task average yet; see §4, Q2** |
| Library pins | transformers 4.44.2, sentence-transformers 3.3.1, faiss-cpu 1.9.0.post1, bm25s 0.2.5 (`requirements.yml`) | sentence-transformers 6.3.0, faiss-cpu 1.16.0, pyserini 2.4.0 (`uv.lock`) |

## 4. Open questions that block the gate

1. **BM25 implementation.** Tool-REX used bm25s (k1 = 1.5, b = 0.75, English stopwords, no stemming, with the ToolRet instruction prepended to the query). `PLAN.md` specifies Pyserini with default parameters, which has different k1/b and uses stemming, so a 1-point match is unlikely. Pyserini also needs JDK 21. This changes the spec, so the team decides; it has been drafted as an issue.
2. **Averaging unit.** Tool-REX's category numbers are probably means over tasks, each a mean over its queries. The paper does not say, so this is unverified. A per-task average needs each query's ToolRet task (sub-dataset) name, which S-1 `queries.parquet` does not carry. That needs a contract change, drafted as an issue.
3. **Query instruction (DEC-4).** The paper does not say whether ToolRet's per-query instructions were used (`is_inst`). The README and `example/embedding_single_task.py` use `is_inst=False`, but `example/embedding.py` uses `True`. Proposed in `docs/decisions.md`.
4. **Catalog size.** Confirmed by WS-A's audit (`docs/data_audit.md` Q1): 44,453 tools and 7,961 queries, not the 43,215 and 7,615 in `PLAN.md`. The team decides whether to correct `PLAN.md`. Tool-REX's Table 2 was computed on the released data, so the gate compares like with like.
6. **Query instructions in the data.** Every ToolRet query has an `instruction` field (`docs/data_audit.md`), and FP2 says not to use them. Tool-REX's BM25 script prepends them (§3), but its README's dense setting does not (`is_inst=False`). This feeds DEC-4 and Q1.
7. **ToolEQ is not released** (`docs/data_audit.md` Q4). Until it is, G(q) is the labeled tool only, so `--gold gq` and `--gold toolret` give the same numbers.
5. **Expanded document format (DEC-7, WS-A).** In Tool-REX-Tools, `documentation` is the original JSON object with an extra top-level `"tool_profile"` key (`function`, `tags`, `when_to_use`, `limitation`). For 11 tools it is a JSON string that itself contains JSON (encoded twice). Our `dfull` must reproduce this text for Part 2.

## 5. Our results

The replication gate is not run yet (after FP3). Commands, once DEC-4 lands (BM25 and dense
retrievers always run as separate commands: on macOS the JVM and FAISS cannot share a process):

```bash
odtr retrieval build --retriever bm25 --view d0
odtr retrieval build --retriever qwen3-emb --view d0
odtr retrieval evaluate --retriever qwen3-emb --view d0 --gold toolret
```

The gate uses `--gold toolret` (ToolRet labels only, as in the paper). The study's metrics use `--gold gq` (G(q) = labels + ToolEQ).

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

For FP3: dev only, from `qwen3-emb` `d0` (proposed DEC-3), without the gate. Frozen 2026-11-29T02:34:46Z, manifest `sha256:3775393ad4bb28f4f0540eaff42f8338d76a9bcac5991a926681450b8ebc243e`. Table from `odtr pools report`. "Gold injected" means the labeled tool was not in Qwen3's `d0` top 10 and replaced the tenth candidate.

| Split | Group | Pools | Gold injected | Rate |
|---|---|---|---|---|
| dev | all | 300 | 171 | 57.0% |
| dev | code | 100 | 60 | 60.0% |
| dev | customized | 100 | 65 | 65.0% |
| dev | web | 100 | 46 | 46.0% |
