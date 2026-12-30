# M8 Field 最终紧凑成对留出盲测封板协议（Field v1，待 GO）

> **当前状态**：`FROZEN_AWAITING_GO`。全新日常真实语境、领域与 5 个隔离空间，与前九套（`m8_lifecycle` 至 `m8_endurance`）全部文本、金丝雀词、空间名与 ID 100% 零重合；**所有旧套件、历史报告与业务代码保持零改动**；零网络/DB/密钥/定时任务。所有用例原文与标准答案在收到显式 GO 前严格密封。

---

## 一、紧凑复用与规模摘要

- **零克隆复用 `m8_endurance`**：[eval/m8_field/runner.py](../../../eval/m8_field/runner.py) 仅作薄适配，直接导入并继承未改动的 `eval.m8_endurance.runner.EnduranceEvalRunner`（完整沿用 `LivenessLedger` 版本感知局部遗忘终态证明、字面连续引文检查、`G1`–`G10` + `G_HARD_FALSE_CLOSE_AND_CONTRADICTION` 全套红线与质量线）。
- **规模（紧凑、适合窗口内成对实测）**：
  - **5 隔离空间**：`fd_task`（10 `POST` + 2 `PUT`）、`fd_life`（6 `POST`）、`fd_team`（5 `POST` + 1 `PUT`）、`fd_split`（4 `POST`）、`fd_safe`（2 `POST`）。
  - **30 条顺序合成中文写入**（27 `POST` + 3 `PUT`，零凭证词汇，位于 `24–30` 区间）：含自然多人交接与别名、多步状态演进、带例外偏好撤回与保活、相对顺延与近错硬负例、外部公告 `PUT` 与主体搬迁 `PUT`、跨笔记 `PUT` 撞锁、待审 `r1` 经字面连续局部遗忘恢复 `r2`、普通局部遗忘双子问、整条遗忘擦除别名、歧义显式拒改与消歧取消、纠偏/过期/传闻混写、双向跨空间隔离与越权改写探针。
  - **25 项 `/api/ask` 探针**（`current: 18`、`historical_or_plan: 3`、`negative_or_isolation: 4`；正向召回 19 [含抗衰减 2、混合有效/传闻 1、简单对照]、显式否定 1、纯未知负例 1、局部遗忘双子问 1、整条遗忘负例 1、双向跨空间隔离负例 2）。
  - **9 项终态断言**（6 严格单卡 + 3 严格溯源 `joint_live_cards`；叠加 1 项异步序保序，G8 分母 10）+ **6 项画像断言**（`self` 4 + 具名第三人 2）。

---

## 二、封板哈希（SHA-256，28 项：5 个新文件 + 23 个复用模块）

| 文件 | SHA-256 |
| :--- | :--- |
| `eval/m8_field/__init__.py` | `74d9a1655e36ccc52c96ea14e8659dc436791fcae1331298916134468dac46a2` |
| `eval/m8_field/cases.py` | `70c56d222fbca42a07678757b9932b422a8bd7532ba5a6455c17e25b5fc8b9c5` |
| `eval/m8_field/dataset_m8_field_zh.json` | `3338351d3d3675deb9ca51731d6ee28ff9637e55593332f8797dd2be0da03d19` |
| `eval/m8_field/runner.py` | `931714aedd0ea83a1b96130a500836174a6f326bbfad9e8a2e6ec370a2ed75a2` |
| `eval/m8_field/test_field_offline.py` | `e065303a2c0f4d3ee9c2e8a888156e34c2f831a8c2cdb4d3aff7768c0f163e8e` |
| 23 个复用模块（`m8_endurance` ~ `m8_lifecycle_holdout`） | 完整记录于 `m8_field_freeze_manifest.json`（28/28 校验零改动） |

---

## 三、核验与实测 CLI 模板（待 GO）

```bash
# 0) 28 项封板指纹核验（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_field.runner \
  --verify-freeze docs/reports/m8-field/m8_field_freeze_manifest.json --verify-only

# 1) 离线校验与真实构造函数无网络冒烟（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/pytest -q eval/m8_field/test_field_offline.py

# 2) Baseline (M8.12) / Candidate (Final) 实测（收到 GO 与新端口后依次执行）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_field.runner \
  --variant baseline|candidate --base-url http://127.0.0.1:<PORT> \
  --space-prefix m8fd_<variant>_<TAG> --poll-timeout 240 \
  --verify-freeze docs/reports/m8-field/m8_field_freeze_manifest.json \
  --dataset eval/m8_field/dataset_m8_field_zh.json \
  --output docs/reports/m8-field/<variant>_results.json \
  --markdown docs/reports/m8-field/<variant>_report.md

# 3) 成对对比（零 HTTP）
PYTHONPATH=. ../server/.venv/bin/python -m eval.m8_field.runner \
  --compare docs/reports/m8-field/baseline_results.json \
            docs/reports/m8-field/candidate_results.json \
  --output docs/reports/m8-field/paired_comparison.json
```
