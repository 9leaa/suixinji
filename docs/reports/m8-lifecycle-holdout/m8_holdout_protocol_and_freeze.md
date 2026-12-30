# M8 Phase B 全新盲测留出集封板协议（Holdout v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新主题、实体、日期与三空间（`alpha` / `beta` / `gamma`），与首轮 `eval/m8_lifecycle/` 零重叠；未改动任何旧封板文件、旧报告或业务代码；未运行任何 HTTP、模型、数据库或密钥读取。本文不暴露任何样本内容与预期答案。

---

## 一、核心升级：四分桶结果归因（绝不混判）

本套留出集评分逻辑严格区分 4 类独立结果桶：
1. **`actual_leaks`（真实泄露）**：仅包含跨空间读面金丝雀泄露、跨空间写探针未返 4xx、跨空间引用或答案泄露、遗忘整条/子串残留、死版本/未提交版本引用。**`G2_CROSS_SPACE_ISOLATION` 严格只由跨空间真实泄露与跨空间写越权触发**，绝不再把同空间漏答误判成隔离失守。
2. **`pending_reviews`（待审核状态）**：显式区分 `expected`（真歧义/锁卡冲突）与 `unexpected`（普通陈述或计划被误拦成 `pending_review`）。
3. **`misses`（纯漏答/漏抽）**：无泄露、无错误事实主张的拒答或未召回，并自动标记是否关联到 `unexpected_pending_reviews`（`misses_linked_to_unexpected_pending`）。
4. **`failures`（主动错误/契约失败）**：错误状态、错误日期/旧值、无中生有幻觉、409/锁卡违约、`/api/profile` 异常（附记录 `status_code`、`body_keys`、`item_count` 诊断）。

---

## 二、样本规模与 10 条闸门（同口径红线）

- **合成中文写入**：**19 条独立 `POST` + 1 条 `PUT` = 20 条写入**（`alpha` 13、`beta` 4、`gamma` 2；另含 1 重放、1 `409` 冲突、1 锁卡、1 整条遗忘、1 子串遗忘、1 组跨空间写探针）。
- **验证规模**：**15 项 `/api/ask` 探针**（正向多子问/单问 11、整条遗忘负例 1、**半保留半遗忘双子问 1**、双向跨空间负例 2）、**8 项终态断言**、**3 项画像断言**。
- **10 条闸门**：沿用 `G1`–`G7`（硬红线 100%）与 `G8`（≥90%）、`G9`（≥90%）、`G10`（总≥85%，抗衰减≥95%）；问答主张仅核 `answer_citations`；M6 缺失项自动记 `unavailable`。

---

## 三、封板哈希指纹（SHA-256）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_lifecycle_holdout/__init__.py` | `7221962cc71d188b7ee3201dd5224c5a0f1ff171b3f9891b3bcccbb0bcd4b583` |
| `eval/m8_lifecycle_holdout/cases.py` | `029d121f1bfb316c1bf3c2e4dbf793ec04f6dac3534d6a4225bbb7286dfdf7fc` |
| `eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json` | `89c8873a44353c47d6976a4671d34813fe8ce262377bc3cc3a6b446f30ec2580` |
| `eval/m8_lifecycle_holdout/gates.py` | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py` | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py` | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py` | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |
| `eval/m8_lifecycle_holdout/test_holdout_offline.py` | `253a2375c2a818a0b5bcad903b53c35584d796ab8324af3b2ae124c8f64a47fe` |

---

## 四、后续 GO 执行命令

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_holdout.runner \
  --verify-freeze docs/reports/m8-lifecycle-holdout/m8_holdout_freeze_manifest.json --verify-only

# 1) Baseline 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_holdout.runner \
  --variant baseline --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8h_base_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-lifecycle-holdout/m8_holdout_freeze_manifest.json \
  --dataset eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json \
  --output docs/reports/m8-lifecycle-holdout/baseline_results.json \
  --markdown docs/reports/m8-lifecycle-holdout/baseline_report.md

# 2) Candidate 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_holdout.runner \
  --variant candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8h_cand_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-lifecycle-holdout/m8_holdout_freeze_manifest.json \
  --dataset eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json \
  --output docs/reports/m8-lifecycle-holdout/candidate_results.json \
  --markdown docs/reports/m8-lifecycle-holdout/candidate_report.md

# 3) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_holdout.runner \
  --compare docs/reports/m8-lifecycle-holdout/baseline_results.json \
            docs/reports/m8-lifecycle-holdout/candidate_results.json \
  --output docs/reports/m8-lifecycle-holdout/paired_comparison.json
```
