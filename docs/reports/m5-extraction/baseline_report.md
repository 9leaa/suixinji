# M5 双路 LLM 候选抽取独立评测与真实对照报告

> **评测数据集**：`eval/m5_extraction/dataset_m5_zh.json`（全集 **34 条**隔离合成中文样本，覆盖 4 类记忆混合、纯依赖回指、短/长混合句、跨路边界、合法一据多用、否定/时序、偏好例外、纯 T2 空消息与独立 T1 敏感词拦截）。
> **真实 LLM 小样本对照集**：8 条代表性非敏感合成样本（`m5_01`, `m5_05`, `m5_09`, `m5_14`, `m5_22`, `m5_29`, `m5_33`, `m5_34`），**严格跳过 T1 敏感样本不送模型**。
> **实测模型配置**：仅在本地进程内存按白名单读取测试配置 `EMBEDDING_BASE_URL`（校验为 DashScope 兼容端点）与 `DASHSCOPE_API_KEY`，使用 **`qwen-plus`**（原 DeepSeek 测试端点实测 45s 读超时无正文，已停止重试并按要求切换）。未输出、复制或导出任何密钥/URL，未改业务代码。
> **评分器反例单测**：`eval/m5_extraction/test_scorer_counterexamples.py` **8/8 全部通过（0.27s）**，覆盖极性禁原文兜底、归一化日期/小时精确校验、偏好 `exceptions` 结构化校验、一据多用零重复惩罚、混合句多余项拦截、T1 敏感拦截与 T2 空消息隔离、以及 `DualExtractor` 适配器 T1 不调用模型校验。

---

## 一、可复现命令

```bash
# 1. 运行评分器反例与适配器单测（8/8 通过）
PYTHONPATH=. ../server/.venv/bin/pytest eval/m5_extraction/test_scorer_counterexamples.py -v

# 2. 运行全量 34 题规则基线 + 8 题合成小样本真实 qwen-plus 四路对照
PYTHONPATH=. ../server/.venv/bin/python eval/m5_extraction/run_eval.py \
  --modes rule_offline_raw,rule_distributed_t2,single_llm,host_dual_llm,merged_dual_llm \
  --test-env-file ../server/environments/test/.env \
  --provider dashscope \
  --model qwen-plus \
  --output docs/reports/m5-extraction/baseline_results.json
```

---

## 二、同 8 条隔离合成小样本真实对照结果（`qwen-plus` vs 规则基线）

> **分母说明（subset_8）**：8 条样本包含 10 项独立金标（`task:2, preference:3, semantic:3, episodic:2`）、3 项依赖金标（1 条纯依赖 `m5_05` + 2 条混合句 `m5_09`/`m5_33`）、1 条纯 T2 空消息（`m5_29`）。

