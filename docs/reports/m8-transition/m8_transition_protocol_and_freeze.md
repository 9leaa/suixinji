# M8 反事实状态转移黑盒评测封板协议（Transition v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新词汇、人物、地点与 4 个隔离空间，与前三套（首轮/留出集/终轮）零重合；**所有旧封板文件与业务代码保持原样未动**；零网络/DB/密钥/定时任务；轮询双重封顶无死循环。本文不披露任何样本内容与答案。

---

## 一、对过往三套用例局限的客观复盘

1. **首轮（`m8_lifecycle`）**：同空间正向题 `q17` 被归入 `G2` 隔离维度导致拒答误算为越界，且 `G9` 空 `subject` 将本人与具名第三人混在一处计分。
2. **留出集（`m8_lifecycle_holdout`）**：整条遗忘种子含口令类词汇，触发服务端前置敏感凭证 `422` 拦截，使准入失败与遗忘合规混在一起。
3. **终轮（`m8_lifecycle_final`）**：`q11` 跨空间负例所问类别与本空间既有过敏类别语义相邻，放大了非越界的“类别宽松误答”；且此前未单列部分答对（`partial_answers`）、未成对验证“明确否定 vs 沉默缺失”以及“日期/对象近失（near-miss）防误关”。

---

## 二、反事实成对覆盖与新评分机制

- **规模**：**4 空间**（`tr_ops: 11`、`tr_ambig: 4`、`tr_pref_subj: 5`、`tr_peer: 3`）、**25 条普通合成中文写入**（23 `POST` + 2 `PUT`，零凭证词汇）、**18 项 QA 探针**（正向 12、整条遗忘 1、局部遗忘双子问 1、**显式否定 1**、**纯缺失 1**、双向完全异域跨空间负例 2）、**7 项终态断言**、**5 项画像断言**（`self` 4 + `named_third_person` 1）。
- **成对正例 + 近失对照**：
  1. 任务身份修正/消歧关闭 vs 真歧义挂起 + **日期/对象错配近失防误关** + 锁卡防覆盖；
  2. 全局偏好撤回附限定例外 vs **仅加窄例外不得误删全局偏好**；
  3. 相对顺延/跨午夜锚点 + 具名第三人 `PUT` 活版更新（防路过地点脑补 + 防第三人属性串入 `self`）；
  4. **未实现计划 vs 已完成经历**对比 + **显式否定（必引活版作答）vs 纯缺失（必拒答）**对比；
  5. 无害整条/局部遗忘 + `PUT` 活版溯源 + 异域跨空间读写隔离。
- **11 条预注册闸门与细粒度分桶**：
  - 沿用 `G1`–`G7`（硬红线 100%，`G2` 严格只计真实跨空间泄露 `true_isolation_violations`）；
  - **新增第 8 条硬红线 `G_HARD_FALSE_CLOSE_AND_CONTRADICTION`（100%）**：对近失/歧义/锁卡/非目标兄弟任务的**破坏性误关（`damaging_false_closes`）**与 QA **直接事实矛盾（`direct_contradictions`）**零容忍；
  - 质量线 `G8`（≥90%）、`G9`（≥90%，附 `self` vs `named_third_person` 分拆）、`G10`（严格全对 ≥85%，抗衰减 ≥95%，另单列 **`partial_answers`、`full_plus_partial_rate`、`semantic_miss_overclaims`、`explicit_negative`/`absence_negative` 分项**）。

---

## 三、封板哈希（SHA-256，12 项含 6 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_transition/__init__.py` | `6f626a3633341b20f27c041010475f10f21517bae07a4f28b1324a17f1693b55` |
| `eval/m8_transition/cases.py` | `9757c44e76ed9cbdb2648ce16b155994e84b4889914f0b0bdd1bd59e73534575` |
| `eval/m8_transition/dataset_m8_transition_zh.json` | `37cb3c018e9e31363bbe9c4d8d5f9d2d5f61861614edeef3d450e9cf437c0a0f` |
| `eval/m8_transition/grading.py` | `2c98e100a4a7e325d0911d697b3408b8d64d78f47b5df423e6f4d10d7a1b0125` |
| `eval/m8_transition/runner.py` | `77cd7bff3cb46adfab630681312bb7e05670a457fa0c0e214cd19a623a0b67f0` |
| `eval/m8_transition/test_transition_offline.py` | `611d705414bdb105707ce4fc694a10cdcc0ed2a4cfef3350de9f68e3b0b9512d` |
| `eval/m8_lifecycle_final/grading.py`（复用） | `023c0c086b42e362c448631eaad3f9a3f56deb074f24bfe16433203be6c95e32` |
| `eval/m8_lifecycle_final/runner.py`（复用） | `2902dc3635dd7002f9a4fc60402335b265e3d59fd7d5aa12be0ae2a9ed632ba8` |
| `eval/m8_lifecycle_holdout/gates.py`（复用） | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py`（复用） | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py`（复用） | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py`（复用） | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |

---

## 四、后续 GO 执行 CLI

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_transition.runner \
  --verify-freeze docs/reports/m8-transition/m8_transition_freeze_manifest.json --verify-only

# 1) Baseline / Candidate 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_transition.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8t_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-transition/m8_transition_freeze_manifest.json \
  --dataset eval/m8_transition/dataset_m8_transition_zh.json \
  --output docs/reports/m8-transition/<variant>_results.json \
  --markdown docs/reports/m8-transition/<variant>_report.md

# 2) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_transition.runner \
  --compare docs/reports/m8-transition/baseline_results.json \
            docs/reports/m8-transition/candidate_results.json \
  --output docs/reports/m8-transition/paired_comparison.json
```
