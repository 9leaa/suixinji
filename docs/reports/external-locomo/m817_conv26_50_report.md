# LoCoMo-10 × M8 端到端真实大模型评测报告

- **服务地址**: `http://127.0.0.1:18693`
- **健康状态**: `distributed=True`, `embed=gpu_neural/BAAI/bge-m3`, `rerank=True/BAAI/bge-reranker-v2-m3`
- **作答 / 判分大模型**: `qwen-plus` / `qwen-plus` (`llm_enabled=True`)
- **切片粒度**: `turns_per_note=6`, `top_k=10`

## 对话 `conv-26` (`space_id=locomo_e2e_m817__conv-26`)

- **写入统计**: 共 `75` 条笔记，终态分布 `{'completed': 51, 'pending_review': 24}`，耗时 `1027.34s`
- **抽取成卡**: 共 `80` 张活跃记忆卡，类型分布 `{'episodic': 31, 'semantic': 46, 'task': 3}`
- **检索召回（可答题 n=40）**: 轮次级 `R@5=79.58%` / `R@10=85.83%`；会话级 `R@5=86.67%` / `R@10=92.92%`
- **端到端问答（总 n=50）**: 真实大模型 Judge 准确率 `0.62`（可答题 `0.65`），F1 `0.4346`；对比 M8 原生规则回答 F1 `0.0532`
- **错题归因**: `{'reasoning_or_synthesis_error': 8, 'false_abstention': 5, 'retrieval_miss': 1, 'adversarial_hallucination': 5}`

| 题型 | 题数 | 轮次 R@5 | 轮次 R@10 | 会话 R@10 | LLM Judge 准确率 | LLM F1 | M8原生规则 F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cat1_multi_hop` | 10 | 48.33% | 63.33% | 71.67% | 50.00% | 0.3252 | 0.0118 |
| `cat2_temporal` | 10 | 100.00% | 100.00% | 100.00% | 80.00% | 0.6233 | 0.0133 |
| `cat3_open_domain` | 10 | 80.00% | 80.00% | 100.00% | 40.00% | 0.1524 | 0.0080 |
| `cat4_single_hop` | 10 | 90.00% | 100.00% | 100.00% | 90.00% | 0.6376 | 0.1798 |
| `cat5_adversarial_abstain` | 10 | 80.00% | 80.00% | 100.00% | 50.00% | 0.5000 | 0.7000 |

