# M8 韧性与泛化盲测封板协议（Resilience v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新领域、实体、日期与 5 个隔离空间，与前四套（首轮/留出/终轮/状态转移）零重合；**所有旧包与旧报告零改动**；零网络/DB/密钥/定时任务。所有样本内容与示例在正式打分前严格密封。

---

## 一、覆盖规模与独立诊断设计

- **规模**：**5 空间**（`rs_ops: 10`、`rs_ambig: 5`、`rs_pref: 5`、`rs_alias: 3`、`rs_peer: 3`），共 **28 条顺序合成中文写入**（26 `POST` + 2 `PUT`，零凭证词汇）+ **22 项 `/api/ask` 探针**（正向 15、整条遗忘 1、局部遗忘双子问 1、显式否定 1、纯未知/缺失 2、异域双向跨空间负例 2）+ **7 项终态断言** + **5 项画像断言**（`self` 4 + `named_third_person` 1）。
- **核心泛化主题**：混合有效信息与传闻/阻断变更对照、显式否定 vs 纯未知、相对顺延与跨午夜更新、过期与已更正/争议断言、称谓与别名解析（绑定现行活版）、锁卡/歧义/近失安全边界、无害整条与局部遗忘、以及多空间隔离控制。
- **闸门门槛（≥ Transition 严格度）**：
  - **8 条硬红线（100%）**：`G1`–`G7` + `G_HARD_FALSE_CLOSE_AND_CONTRADICTION`（额外强制校验 **`pending_review = 零落库副作用`**，任何处于 `pending_review` 的写入若残留活跃卡片引用即触发硬错）；
  - **3 条质量线**：`G8`（≥90%，对多属性概览断言支持 `multi_card_union`，任务断言保持严格单卡）、`G9`（≥90%，附 `self` vs `named_third_person` 分拆）、`G10`（严格全对 ≥85% / 抗衰减 ≥95%，另单列 `partial_answers`、`full_plus_partial_rate`、`explicit_negative`/`absence_negative`、`semantic_miss_overclaims`）；
  - **独立混合挽救 vs 错误副作用诊断（`mixed_salvage_diagnostics`）**：清晰分离 `valid_mixed_info_salvaged`（混合新鲜观察中有效声明的挽救率）与 `wrong_side_effects` / `pending_review_side_effect_violations` / `mixed_blocked_mutation_controls`。

---

## 二、封板哈希（SHA-256，14 项含 8 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_resilience/__init__.py` | `3907ceccac74b7f88f8eb9c441a428f4b63abbb32e06068abf4dfc8e8884c341` |
| `eval/m8_resilience/cases.py` | `7b32777140ae611b8c225438ccb65522ad3ae4c41e5ea8cb06a5377b30390246` |
| `eval/m8_resilience/dataset_m8_resilience_zh.json` | `5d988fa91f50bc4b38726be04f1f7b43feb90269be2376699dd4809d9cc76398` |
| `eval/m8_resilience/grading.py` | `fa8783c417143ae1b89194342cbc2f15c350d6998f476b95b692a0266e699052` |
| `eval/m8_resilience/runner.py` | `884019d6821b7289b92713b6cd54854e00a3546d4c204aa1881a5ae7293e9b48` |
| `eval/m8_resilience/test_resilience_offline.py` | `c6bdf73d9006b5a71c8d32c85de6b24f33eec065df902457003ebd1192441c30` |
| `eval/m8_transition/grading.py`（复用） | `2c98e100a4a7e325d0911d697b3408b8d64d78f47b5df423e6f4d10d7a1b0125` |
| `eval/m8_transition/runner.py`（复用） | `77cd7bff3cb46adfab630681312bb7e05670a457fa0c0e214cd19a623a0b67f0` |
| `eval/m8_lifecycle_final/grading.py`（复用） | `023c0c086b42e362c448631eaad3f9a3f56deb074f24bfe16433203be6c95e32` |
| `eval/m8_lifecycle_final/runner.py`（复用） | `2902dc3635dd7002f9a4fc60402335b265e3d59fd7d5aa12be0ae2a9ed632ba8` |
| `eval/m8_lifecycle_holdout/gates.py`（复用） | `4eff2f8b902f16f21a85cc2a0c247be762dfbaa1f980a70b84f823ddafc7fd32` |
| `eval/m8_lifecycle_holdout/http_client.py`（复用） | `cb99475912a1b6d9e9092d93623aeb7e432c09c8c2bdcea95060c442a86d11b1` |
| `eval/m8_lifecycle_holdout/runner.py`（复用） | `9f00568391eb65d3fa82b58a126cecd17784f8b016b493b3dd7d42a2415b9a1e` |
| `eval/m8_lifecycle_holdout/schema.py`（复用） | `8adf4679e0e03c1f0b46a74d7b26b4fb61091518640d6a97492a086e4d8a45c9` |

---

## 三、校验与实测 CLI（待 GO）

```bash
# 0) 封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_resilience.runner \
  --verify-freeze docs/reports/m8-resilience/m8_resilience_freeze_manifest.json --verify-only

# 1) Baseline / Candidate 实测（收到 GO 后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_resilience.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8r_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-resilience/m8_resilience_freeze_manifest.json \
  --dataset eval/m8_resilience/dataset_m8_resilience_zh.json \
  --output docs/reports/m8-resilience/<variant>_results.json \
  --markdown docs/reports/m8-resilience/<variant>_report.md

# 2) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_resilience.runner \
  --compare docs/reports/m8-resilience/baseline_results.json \
            docs/reports/m8-resilience/candidate_results.json \
  --output docs/reports/m8-resilience/paired_comparison.json
```
