# Size interaction (Qwen3-1.7B change minus Qwen3-8B change, oracle pool)

Paired bootstrap over 600 test queries, 10,000 resamples, seed 6983.

| View | 1.7B Δ − 8B Δ | 95% CI | bootstrap p |
|---|---|---|---|
| d0_func | -0.042 | [-0.068, -0.017] | 0.0014 |
| d0_tags | -0.038 | [-0.063, -0.013] | 0.0018 |
| d0_whenlim | -0.020 | [-0.042, +0.002] | 0.0772 |
| dfull | -0.047 | [-0.078, -0.017] | 0.0036 |
| d0_queries | -0.048 | [-0.082, -0.015] | 0.0058 |
| dcon | -0.010 | [-0.043, +0.023] | 0.5950 |
| d0_pad | -0.027 | [-0.058, +0.005] | 0.1116 |

Mean over the six non-control views: -0.034 [-0.056, -0.013]

# Holm correction, Qwen3-1.7B view effects (7 views)

| View | raw p | Holm-adjusted p |
|---|---|---|
| d0_queries | 0.0015 | 0.011 |
| dfull | 0.0161 | 0.097 |
| d0_func | 0.0237 | 0.119 |
| d0_tags | 0.0470 | 0.188 |
| d0_pad | 0.1608 | 0.482 |
| dcon | 0.2215 | 0.482 |
| d0_whenlim | 0.2863 | 0.482 |
