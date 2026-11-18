---
dataset_info:
- config_name: code
  features:
  - name: id
    dtype: string
  - name: documentation
    dtype: string
  splits:
  - name: tools
    num_bytes: 2757450
    num_examples: 3794
  download_size: 788678
  dataset_size: 2757450
- config_name: customized
  features:
  - name: id
    dtype: string
  - name: documentation
    dtype: string
  splits:
  - name: tools
    num_bytes: 1222020
    num_examples: 3367
  download_size: 384413
  dataset_size: 1222020
- config_name: web
  features:
  - name: id
    dtype: string
  - name: documentation
    dtype: string
  splits:
  - name: tools
    num_bytes: 26178200
    num_examples: 37292
  download_size: 8143446
  dataset_size: 26178200
configs:
- config_name: code
  data_files:
  - split: tools
    path: code/tools-*
- config_name: customized
  data_files:
  - split: tools
    path: customized/tools-*
- config_name: web
  data_files:
  - split: tools
    path: web/tools-*
---

🔧 Retrieving useful tools from a large-scale toolset is an important step for Large language model (LLMs) in tool learning. This project (ToolRet) contribute to (i) _the first comprehensive tool retrieval benchmark_ to systematically evaluate existing information retrieval (IR) models on tool retrieval tasks; and (ii) a large-scale training dataset to optimize the expertise of IR models on this tool retrieval task.

This `ToolRet-Tools` contains the toolset corpus of our tool retrieval benchmark.

# Citation

```txt
@article{shi2025retrieval,
  title={Retrieval Models Aren't Tool-Savvy: Benchmarking Tool Retrieval for Large Language Models},
  author={Shi, Zhengliang and Wang, Yuhan and Yan, Lingyong and Ren, Pengjie and Wang, Shuaiqiang and Yin, Dawei and Ren, Zhaochun},
  journal={arXiv preprint arXiv:2503.01763},
  year={2025}
}
```