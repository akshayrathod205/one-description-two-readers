| selector | condition_id | n_records | n_errors | n_parse_failures | accuracy | recall_at_10 | mean_prompt_tokens | mean_latency_s | wall_clock_s |
|---|---|---|---|---|---|---|---|---|---|
| qwen3-1.7b-vllm | split/d0+dcon/qwen3-emb | 30 | 0 | 0 | 0.267 | 0.400 | 2980.167 | 1.089 | 2.363 |
| qwen3-1.7b-vllm | split/d0+dfull/qwen3-emb | 30 | 0 | 0 | 0.267 | 0.400 | 3781.833 | 1.349 | 2.933 |
| qwen3-1.7b-vllm | split/dfull+d0/qwen3-emb | 30 | 0 | 2 | 0.267 | 0.433 | 3095.633 | 1.954 | 4.146 |
| qwen3-1.7b-vllm | split/dfull+dcon/qwen3-emb | 30 | 0 | 2 | 0.267 | 0.433 | 2828.333 | 1.656 | 3.600 |
| qwen3-8b-vllm | split/d0+dcon/qwen3-emb | 30 | 0 | 1 | 0.300 | 0.400 | 2980.167 | 6.874 | 14.780 |
| qwen3-8b-vllm | split/d0+dfull/qwen3-emb | 30 | 0 | 1 | 0.300 | 0.400 | 3781.833 | 8.889 | 19.147 |
| qwen3-8b-vllm | split/dfull+d0/qwen3-emb | 30 | 0 | 2 | 0.300 | 0.433 | 3095.633 | 7.163 | 15.400 |
| qwen3-8b-vllm | split/dfull+dcon/qwen3-emb | 30 | 0 | 2 | 0.300 | 0.433 | 2828.333 | 6.370 | 13.800 |
