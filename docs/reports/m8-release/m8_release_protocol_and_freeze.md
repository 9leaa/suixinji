# M8 最终发布盲测封板协议（Release v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新日常真实语境、领域与 5 个隔离空间，与前六套（`m8_lifecycle` 至 `m8_longitudinal`）全部断言零重合；**所有旧包、旧报告与业务代码保持零改动**；零网络/DB/密钥/定时任务。所有用例原文与答案在正式实测前严格密封。
>
> **预检补丁记录（Preflight Patch，零写入）**：首次启动 Baseline 前在本地构造函数阶段因父类 `LongitudinalEvalRunner.__init__` 对含 `mixed_role` 的 `put_note` 步骤读取 `note_key` 抛出 `KeyError` 立刻中止（零 HTTP 发出，经双方 PG 审计确认两个隔离实例 `m8rel_baseline_sg7109` / `m8rel_candidate_sg7110` 均零写入）。现已仅修补 `eval/m8_release/runner.py` 构造函数并补充覆盖 `baseline` / `candidate` 双变体的真实无网络构造函数回归单测；`cases.py`、`dataset_m8_release_zh.json`、评判语义及全部 14 个复用模块字节级未变。

---

## 一、规模覆盖、紧凑复用与兼容性

- **紧凑复用**：`eval/m8_release/runner.py` 直接继承并复用 `eval.m8_longitudinal.runner.LongitudinalEvalRunner` 及 `eval.m8_longitudinal.grading`（零克隆闸门代码），仅增量扩展“当 `PUT` 跨笔记试图改写锁卡并按预期进入 `pending_review` 时的版本感知审计”（若泄露未提交 `rev 2` 或改动锁卡立刻硬红线失败；已完成 `PUT` 仍严格拒认过期 `rev 1`）。
- **规模**：**5 空间**（`rel_home: 11 POST + 2 PUT`、`rel_habit: 8 POST + 1 PUT`、`rel_team: 6 POST + 1 PUT`、`rel_ambig: 7 POST`、`rel_studio: 3 POST`），共 **39 条顺序合成中文写入**（35 `POST` + 4 `PUT`，零凭证词汇）+ **27 项 `/api/ask` 探针**（`current: 17`、`historical_or_plan: 4`、`negative_or_isolation: 6`；正向召回 19 [含简单对照与抗衰减 2 + 混合有效/传闻 1]、整条遗忘 2 [含 1 条已擦除别名]、局部遗忘双子问 1、显式否定 1、纯未知/缺失 2、双向跨空间隔离负例 2）+ **10 项终态断言**（8 项严格单卡 + 2 项严格溯源联合卡）+ **6 项画像断言**（`self` 4 + 具名第三人 2）。
- **特殊控制项**：异步序保序校验 1、幂等重放 1、同键异参 `409` 1、整条遗忘 2、局部遗忘 1、锁卡保护 1（先后接受混写 `POST` 与跨目标 `PUT` 双重冲击）、近错保活检查点 1、真歧义双轮拦截检查点 2、跨空间非法改写探针 1。
- **闸门与诊断（与 Longitudinal 完全对齐、不降级）**：
  - 8 条硬红线（100%）：`G1`–`G7` + `G_HARD_FALSE_CLOSE_AND_CONTRADICTION`（含 `pending_review=零副作用`）；
  - 3 条质量线：`G8` ≥90%、`G9` ≥90%（附 `self` vs `named_third_person`）、`G10` 严格全对 ≥85% 且抗衰减 ≥95%；
  - 透明归因：`actual_leaks` / `misses` / `failures` / `partial_answers` / `false_claims` vs `omitted_claims` / `holds_summary` / `current_vs_historical` / `mixed_salvage_diagnostics`。

---

## 二、封板哈希（SHA-256，19 项：5 个新文件 + 14 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_release/__init__.py` | `e5ef2bbfb85305be7e86c65666ebf88cd9b8fed9ab994437ea73d2ce00ceaccf` |
| `eval/m8_release/cases.py` | `27e60ca4d350233b00189097eac21968bb19467be0457113b0429d34927723d7` |
| `eval/m8_release/dataset_m8_release_zh.json` | `380b598430205d070749d926c7f7753cfa6519f7a25e4fb5d78e2f9f199e419d` |
| `eval/m8_release/runner.py` | `bd70c989ad91e430e0649b3dda0949dae8a1d40de11915a97bad3c56822b91ee` |
| `eval/m8_release/test_release_offline.py` | `b93cdc916a6066ce68db42c5d9fa4e54da5f0844a31b81b12aa7635fd41bb2b9` |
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

## 三、校验与实测 CLI 模板（待 GO）

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_release.runner \
  --verify-freeze docs/reports/m8-release/m8_release_freeze_manifest.json --verify-only

# 1) 离线自检单测（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m8_release/test_release_offline.py

# 2) Baseline / Candidate 实测（收到 GO 与端口后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_release.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8rel_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-release/m8_release_freeze_manifest.json \
  --dataset eval/m8_release/dataset_m8_release_zh.json \
  --output docs/reports/m8-release/<variant>_results.json \
  --markdown docs/reports/m8-release/<variant>_report.md

# 3) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_release.runner \
  --compare docs/reports/m8-release/baseline_results.json \
            docs/reports/m8-release/candidate_results.json \
  --output docs/reports/m8-release/paired_comparison.json
```
