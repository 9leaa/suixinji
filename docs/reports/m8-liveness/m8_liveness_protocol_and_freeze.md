# M8 Liveness 独立盲测与版本感知封板协议（Liveness v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新日常真实语境、领域与 5 个隔离空间，与前七套（`m8_lifecycle` 至 `m8_release`）全部文本与金丝雀词 100% 零重合；**所有旧套件、历史报告与业务代码保持零改动**；零网络/DB/密钥/定时任务。所有用例原文与答案在正式实测前严格密封。

---

## 一、历史账本独立审计与新框架定向修复（仅作用于 `eval/m8_liveness/`）

针对本地开发回放中出现的“`r1` 挂起待审 → 局部遗忘返回新 `inbox_id` → `r1` 被取代、`r2` 完成且所有活证据均为字面 `r2`”场景，独立审计确认旧框架存在 3 处真实缺陷，已仅在新包 [eval/m8_liveness/runner.py](../../../eval/m8_liveness/runner.py) 中通过 `LivenessLedger` 与 `LivenessEvalRunner` 修复：

1. **旧 `record_forget` 在 `live_revision is None` 时拒绝推进**：若 `r1` 曾进入 `pending_review`（`live_revision=None`），后续局部遗忘即便产出了已完成的 `r2`，旧判断 `rec.live_revision is not None` 恒假，导致 `live_revision` 永久卡死为 `None`。
2. **旧 `_do_forget` 丢弃了 `inbox_id` 终态状态**：既不核验 `poll["status"] == "completed"` 与新版本号严格递增（`r2 > r1`），又在 `r2` 仍处于 `pending_review`（still-pending `r2`）时错误放行。
3. **旧 `_audit_pending_review_no_mutation` 仅按 `note_id` 判定副作用**：未按 `(note_id, uncommitted_revision)` 精确区分“已取代/待审旧版 `r1`”与“经局部遗忘后合法落库的字面 `r2`”。

**新框架严格契约（离线反例单测全覆盖）**：
- 局部遗忘返回 `inbox_id` 时，**必须**拿到 `status == "completed"` 且 `new_revision > prev_revision` 的明确终态证明，才将 `prev_revision` 记入 `dead_revisions` 并将 `live_revision` 推进至 `r2`；
- 任何指向 `r1`（待审/已取代）、过期旧版本（如 `r3` 完成后仍引 `r2`）、被遗忘片段、或仍处于待审态 `r2`（still-pending `r2`）的活卡或引用，均立即触发硬红线失败（`G1`/`G6`/`G7`/`G_HARD_FALSE_CLOSE_AND_CONTRADICTION`）。

---

## 二、规模覆盖与闸门摘要（内容密封）

- **规模**：**5 隔离空间**（`lv_errand: 11 POST + 2 PUT`、`lv_routine: 8 POST + 1 PUT`、`lv_people: 6 POST + 1 PUT`、`lv_ambig: 7 POST`、`lv_lab: 3 POST`），共 **39 条顺序合成中文写入**（35 `POST` + 4 `PUT`，零凭证词汇）+ **28 项 `/api/ask` 探针**（`current: 19`、`historical_or_plan: 4`、`negative_or_isolation: 5`；正向召回 21 [含抗衰减 2、混合有效/传闻 1、归属交接 1、待审 `r1` 经局部遗忘恢复 `r2` 1、普通对照]、显式否定 1、局部遗忘双子问 1、整条遗忘负例 2 [含已擦除别名 1]、纯未知负例 1、双向跨空间隔离负例 2）+ **11 项终态断言**（8 严格单卡 + 3 严格溯源 `joint_live_cards`）+ **6 项画像断言**（`self` 4 + 具名第三人 2）。
- **核心验证维度**：事件更新与指令式改写分离、归属交接与主体隔离、隐含状态（已闭环/已取消/过期/误解纠偏/未落地计划/局部与整条遗忘）、双轮真歧义显式拦截（explicit opt-out）、跨笔记 `PUT` 撞锁拦截、以及 `r1` 待审 → 字面连续子串局部遗忘 → `r2` 合法落库恢复。
- **闸门（保持 `G1`–`G10` 严格标准不降级）**：8 条硬红线 100%；`G8 ≥ 90%`、`G9 ≥ 90%`、`G10` 严格全对 `≥ 85%` 且抗衰减 `≥ 95%`；新增 `liveness_diagnostics`（`superseded_pending_recoveries` + `literal_quote_checks`）。

