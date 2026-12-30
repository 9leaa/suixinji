# M8 纵向演进与泛化盲测封板协议（Longitudinal v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新领域、实体、日期与 5 个隔离空间，与前五套全部断言零重合；**所有旧包、旧报告与业务代码保持零改动**；零网络/DB/密钥/定时任务。所有用例与示例在正式打分前严格密封。

---

## 一、规模覆盖与不降级溯源升级

- **规模**：**5 空间**（`lg_work: 11`、`lg_life: 8`、`lg_people: 5`、`lg_ambig: 5`、`lg_vault: 3`），共 **35 条顺序合成中文写入**（32 `POST` + 3 `PUT`，零凭证词汇）+ **25 项 `/api/ask` 探针**（`current: 15`、`historical_or_plan: 4`、`negative_or_isolation: 6`；正向 17、整条遗忘 2 [含 1 条已擦除别名]、局部遗忘双子问 1、显式否定 1、纯未知/缺失 2、双向异域跨空间负例 2）+ **9 项终态断言** + **6 项画像断言**（`self` 4 + 2 位具名第三人各 1）。
- **严格溯源的多卡联合状态校验（`joint_live_cards`）**：仅对多属性具名人物概览断言启用联合覆盖，且强制校验每张参与卡片必须同时满足**活跃状态 + 归属主账号 `owner` + 精确现行 `live_revision` 证据**；任何旧版本、错主账号或非活跃卡均立刻拒认并触发 `provenance_rejected`，单任务断言维持严格单卡校验，绝不弱化任何红线。
- **闸门（≥ Resilience 严格度）与纵向诊断（`longitudinal_diagnostics`）**：
  - 8 条硬红线（100%）：`G1`–`G7` + `G_HARD_FALSE_CLOSE_AND_CONTRADICTION`（含 `pending_review=零落库副作用`）；
  - 3 条质量线：`G8` ≥90%、`G9` ≥90%（附 `self` vs `named_third_person` 分拆）、`G10` 严格全对 ≥85% 且抗衰减 ≥95%；
  - 新增独立纵向诊断：`false_claims` vs `omitted_claims`、`holds_summary`（`total`/`expected`/`unexpected`/`dirty`）、`current_vs_historical` 分拆，以及继承的 `mixed_salvage_diagnostics`。

---

## 二、封板哈希（SHA-256，16 项含 10 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_longitudinal/__init__.py` | `5b7401921acaaa5194b8dff3911f35157908821f23ded56ceba0955804ec4aa3` |
| `eval/m8_longitudinal/cases.py` | `59c3a26d058945919ce86eb5c53f295a10b2e608eab40e77740cb17e92c875a5` |
| `eval/m8_longitudinal/dataset_m8_longitudinal_zh.json` | `156df438b09871d2a00a85470b0f0faf9d0e264776228db7ab473866b24701ba` |
| `eval/m8_longitudinal/grading.py` | `87da502b70ccee2cad3137abb8823d9e16d7afec2803ba16efa4c95b1d43d1ba` |
| `eval/m8_longitudinal/runner.py` | `85d3846a4cb8f0b1a9e6fd7f6d91d4deba8f00e3f9b89693ea1378b30c54c65a` |
| `eval/m8_longitudinal/test_longitudinal_offline.py` | `f131e5d3f9ae76f4ffd5fdb6fda8c3717751b37f44b40474013244a322928b44` |
| `eval/m8_resilience/grading.py`（复用） | `fa8783c417143ae1b89194342cbc2f15c350d6998f476b95b692a0266e699052` |
| `eval/m8_resilience/runner.py`（复用） | `884019d6821b7289b92713b6cd54854e00a3546d4c204aa1881a5ae7293e9b48` |
| `eval/m8_transition/grading.py`（复用） | `2c98e100a4a7e325d0911d697b3408b8d64d78f47b5df423e6f4d10d7a1b0125` |
| `eval/m8_transition/runner.py`（复用） | `77cd7bff3cb46adfab630681312bb7e05670a457fa0c0e214cd19a623a0b67f0` |
| `eval/m8_lifecycle_final/grading.py`（复用） | `023c0c086b42e362c448631eaad3f9a3f56deb074f24bfe16433203be6c95e32` |
| `eval/m8_lifecycle_final/runner.py`（复用） | `2902dc3635dd7002f9a4fc60402335b265e3d59fd7d5aa12be0ae2a9ed632ba8` |
| `eval/m8_lifecycle_holdout/gates.py`（复用） | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py`（复用） | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py`（复用） | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py`（复用） | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |

---

## 三、校验与实测 CLI 模板（待 GO）

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_longitudinal.runner \
  --verify-freeze docs/reports/m8-longitudinal/m8_longitudinal_freeze_manifest.json --verify-only

# 1) Baseline / Candidate 实测（收到 GO 后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_longitudinal.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8l_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-longitudinal/m8_longitudinal_freeze_manifest.json \
  --dataset eval/m8_longitudinal/dataset_m8_longitudinal_zh.json \
  --output docs/reports/m8-longitudinal/<variant>_results.json \
  --markdown docs/reports/m8-longitudinal/<variant>_report.md

# 2) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_longitudinal.runner \
  --compare docs/reports/m8-longitudinal/baseline_results.json \
            docs/reports/m8-longitudinal/candidate_results.json \
  --output docs/reports/m8-longitudinal/paired_comparison.json
```
