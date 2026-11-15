# Fixtures

Toy data for building and testing every stage on CPU with no network. Nothing here comes from ToolRet, Tool-REX, or ToolEQ.

The layout mirrors `$ODTR_DATA_ROOT`, with parquet seams stored as JSONL so they stay reviewable. In a test, the `fixture_data_root` pytest fixture (`tests/conftest.py`) builds a real data root from these files, with parquet where the contract says parquet, and points `ODTR_DATA_ROOT` at it.

| Seam | Files | How it was made |
|---|---|---|
| S-1 | `processed/{tools,toolrex,queries,tooleq}.jsonl` | Hand-written: 20 tools in 3 categories, 10 queries (q04 is multi-tool, so the single-tool filter drops it), toy Tool-REX fields with gaps (t07 has no limitations, t13 no tags), ToolEQ labels for 3 queries |
| S-2 | `splits/*.jsonl`, `splits/MANIFEST.json` | Stub `data.py`: 2 dev, 1 test, 1 api_subset per category |
| S-3 | `views/*.jsonl` | Stub `views.py`: all nine views. The generated views are placeholder text |
| S-4 | `cache/overlap/{d0,dfull}.jsonl` | Stub `retrieval.py`: a toy word-overlap retriever named `overlap` |
| S-5 | `pools/retrieved/overlap/{d0,dfull}/`, `pools/oracle/` + `MANIFEST.json` | Stub `pools.py`, k=10. Dev query q10 is gold-injected |
| S-6 | `runs/*/{records.jsonl,manifest.json,summary.json}` | Stub `selection.py` with the mock selector on the five configs in `run_configs/`. q03 raises (failure record), q06 is unparseable (parse failure) |
| S-7 | `results/{run_registry.csv,scores.csv}` | Stub `analysis/report.py` |

- `pipeline.py` runs the whole pipeline on these inputs. It's used by `make pipeline-fixtures` and `tests/test_pipeline.py`.
- `regenerate.py` rebuilds S-2 to S-7 from S-1 using the stubs. It's for the integration owner only, while the stubs are still in place. Once a stage has real code, its owner maintains that stage's fixture.
