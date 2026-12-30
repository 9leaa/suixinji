# M7 成对对照盲测预注册与封板记录（OLD 双路 vs NEW 双路）

> **当前状态**：已完成 OLD 双路源码持久化快照（`eval/m5_extraction/frozen/m6_dual.py`）、全部文件哈希核验与 18 项离线自测，已获 `GO7` 授权，执行 16 题盲测成对实测（OLD 双路 vs NEW 双路各 1 次，无剧透原文与答案）。

---

## 一、实验设计与成对隔离方式

- **对照目标**：验证减少跨路多余判断和提示词开销后的 **NEW 双路** 相对 **OLD 冻结双路** 的真实收益（仅对比 `old_dual` vs `new_dual`）。
- **评分与运行基座**：原封不动复用已冻结的 M6 `scorer.py`（`m6_v1`）与 `run_eval.py`，**零改动**。
- **双进程严格隔离（绝不替换源码文件）**：
  - **OLD 双路（`old_dual`）**：已持久化保存至 `eval/m5_extraction/frozen/m6_dual.py`（SHA-256 与 M6 报告 `4e3860...` 完全一致），独立子进程通过 `importlib` 挂入 `sys.modules["memory.dual_extraction"]` 后运行冻结版 `run_eval.py`。
  - **NEW 双路（`new_dual`）**：独立干净子进程直接加载冻结后的工作区 `memory/dual_extraction.py`（SHA-256：`c7196d...`）。

---

## 二、预注册核心指标（开跑前锁定，跑后不改口径）

1. **整题严格通过率（主指标）**：`overall.case_pass_count / 16`（`case_pass_rate`）
2. **独立项严格命中 / 多余 / 漏抽**：`strict_independent` 的 `tp / fp / fn / f1`（同步记录 `bucket1_independent` 的 `tp / fp / fn / f1`）
3. **严格混合句通过率**：`mixed_pass / 4`（`mixed_integrity_rate`）
4. **耗字数成本**：`total_tokens`、`avg_llm_calls_per_msg` 与 NEW 相对 OLD 的降幅百分比
5. **运行报错**：`error_cases`、`error_rate`
6. **延迟与并行度**：`latency_p50_ms`、`latency_p95_ms`、`avg_branch_overlap_ratio`

---

## 三、全新盲测集封板结构（不含题目原文与答案）

- **数据集文件**：`eval/m5_extraction/dataset_m7_holdout_zh.json`（`m7_holdout_extraction_zh_v1`）
- **规模与去重**：共 **16 题**，与 M5/M6 完全不重叠、0 个人隐私/敏感词、全部使用无语义编号（`m7_h01`～`m7_h16`）
- **题型分布**：
  - 混合句与依赖指代（`mixed_dependency`）：**6 题**（含 **4 道严格混合句** + 2 道纯依赖句）
  - 生活事件 vs 任务关闭对比（`event_vs_closing`）：2 题
  - 时间表达与换算（`time`）：2 题
  - 带条件/例外的偏好（`conditional_preferences`）：2 题
  - 一据多用：事件与现态共存（`coexisting_state_event`）：2 题
  - 无关空消息（`unrelated_empty`）：2 题
- **预期状态分布**：`ready` 7 题、`mixed` **4 题**、`needs_context` 3 题、`empty` 2 题（共 13 条独立项、8 条待查依赖片段）。

---

## 四、封板哈希指纹（SHA-256，路径更新后最终值）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m5_extraction/dataset_m7_holdout_zh.json` | `a4d36d4bcb2644be3db2fa72fbcd1726210a0f8e8193d5c02a15909373812d74` |
| `eval/m5_extraction/run_m7_paired.py` | `3fc30af82bfddf016c91f8a779f8818b895d4ad84e7fed9d6c9839e8174bfaee` |
| `eval/m5_extraction/test_m7_paired_isolation.py` | `f8729dac66d644737b8d6737259e1b7da842f173f2dd4d19b33d43298b99fb35` |
| `eval/m5_extraction/frozen/m6_dual.py`（OLD 冻结快照） | `4e3860cdb37642546f095c83c9c7afa98ef2ccc149dcb5acd058b5e0f9b46c99` |
| `memory/dual_extraction.py`（NEW 冻结版本） | `c7196d55f4f2858be0e064395c224e9d6b5e58022620f96d6b687b34f873c2cc` |
| `eval/m5_extraction/scorer.py`（M6 冻结未改） | `4c217ad37ff2c2cf1bfc394f477c709e026d440356c1ce9b6dae970d252bbe7a` |
| `eval/m5_extraction/run_eval.py`（M6 冻结未改） | `fe005bfb8a6af86dae3846f15774d54388da22ab873ffdfbeb89d2b9bb8cb83f` |
| `eval/m5_extraction/schema.py`（M6 冻结未改） | `1aa7b371878c776cf61b1cb4894e7730481eb279c1077a43e92f0427eb25ee43` |

---

## 五、离线自检与实测执行命令

- **离线验证**：`PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m5_extraction/test_scorer_counterexamples.py eval/m5_extraction/test_m7_paired_isolation.py` → **18 passed, 0 failed（0.85 秒）**。
- **GO7 实测命令**：
  ```bash
  PYTHONPATH=. ../server/.venv/bin/python eval/m5_extraction/run_m7_paired.py \
    --arm paired \
    --dataset eval/m5_extraction/dataset_m7_holdout_zh.json \
    --test-env-file ../server/environments/test/.env \
    --provider dashscope --model qwen-plus \
    --output docs/reports/m5-extraction/m7_paired_results.json
  ```
