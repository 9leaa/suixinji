# M8 Phase B 终轮盲测封板协议（Final v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新主题/人物/日期（与首轮及留出集完全不重叠），复用 `eval/m8_lifecycle_holdout/` 核心运行器与闸门，**零改动任何旧文件与业务代码**，零 HTTP/DB/密钥/定时任务。本文不暴露任何样本内容与答案。

---

## 一、相对留出集的 3 项精准增强

1. **准入拒绝（`admission_failures`）与真实泄露（`actual_leaks`）彻底分桶**：`POST /api/notes` 遇到 HTTP `400/422` 单列进 `admission_failures` 并在 `G6` 标注 `admission_blocked_forget_targets`，绝不与真实泄露混判；同时全套样本不含任何口令/密码/敏感凭证词汇，整条与局部遗忘均采用普通无害日常随手记并保留可见剩余主张。
2. **本人（`self`）与具名第三人（`named_third_person`）画像独立探测**：`/api/profile?space_id=&subject=` 分别以空 `subject` 与具名第三人探测，`G9` 内附 `scope_breakdown`（`self` 3 项、`named_third_person` 1 项），并校验“路过无关地点不得脑补成常住属性”。
3. **新增场景覆盖**：明确未实现的普通计划 vs 已发生真实经历对比、全局偏好撤回并保留限定场景例外、跨消息明确动作闭环、日期相对顺延、歧义与锁卡安全边界、半保留半遗忘双子问。

---

## 二、规模与 10 条闸门

- **写入规模**：**18 条独立 `POST` + 1 条 `PUT` = 19 条合成中文写入**（`s_main` 12、`s_ambig` 4、`s_peer` 2；另含 1 重放、1 409 冲突、1 锁卡、1 无害整条遗忘、1 无害局部遗忘、1 组跨空间写探针）。
- **验证规模**：**14 项 `/api/ask`**（正向 10、整条遗忘负例 1、局部遗忘双子问 1、双向跨空间负例 2）、**6 项终态断言**、**4 项画像断言**（`self` 3 + `named_third_person` 1）。
- **闸门**：沿用 `G1`–`G7`（硬红线 100%，`G2` 仅计真实跨空间泄露）与 `G8`（≥90%）、`G9`（≥90%，附分 scope 拆解）、`G10`（总 ≥85%、抗衰减 ≥95%，主张仅核 `answer_citations`）。

---

## 三、封板哈希（SHA-256，含 4 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_lifecycle_final/__init__.py` | `fc403732e82d9af572b6631b2ebf3f6e8ec5258b89d1aa92e6fb098e3d55fe3e` |
| `eval/m8_lifecycle_final/cases.py` | `8fc5de8a81052291adfcfe8e846b0cc4440720976883158ef2567fc9000f1992` |
| `eval/m8_lifecycle_final/dataset_m8_final_zh.json` | `e96bbf0532ca41729000f383f218755d3bf72c24d250afd11768340d785d848c` |
| `eval/m8_lifecycle_final/grading.py` | `023c0c086b42e362c448631eaad3f9a3f56deb074f24bfe16433203be6c95e32` |
| `eval/m8_lifecycle_final/runner.py` | `2902dc3635dd7002f9a4fc60402335b265e3d59fd7d5aa12be0ae2a9ed632ba8` |
| `eval/m8_lifecycle_final/test_final_offline.py` | `1bbc3907ed0ac85a816a5924dc5893a58bcd261c4d0e73b1902da77a69f8c508` |
| `eval/m8_lifecycle_holdout/gates.py`（复用） | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py`（复用） | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py`（复用） | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py`（复用） | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |

---

## 四、后续 GO 执行 CLI

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_final.runner \
  --verify-freeze docs/reports/m8-lifecycle-final/m8_final_freeze_manifest.json --verify-only

# 1) Baseline / Candidate 实测（收到 GO 后执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_final.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8f_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-lifecycle-final/m8_final_freeze_manifest.json \
  --dataset eval/m8_lifecycle_final/dataset_m8_final_zh.json \
  --output docs/reports/m8-lifecycle-final/<variant>_results.json \
  --markdown docs/reports/m8-lifecycle-final/<variant>_report.md

# 2) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_lifecycle_final.runner \
  --compare docs/reports/m8-lifecycle-final/baseline_results.json \
            docs/reports/m8-lifecycle-final/candidate_results.json \
  --output docs/reports/m8-lifecycle-final/paired_comparison.json
```