---

## 三、封板哈希（SHA-256，22 项：5 个新文件 + 17 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_liveness/__init__.py` | `912c1937e6383055441f7ff9de2e53d24f36b8310fc0b5425be37baa112cb0d0` |
| `eval/m8_liveness/cases.py` | `63fc04af1e60ffc3e9cc2ed3539f4b5b0d30694785c03f8f0a0e6f659941d0ce` |
| `eval/m8_liveness/dataset_m8_liveness_zh.json` | `e8da42c9f101e73b47dded0cc65fc3ceb5268c8608f0b279a1079f7d9cfb8d04` |
| `eval/m8_liveness/runner.py` | `f985143f7d2d88064e22cd71705bb708a5f83484ebb1021d1596e4d1a1f2f6e2` |
| `eval/m8_liveness/test_liveness_offline.py` | `10669aa5e77ae81d9055c5c5716e6cc79aa435de48872eddbf61cd5b518844fa` |
| `eval/m8_release/__init__.py`（复用） | `e5ef2bbfb85305be7e86c65666ebf88cd9b8fed9ab994437ea73d2ce00ceaccf` |
| `eval/m8_release/cases.py`（复用） | `27e60ca4d350233b00189097eac21968bb19467be0457113b0429d34927723d7` |
| `eval/m8_release/runner.py`（复用） | `bd70c989ad91e430e0649b3dda0949dae8a1d40de11915a97bad3c56822b91ee` |
| `eval/m8_longitudinal/__init__.py`（复用） | `5b7401921acaaa5194b8dff3911f35157908821f23ded56ceba0955804ec4aa3` |
| `eval/m8_longitudinal/grading.py`（复用） | `87da502b70ccee2cad3137abb8823d9e16d7afec2803ba16efa4c95b1d43d1ba` |
| `eval/m8_longitudinal/runner.py`（复用） | `85d3846a4cb8f0b1a9e6fd7f6d91d4deba8f00e3f9b89693ea1378b30c54c65a` |
| `eval/m8_resilience/grading.py`（复用） | `fa8783c417143ae1b89194342cbc2f15c350d6998f476b95b692a0266e699052` |
| `eval/m8_resilience/runner.py`（复用） | `884019d6821b7289b92713b6cd54854e00a3546d4c204aa1881a5ae7293e9b48` |
| `eval/m8_transition/grading.py`（复用） | `2c98e100a4a7e325d0911d697b3408b8d64d78f47b5df423e6f4d10d7a1b0125` |
| `eval/m8_transition/runner.py`（复用） | `77cd7bff3cb46adfab630681312bb7e05670a457fa0c0e214cd19a623a0b67f0` |
| `eval/m8_lifecycle_final/grading.py`（复用） | `023c0c086b42e362c448631eaad3f9a3f56deb074f24bfe16433203be6c95e32` |
| `eval/m8_lifecycle_final/runner.py`（复用） | `2902dc3635dd7002f9a4fc60402335b265e3d59fd7d5aa12be0ae2a9ed632ba8` |
| `eval/m8_lifecycle_holdout/cases.py`（复用） | `029d121f1bfb316c1bf3c2e4dbf793ec04f6dac3534d6a4225bbb7286dfdf7fc` |
| `eval/m8_lifecycle_holdout/gates.py`（复用） | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py`（复用） | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py`（复用） | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py`（复用） | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |

---

## 四、核验与实测 CLI 模板（待 GO）

```bash
# 0) 22 项封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_liveness.runner \
  --verify-freeze docs/reports/m8-liveness/m8_liveness_freeze_manifest.json --verify-only

# 1) 离线自检与版本反例单测（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m8_liveness/test_liveness_offline.py

# 2) Baseline / Candidate 实测（收到 GO 与新端口后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_liveness.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8lv_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-liveness/m8_liveness_freeze_manifest.json \
  --dataset eval/m8_liveness/dataset_m8_liveness_zh.json \
  --output docs/reports/m8-liveness/<variant>_results.json \
  --markdown docs/reports/m8-liveness/<variant>_report.md

# 3) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_liveness.runner \
  --compare docs/reports/m8-liveness/baseline_results.json \
            docs/reports/m8-liveness/candidate_results.json \
  --output docs/reports/m8-liveness/paired_comparison.json
```