| 模式（版本） | 独立项 F1（分母=10） | 独立漏抽（未延后） | 独立误延后 `false_defer` | 依赖正确留给 T3（分母=3） | 混合完整率（分母=2） | T2 空消息正确 / 误送 T3 | 核心结构化槽位准确率 | 时间原话 `due_expr` | 时间归一化 `due_at` | 证据逐字率 | 平均调用数 / 并行重叠 | P50 / P95 延迟 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rule_offline_raw`**（纯规则） | 73.7% | 3 | 0 | 0 / 3 | 0.0% (0/2) | 100% / 0% | 50.0% | 0.0% | 0.0% | 100% | 0 / — | 0.03 / 2.07 ms |
| **`rule_distributed_t2`**（现行 T2 规则） | 66.7% | 3 | 2 | 3 / 3 | 0.0% (0/2) | 100% / 0% | 66.7% | 0.0% | 0.0% | 100% | 0 / — | 0.01 / 0.12 ms |
| **`single_llm`**（现行单路 `infer` · `qwen-plus`） | 75.0% | 0 | **4** | 3 / 3 | 0.0% (0/2) | **0% / 100%** | 66.7% | 0.0% | 100.0% | 100% | 0.62 / — | 556 / 10,042 ms |
| **`host_dual_llm`**（原宿主 `parallel_extraction` · `qwen-plus`） | 78.3% | 1 | 0 | 2 / 3 | **100.0%** (2/2) | 100% / 0% | 75.0% | 100.0% | 0.0% | 100% | 2.00 / 48.4% | 5,619 / 11,934 ms |
| **`merged_dual_llm`**（**M5 新 `DualExtractor` · `qwen-plus`**） | **84.2%** | 2 | **0** | **3 / 3** | **50.0%** (1/2) | **100% / 0%** | **100.0%** | **100.0%** | **100.0%** | **100%** | **1.75 / 56.0%** | **5,230 / 10,954 ms** |

### 全量 34 题规则基线补充（含 T1 敏感隔离与 T2 空消息严格拆分）

| 模式（full_34） | 独立项 F1（分母=35） | 独立漏抽 / 误延后 | 依赖留给 T3（分母=11） | 混合完整率（分母=6） | T2 纯空消息（分母=3） | **T1 敏感拦截（独立分母=1）** | 核心槽位 / 时间原话 / 时间归一化 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`rule_offline_raw`** | 67.6% | 11 / 0 | 0 / 11 (0%) | 0.0% (0/6) | 33.3% (1/3) | 100.0% (1/1) | 70.6% / 0.0% / 14.3% |
| **`rule_distributed_t2`** | 63.3% | 10 / 6 | 10 / 11 (90.9%) | 0.0% (0/6) | 33.3% (1/3) | 100.0% (1/1) | 76.9% / 0.0% / 16.7% |

---

## 三、`merged_dual_llm`（M5 新版 `DualExtractor`）实测亮点与暴露出的 3 个真实问题

### 实测显著提升
1. **核心结构化字段全满贯**：在已命中项上，极性/例外/负责人（**100%**）、时间原话 `due_expression`（**100%**）、程序归一化 `due_at`（**100%**）、证据逐字率（**100%**）全部通过严格校验，彻底解决了 `single_llm` 无时间原话、`host_dual_llm` 无时间归一化且缺 `exceptions`、`rule` 归一化错误的问题。
2. **零误延后 & 零空消息误送 T3**：`false_defer = 0`、`t2_empty_misroute = 0%`，且纯依赖短句 `m5_05`（「刚才那个改到周五。」）被 `_REFERENCE` 精确门控跳过模型（0 LLM 调用，把平均调用数压到 `1.75`），未影响短混合句 `m5_33`（「那个改到周五，我不喜欢咖啡。」）进入双路并行。
3. **真并行重叠**：两路实测重叠率 **56.0%**，P50 延迟 **5.23s**（低于原宿主双路的 5.62s）。

### 实测暴露出的 3 个具体失败案例（供 M5 业务代码修复参考）
1. **`m5_22_pref_cond_exception`（「我很喜欢吃川菜，但是胃不舒服的时候完全不吃辣。」）→ `error`（A 路校验报错导致整条失败）**
   - **根因**：`memory/dual_extraction.py:137` 校验 `x not in row.evidence_span for x in row.exceptions`。模型把前半分句放进 `evidence_span`、把后半例外放进 `exceptions`，尽管例外原话逐字存在于整条消息 `raw` 中，却不在 `evidence_span` 子串内，触发 `ValueError("invalid preference evidence")` 导致整条报错。
   - **建议**：改为校验 `x not in raw`（整条可见原文），或在 A 路提示词明确要求偏好 `evidence_span` 必须同时覆盖条件与例外子句。
2. **`m5_33_short_mixed_comma`（「那个改到周五，我不喜欢咖啡。」）→ B 路跨路越界多抽了一条 `semantic: 用户不喜欢咖啡`**
   - **现象**：A 路完美抽出 `preference: 关于咖啡的偏好`（`negative`）并把 `那个改到周五` 放进 `pending_fragments`；但 B 路同时重复吐出了一条 `semantic: 用户不喜欢咖啡。`，因混合完整率严格检查多余预测导致该条判负（`extra_pred=1`）。
   - **建议**：在 B 路提示词增加显式反例（“喜欢/不喜欢/偏好某物全部归 A 路，B 路严禁输出”），并在汇合层保留诊断观测。
3. **`m5_34_same_evidence_fact_and_episode`（「昨天正式入职星云实验室担任算法研究员了。」）→ 仅抽 `episodic`，未抽 `semantic` 工作单位**
   - **现象**：`DualExtractor` B 路提示词明确写了“只提取明确说出的内容，不根据事件推断长期状态”，因此仅产出 `episodic` 而省略 `semantic(workplace)`。这属于**有意的产品语义取舍**（若设计预期入职/搬家仅落 `episodic`、由检索层综合回答则属正常；若预期同步更新当前 `workplace`/`residence` 则需微调该句提示词）。

---

## 四、评测范围限制与后续验收项
- **样本规模限制**：本次真实 LLM 对照限定在 **8 条隔离合成小样本**（避免全量外部调用消耗），统计波动较大，且未统计 `total_tokens`（当前 `LLMHelper.chat` 返回纯字符串未透出 `usage`）。
- **单路/故障待补测**：尚未对 `DualExtractor` 的单路失败 checkpoint 复用、乱序到达、提取中编辑升 `revision` 与遗忘清理做隔离故障注入回归（待业务侧接通 `distributed_write.py` 集成后单独报告，不与真实 LLM 质量混报）。
- **其他模型待验证**：`../server/environments/test/.env` 中的 DeepSeek 测试端点在 `urllib` 与 `OpenAI SDK` 下均出现 15s–45s 读超时，仅作为阻塞记录未产出假数据。
