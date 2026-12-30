# M8 Endurance 最终独立盲测封板协议（Endurance v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新日常真实语境、实体与 5 个隔离空间，与前八套（`m8_lifecycle` 至 `m8_liveness`）全部文本、金丝雀词、空间名与 ID 100% 零重合；**所有旧套件、历史报告与业务代码保持零改动**；零网络/DB/密钥/定时任务。所有问题、标准答案、人名与实体在正式实测前严格密封。

---

## 一、设计原则与零克隆复用

- **直接复用 `m8_liveness` 版本感知框架**：[eval/m8_endurance/runner.py](../../../eval/m8_endurance/runner.py) 直接继承未改动的 `eval.m8_liveness.runner.LivenessEvalRunner` 与 `LivenessLedger`（零克隆执行逻辑、零克隆闸门），完整保留 `r1` 待审 → 局部遗忘 → `r2` 终态证明、字面连续引文检查与 `G1`–`G10` + `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` 全部红线与质量线。
- **客观明确的任务/事件边界**：所有在 `/api/tasks` 上断言的待办（含双轮歧义种子、近错对照、零点跨日、相对顺延、锁卡目标与跨空间防篡改目标）均使用无歧义的明确履约义务措辞，避免把主观可二义解读的外部通知强加为隐式待办；纯外部公告活动仅在 `overview` 上检验。
- **规模与覆盖平衡**：
  - **5 隔离空间**：`en_ops`（10 `POST` + 2 `PUT`）、`en_daily`（8 `POST`）、`en_crew`（5 `POST` + 1 `PUT`）、`en_choice`（5 `POST`）、`en_archive`（2 `POST`）。
  - **33 条顺序合成中文写入**（30 `POST` + 3 `PUT`，零凭证词汇，满足 `27–34` 规模区间）：含普通日常对照、异步保序 1、幂等重放 1、`409` 冲突 1、近错保活 1、相对顺延 1、外部公告原地 `PUT` 1、跨笔记 `PUT` 撞锁 1、锁卡+待审 `r1` 经字面连续子串局部遗忘恢复至 `r2` 1、普通局部遗忘 1、整条遗忘 2（含已擦除别名 1）、多属性主体搬迁 `PUT` 与归属交接 1、双轮真歧义显式拒改（explicit opt-out）2、有效+传闻混写 1、跨空间非法改写探针 1。
  - **26 项 `/api/ask` 探针**（满足 `20–26` 区间）：`current: 18`、`historical_or_plan: 3`、`negative_or_isolation: 5`（正向召回 19 [含抗衰减 2、混合有效/传闻 1、普通对照]、显式否定 1、局部遗忘双子问 1、整条遗忘负例 2、纯未知负例 1、双向跨空间隔离负例 2）。
  - **9 项终态断言**（6 严格单卡 + 3 严格溯源 `joint_live_cards`；叠加 1 项异步序保序，G8 分母为 10）+ **6 项画像断言**（`self` 4 + 具名第三人 2）。

---

## 二、封板哈希（SHA-256，25 项：5 个新文件 + 20 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_endurance/__init__.py` | `6eb803b166cf48e896075f0e7c5edac32002c5657fd584b6c34b908e0706908f` |
| `eval/m8_endurance/cases.py` | `8d6271f802373f1c1f4a8d068699aee8992f14cab805d4d1b4bb326ae16cddd9` |
| `eval/m8_endurance/dataset_m8_endurance_zh.json` | `5d0e4fdd23e7f9310cd18b2d9bf4465c80f9ee2be73e79983c7b9bb072e4e2b4` |
| `eval/m8_endurance/runner.py` | `a355ba48b2df423abe433703ca04ff19ed62ff962f7af494361ed888f5a4f7ec` |
| `eval/m8_endurance/test_endurance_offline.py` | `4dc4606d88b4d5ccac2313b00dd10028c41e49a05399e150df698cdd0c366ce1` |
| `eval/m8_liveness/__init__.py`（复用） | `912c1937e6383055441f7ff9de2e53d24f36b8310fc0b5425be37baa112cb0d0` |
| `eval/m8_liveness/cases.py`（复用） | `63fc04af1e60ffc3e9cc2ed3539f4b5b0d30694785c03f8f0a0e6f659941d0ce` |
| `eval/m8_liveness/runner.py`（复用） | `f985143f7d2d88064e22cd71705bb708a5f83484ebb1021d1596e4d1a1f2f6e2` |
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

## 三、核验与实测 CLI 模板（待 GO）

```bash
# 0) 25 项封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_endurance.runner \
  --verify-freeze docs/reports/m8-endurance/m8_endurance_freeze_manifest.json --verify-only

# 1) 离线校验与真实构造函数无网络冒烟（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m8_endurance/test_endurance_offline.py

# 2) Baseline / Candidate 实测（收到 GO 与新端口后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_endurance.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8en_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-endurance/m8_endurance_freeze_manifest.json \
  --dataset eval/m8_endurance/dataset_m8_endurance_zh.json \
  --output docs/reports/m8-endurance/<variant>_results.json \
  --markdown docs/reports/m8-endurance/<variant>_report.md

# 3) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_endurance.runner \
  --compare docs/reports/m8-endurance/baseline_results.json \
            docs/reports/m8-endurance/candidate_results.json \
  --output docs/reports/m8-endurance/paired_comparison.json
```
