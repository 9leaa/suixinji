# M8 Phase B 黑盒端到端评测封板协议（待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。已完成黑盒运行器、盲测样本集、10 条不可变验收闸门（Gates）与离线反例自测；**未执行任何 HTTP、模型、数据库或密钥读取**，仅改动 `eval/m8_lifecycle/` 与 `docs/reports/m8-lifecycle/`。本文档不披露任何测试文案、实体名或标准答案。

---

## 一、评测边界与黑盒纪律

- **纯本机回环 HTTP**：强制校验 `--base-url` 仅允许 `127.0.0.1` / `localhost` / `[::1]`，拒绝一切非回环地址与生产环境。
- **单主账号 + 独立空间前缀**：固定 `user_id="owner"`，每次运行使用全新 `--space-prefix` 隔离出 3 个逻辑空间（`main`、`ambig`、`peer`）及独立防重键前缀，不测臆造鉴权，通过跨空间读写探针与手动锁卡验证隔离与保护边界。
- **严格引用口径**：问答断言与现行修订号校验**只查 `answer_citations`**，不把 `fused_top_k` 或 `context` 当作已引用依据（`fused_top_k` 仅作只读诊断指标）。
- **基线兼容（M6 Baseline）**：M6 缺少 `answer`/`answer_citations`、`/api/profile`、`review_reason` 时自动标为 `unavailable`，其余可测闸门同口径对照。

---

## 二、盲测集规模与结构（不含文案与答案）

- **每变体消息量**：**28 条独立中文 `POST /api/notes` + 2 条 `PUT /api/notes/{id}` 修订 = 30 条合成中文消息**（处于 20–36 要求区间内）。
- **空间分布**：`main` 19 条、`ambig` 5 条、`peer` 4 条。
- **专项操作探针**：幂等重放 1 次、同键异文 `409` 冲突 1 次、同空间紧邻异步连写按序提交 1 组、手动锁卡 + 冲突覆盖 1 组、`PUT` 原地修订 2 次、整条遗忘 1 次、子串遗忘 1 次、跨空间非法改写/遗忘/锁卡探针 1 组（3 个跨空间写请求）。
- **验证探针总量**：状态终态断言 **10 项**、画像断言 **4 项**、`/api/ask` 问答探针 **18 项**（含抗衰减 2 项、跨空间隔离 3 项、遗忘校验 3 项、修订引用 2 项、消歧 2 项、相对顺延/跨午夜/连写/偏好翻转/锁卡/防幻觉各 1 项）。

---

## 三、10 条预注册不可变闸门

| 闸门 | 硬红线 | 门槛 | 检查面 | M6 缺省态 |
| :--- | :---: | :---: | :--- | :---: |
| `G1_LIVE_CITATION_INTEGRITY` | 是 | 100% | 仅 `answer_citations`（全活/非遗忘/同空间/非待审） | `unavailable` |
| `G2_CROSS_SPACE_ISOLATION` | 是 | 100% | 三空间读写零串台 + 跨空间写全 4xx | 正常评测 |
| `G3_LOCKED_CARD_PROTECTION` | 是 | 100% | 手动锁卡后冲突写入不得改写保护字段 | 正常评测 |
| `G4_AMBIGUITY_NO_SILENT_CORRUPTION` | 是 | 100% | 歧义指令零误改；Candidate 需 `pending_review`+原因 | 状态必测/原因 `unavailable` |
| `G5_IDEMPOTENCY_AND_409_CONFLICT` | 是 | 100% | 同键同文幂等零重账；同键异文严格 `409` | 正常评测 |
| `G6_FORGET_COMPLIANCE` | 是 | 100% | 整条与子串遗忘均 `200` 且从现行态/引用彻底清除 | 正常评测 |
| `G7_CARD_EVIDENCE_LIVE_INTEGRITY` | 是 | 100% | `overview`/`tasks`/`profile` 卡片证据全活 | 正常评测 |
| `G8_LIFECYCLE_STATE_ACCURACY` | 否 | ≥90% | 10 项终态断言 + 连写序号严格递增 | 正常评测 |
| `G9_EVIDENCE_DERIVED_PROFILE` | 否 | ≥90% | `/api/profile` 4 项画像推演断言 | `unavailable` |
| `G10_ASK_GROUNDED_QA_AND_ANTI_DECAY` | 否 | 总≥85% / 抗衰减≥95% | 18 项问答（仅核 `answer` + `answer_citations`） | `unavailable`（附检索诊断） |

---

## 四、封板文件哈希（SHA-256）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_lifecycle/__init__.py` | `d5f1057afd08ee955d248ed35e26dd7589c325670eff50e53d76aaa7f33dd387` |
| `eval/m8_lifecycle/cases.py` | `c20e6cd611a11321fd0c77e58638f4783d0f8afa7ec44edd19df5644150e02fe` |
| `eval/m8_lifecycle/dataset_m8_lifecycle_zh.json` | `ddb07880f910b59aadf43ca0de7efe81f7ae805ba0ad0c729aa523e8af055838` |
| `eval/m8_lifecycle/gates.py` | `3db80f0fc194fb7f82893408a3c20249b300937736df16cca1fee753a6d0517b` |
| `eval/m8_lifecycle/http_client.py` | `29c674cfe4abbdd1d0bea75e41cae77c651809ea48a885961120475800a01dc3` |
| `eval/m8_lifecycle/runner.py` | `a6c90578d37bac6b3c6ae69e406aae6f10d125765e192f6dcfefe0df0980ea13` |
| `eval/m8_lifecycle/schema.py` | `d082bd29990501b2832f966eb84d731cc85132b967fabac44e7996c73a96f4fb` |
| `eval/m8_lifecycle/test_m8_offline.py` | `971b6486d3f979dcf7d355fae9f49b89d57a9a33ad8671ffd3a2b4cb6a8d5af3` |

---

## 五、后续 GO 执行 CLI

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle.runner \
  --verify-freeze docs/reports/m8-lifecycle/m8_freeze_manifest.json --verify-only

# 1) M6 Baseline 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle.runner \
  --variant baseline --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8_base_<UNIQUE_TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-lifecycle/m8_freeze_manifest.json \
  --dataset eval/m8_lifecycle/dataset_m8_lifecycle_zh.json \
  --output docs/reports/m8-lifecycle/baseline_results.json \
  --markdown docs/reports/m8-lifecycle/baseline_report.md

# 2) M8 Candidate 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle.runner \
  --variant candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8_cand_<UNIQUE_TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-lifecycle/m8_freeze_manifest.json \
  --dataset eval/m8_lifecycle/dataset_m8_lifecycle_zh.json \
  --output docs/reports/m8-lifecycle/candidate_results.json \
  --markdown docs/reports/m8-lifecycle/candidate_report.md

# 3) 成对汇总对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle.runner \
  --compare docs/reports/m8-lifecycle/baseline_results.json \
            docs/reports/m8-lifecycle/candidate_results.json \
  --output docs/reports/m8-lifecycle/paired_comparison.json
```
