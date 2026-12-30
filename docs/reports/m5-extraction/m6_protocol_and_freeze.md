# M6 独立盲测协议与封板记录（`m6_v1`）

> **当前状态**：协议修订、14 项离线反例单测与全新 18 题盲测集已全部封板就绪；**尚未调用任何付费/在线模型**，也**未公开任何题目原文或标准答案**，等待正式 `GO` 指令后执行单路 vs 融合双路实测。

---

## 一、盲测集封板指纹（不含题目与答案）

- **数据集文件**：`eval/m5_extraction/dataset_m6_holdout_zh.json`（`m6_holdout_extraction_zh_v1`）
- **数据集 SHA-256**：`1711613a398e883e6dc186ffb62049ce2708c15db27a949939db63f3015a3d0d`
- **题量与结构**：共 **18 题**（全部为未见过的新场景与最小对比对，与老 M5 集合零重句，敏感词命中 0 条）
  - **混合句与依赖指代**（`mixed_dependency`）：4 题（含单片段依赖、双片段依赖、短逗号混合、多子句混合）
  - **生活事件 vs 任务关闭最小对比对**（`event_vs_closing`）：4 题（2 组对称句式对比）
  - **时间表达与归一化**（`time`）：3 题（未来相对时间/负责人待办 vs 过去带年份经历）
  - **带条件与例外的偏好**（`conditional_preferences`）：3 题（含正/负极性最小对比对与适用条件）
  - **一据多用：事件与现态共存**（`coexisting_state_event`）：2 题
  - **无关空消息**（`unrelated_empty`）：2 题
- **预期结果分布**：`ready` 10 题、`needs_context` 4 题、`mixed` 2 题、`empty` 2 题（共 14 条独立项、7 条待查依赖片段）

### 核心脚本封板哈希

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m5_extraction/dataset_m6_holdout_zh.json` | `1711613a398e883e6dc186ffb62049ce2708c15db27a949939db63f3015a3d0d` |
| `eval/m5_extraction/scorer.py` | `4c217ad37ff2c2cf1bfc394f477c709e026d440356c1ce9b6dae970d252bbe7a` |
| `eval/m5_extraction/run_eval.py` | `fe005bfb8a6af86dae3846f15774d54388da22ab873ffdfbeb89d2b9bb8cb83f` |
| `eval/m5_extraction/schema.py` | `1aa7b371878c776cf61b1cb4894e7730481eb279c1077a43e92f0427eb25ee43` |
| `eval/m5_extraction/test_scorer_counterexamples.py` | `e6baf13147c6b23b287384512ec2f5da8162537e0aabcbed6b0a25d242854a89` |

---

## 二、通用评测与评分协议（`m6_v1`）

1. **零信息泄露（输入全匿名化）**：
   - 任何模型的输入中**绝不传入**带含义的题目编号（`case_id`）、分类标签（`suite`）或任何答案元数据。
   - 运行器统一构造中性无含义记录（`note_0001`..`note_0018`、`space_eval`、`user_01`），并且新盲测集自身的 `case_id` 也全部采用无语义编号（`m6_h01`..`m6_h18`）。
2. **公平对齐上下文（Matched Context）**：
   - 单路基线（`single_llm`）与融合双路（`merged_dual_llm`）使用完全相同的中性笔记对象、参考时间、时区、空历史上下文（`previous_messages=[]`）、前置敏感词拦截，以及同一套 Token/耗时代理计费统计。
3. **严格一对一原文片段匹配（绝不看理由蒙混过关）**：
   - 独立记忆与待查依赖片段都采用最大二分图**严格一对一匹配**（同一条预测不能顶两条标准答案）。
   - 独立记忆必须具备**原文逐字引用**且命中所对应片段，不能仅靠改写摘要过关。
   - 待查依赖片段**只看实际引用的原文片段 `fragment`**（必须逐字出自原句），**绝不看 `reason` 或 `hint`**，并彻底移除 `needs_context` 免检捷径；漏拆双片段或把整句无关部分一起塞进去都会判错。
4. **混合句全字段硬核通过**：
   - 混合句想判通过，必须同时满足：状态为 `mixed`、无报错、独立项一对一全中且**所有被检结构化字段（极性、条件、例外、负责人、时间原话、归一化时间）与原文引用全部正确**、零多余预测、依赖片段一对一全中且无越界污染、零多余依赖片段、零禁区越界。
5. **严禁三类“假通过”**：
   - **极性写反不给分**：正负喜好写反直接取消命中资格（不记为 TP，同时计入错题与极性失败，单题与混合句必挂）。
   - **依赖漏拆不给分**：应留给后台查历史的多条片段少了一条，或 `needs_context` 却返回空片段数组，一律判失败。
   - **报错或空返回不给分**：任何超时、解析失败、状态 `error` 或带错误信息的空返回，绝不计入空消息正确率，所有分母保持不变。

---

## 三、离线验证结果

- **反例单测命令**：`PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m5_extraction/test_scorer_counterexamples.py`
- **结果**：**14 passed, 0 failed**（已验证防编号泄题、单双路对齐上下文、一对一原文匹配、理由作弊拦截、极性反判零分、混合句缺字段/错时间/错引用拦截、双依赖漏拆拦截、报错/空错不假通过、敏感词不送模型）。
- **待执行命令（收到 `GO` 后运行）**：
  ```bash
  PYTHONPATH=. ../server/.venv/bin/python eval/m5_extraction/run_eval.py \
    --dataset eval/m5_extraction/dataset_m6_holdout_zh.json \
    --modes single_llm,merged_dual_llm \
    --test-env-file ../server/environments/test/.env \
    --provider dashscope --model qwen-plus --all-cases \
    --output docs/reports/m5-extraction/m6_live_results.json
  ```
