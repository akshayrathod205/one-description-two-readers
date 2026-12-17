| selector | condition_id | n_records | n_errors | n_parse_failures | accuracy | recall_at_10 | mean_prompt_tokens | mean_latency_s | wall_clock_s |
|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | split/d0+dcon/qwen3-emb | 200 | 0 | 7 | 0.290 | 0.435 | 1814.290 | 0.508 | 101.762 |
| gemini-3.5-flash-lite | split/d0+dfull/qwen3-emb | 200 | 0 | 4 | 0.295 | 0.435 | 2848.725 | 0.527 | 105.575 |
| gemini-3.5-flash-lite | split/dfull+d0/qwen3-emb | 200 | 0 | 8 | 0.295 | 0.440 | 2323.290 | 0.529 | 105.959 |
| gemini-3.5-flash-lite | split/dfull+dcon/qwen3-emb | 200 | 0 | 10 | 0.290 | 0.440 | 1841.130 | 0.517 | 103.550 |
| qwen3-1.7b-vllm | split/d0+dcon/qwen3-emb | 600 | 0 | 31 | 0.233 | 0.465 | 1765.162 | 1.082 | 41.155 |
| qwen3-1.7b-vllm | split/d0+dfull/qwen3-emb | 600 | 0 | 31 | 0.225 | 0.465 | 2698.347 | 1.709 | 64.675 |
| qwen3-1.7b-vllm | split/dfull+d0/qwen3-emb | 600 | 0 | 32 | 0.218 | 0.467 | 2185.840 | 1.384 | 52.652 |
| qwen3-1.7b-vllm | split/dfull+dcon/qwen3-emb | 600 | 0 | 29 | 0.227 | 0.467 | 1776.378 | 1.104 | 41.681 |
| qwen3-4b-vllm | split/d0+dcon/qwen3-emb | 600 | 0 | 55 | 0.238 | 0.465 | 1765.162 | 2.588 | 97.572 |
| qwen3-4b-vllm | split/d0+dfull/qwen3-emb | 600 | 0 | 46 | 0.243 | 0.465 | 2698.347 | 4.062 | 153.623 |
| qwen3-4b-vllm | split/dfull+d0/qwen3-emb | 600 | 0 | 57 | 0.243 | 0.467 | 2185.840 | 3.284 | 123.674 |
| qwen3-4b-vllm | split/dfull+dcon/qwen3-emb | 600 | 0 | 57 | 0.238 | 0.467 | 1776.378 | 2.624 | 98.903 |
| qwen3-8b-vllm | split/d0+dcon/qwen3-emb | 600 | 0 | 38 | 0.258 | 0.465 | 1765.162 | 4.379 | 165.129 |
| qwen3-8b-vllm | split/d0+dfull/qwen3-emb | 600 | 0 | 20 | 0.280 | 0.465 | 2698.347 | 6.855 | 258.327 |
| qwen3-8b-vllm | split/dfull+d0/qwen3-emb | 600 | 0 | 30 | 0.270 | 0.467 | 2185.840 | 5.513 | 207.680 |
| qwen3-8b-vllm | split/dfull+dcon/qwen3-emb | 600 | 0 | 30 | 0.273 | 0.467 | 1776.378 | 4.399 | 165.940 |
