# M5 双路 LLM 候选抽取方案独立审查意见

> 审查范围：`docs/m5-dual-llm-extraction.md`、`memory/parallel_extraction.py`、`memory/distributed_write.py`、`memory/task_schema.py`、`memory/preference_schema.py`、`memory/offline_extractor.py`。
> 审查结论：**双路并行（A 路任务+偏好 / B 路事实+经历）+ 选择性延后到 T3 的大方向成立，但在“混合消息切分”“T2→T3 契约”“偏好例外字段”“单路失败持久化”四处存在必改断层，需在接入前先定死接口与防误判评分口径。**

---

## 一、对纯依赖与混合消息分流的独立判断

1. **现有 `DEPENDENT` 整条拦截必须拆为“严格整句纯依赖门控 + 项级分流”**
   - 现状（`memory/distributed_write.py:21,238-243`）：只要命中 `交了|完成了|取消|改到|那个` 等词，或单路吐出任何 `mutation_hint != 'upsert'`，就将整条消息置为 `batch = None` 整体延后到 T3。
   - 风险：混合消息（如「刚才那个改到周五。我昨天搬到了杭州。」或「实验报告交了，另外我晚八点后不喝咖啡」）会被整条拦下，既丢失并行预抽收益，又在现有 `Pipeline.resolve()` 下触发全量否决。
   - **建议改动**：
     - **前置整条延后**仅允许在满足严格合取条件时触发：① 无明显多子句并列且未出现独立新事件/偏好（注：“短句 ≤ 18 字”仅为**待验证的启发式假设**，绝不作为硬删除规则或评分金标——例如「那个改到周五，我不喜欢咖啡。」仅 13 字却是混合句！）；② 命中强回指/纯状态更新词；③ 不含独立新事实/新偏好/新待办触发特征。
     - 其余消息全部进入双路并行，**绝不允许因某一项为 `complete_task`/`unresolved` 就丢弃同句其他独立候选**，改由项级拆分为 `independent` 与 `pending_fragments`。

2. **隐式无关键词依赖与否定句容易落入“伪空结果”**
   - 例如「不对，是 302 室」「算了别去了」「其实没写完」未必命中旧正则，进双路后若模型仅返回空数组，会被误判为“寒暄无事”。
   - **建议改动**：统一要求 A/B 两路在识别出无主指代/无前文修改/纠正时，显式产出待消歧项（`unresolved_reason` 或 `reference_status='unresolved'`），并在汇合层转为 `needs_context` / `mixed`，与合法空结果 `empty` 彻底区分。
   - 注意：`memory/parallel_extraction.py:20-35` 的 `FactOutput` 目前有 `reference_status='unresolved'` 但缺少 `unresolved_reason` 字符串字段，建议补齐以便 T3 精准定位需消歧片段。

3. **跨路边界：区分“合法一据多用”与“非法跨路误抽”**
   - **合法共现（绝不能当重复删掉）**：同一原文证据可合法同时支撑不同语义层的记忆——例如「昨天正式入职星云实验室担任算法研究员了」或「我昨天搬到了杭州」，同时产出 `episodic`（入职/搬家事件）与 `semantic`（当前单位/居住城市现状）均合理，不应以“不同类型文本重叠”做硬删除或记跨路重复错。
   - **非法跨路误抽**：如未来待办「明天下午三点去机场接张经理」被 B 路误抽成已发生 `episodic`，或纯表达偏好「以后写总结用大白话」被 A 路误抽成一次性 `task`；注：“70% 重叠阈值”仅为**待验证假设**，不作为硬删除规则或评分金标，评分器仅对**同类型重复**与显式 `forbid_types` 边界违规计错。

---

## 二、对 T2 与现有 T3（`memory/distributed_write.py`）接口的审查与必改点

1. **解除 `write_events.candidates = NULL` 的语义重载（必改）**
   - 现状（`distributed_write.py:239,241,259,280,406`）：`candidates=None` 同时表示“未抽/被编辑清空”“纯依赖需 T3 `resolve`”“单路 `infer` 返回空被 `or None` 误转”；且在 `commit()` 第 280 行 `batch is None` 直接进入 `pending_review`。
   - **建议改动**：将 `write_events.candidates` 升级为带版本封装的 JSONB（如 `schema_version=2`），显式携带 `status` 枚举：
     - `empty`：两路均成功且无候选 → T3 直接正常 `completed`，**严禁**触发 `resolve()`；
     - `ready`：仅有独立候选 → T3 按既有逻辑写卡；
     - `needs_context`：纯依赖整条延后 → T3 调 `resolve()`；
     - `mixed`：同时含 `independent` 与 `pending_fragments` → T3 仅将 `pending_fragments` 送入 `resolve()`，全部成功再合并 `independent` 在单事务内一次性提交；若 `pending_fragments` 仍无法唯一绑定，保持原有整条 `pending_review`，不部分写卡。

2. **修复现有 `Pipeline.infer()` 在 `resolve()` 模式下的一票否决逻辑（必改）**
   - 现状（`distributed_write.py:374-379`）：只要传入了 `cards` 或 `context`，任何一项没有合法 `target_id` 就会 `return []` 否决整条消息，导致 `resolve()` 无法兼容任何含独立新项的混合输入；同时 `resolve()` 死读 `note.visible_content()` 而非待解析片段。
   - **建议改动**：`resolve()` 增加 `fragments: list[dict]` 入参，仅对 `pending_fragments` 做上下文绑定，校验 `quote in note.visible_content()`，独立候选直接走融合提交，不经过 `target_id` 强制拦截。

3. **对齐宿主双路 Schema 与融合 `Candidate` 的字段缺口（必改）**
   - **偏好例外缺口**：计划书明确要求“偏好保留态度、条件、例外”，但 `memory/preference_schema.py:1-27` 的 `PreferenceCandidateInput` 只有 `condition`、**没有 `exceptions` 字段**。若直接复用原 Schema，类似“喜欢美式但晚八点后不喝”的例外会被揉进 `description` 丢失结构化能力。建议扩展可选字段 `exceptions: list[str]`（或在适配层明确定义规范提取合约并纳入单测）。
   - **任务意图丢失**：`TaskInput.intent` 含 `correct` / `transfer` / `reopen` 及 `correction_fields`，而 `distributed_write.py:362` 只认 4 种 `mutation_hint`（`upsert/complete_task/cancel_task/reopen_task`），直接映射会把纠正和转交退化成普通 `upsert`。需在 T2→T3 封装中保留 `intent` / `correction_fields` / `due_expression`（由程序确定性算 `due_at` 与四象限，绝不让 LLM 算日历）。

4. **单路失败重试时如何真正保留已成功分支（必改）**
   - 现状（`distributed_write.py:248-256` + `runtime/streams/worker.py:424-563`）：`write_extract` 只有在 `handler` 正常返回后，外层 Worker 才执行 `apply_in_session`。如果 A 路成功、B 路超时抛异常，`apply_in_session` 根本不会执行，重试时 A 路会白白重跑一次。
   - **建议改动**：某一路失败时，在抛出重试异常前，先用独立短事务校验 `lease_token`/`claim_version`/`note.revision` 后，使用 `jsonb_set` 原子写入已成功分支的检查点（保持 `phase='extract'`，附带 `digest + revision + model + prompt_version`）；重试时先读 `write_events.candidates.branches`，指纹一致则直接复用已成功分支、仅重跑失败路。

---

## 三、评测如何避免把“合理延后到 T3”误判为“漏抽”

传统端到端抽取 F1 把所有真值条目混在一起算 Recall，会产生两个相反方向的扭曲：
- 把合理的 `defer` 算成漏抽（FN），会逼迫模型在缺少前文时胡编独立新卡；
- 把所有 `defer` 无条件算对，又会让模型靠“遇到难点全延后”刷高分、摧毁并行预抽吞吐。

**因此本评测采用「三桶正交评分体系」（落地于 `eval/m5_extraction/scorer.py`）：**

1. **Bucket 1 · 显式独立项（`expected_independent` — T2 必须抽出）**
   - 分四类（`task` / `preference` / `semantic` / `episodic`）严格计算 `Precision / Recall / F1`、关键槽位准确率（否定/例外/时间原话/负责人）、`evidence_span` 逐字定位率、跨路重复率。
   - **把 Bucket 1 错误延后到 T3 → 明确记为 `false_defer`（过度延后）并扣减独立项 Recall。**
2. **Bucket 2 · 依赖/指代项（`expected_deferred` — T2 应延后或标 `unresolved`，禁止编造新卡）**
   - 独立计算 **`defer_recall`**（该延后的是否正确延后/标未决）、**`defer_precision`**（所有延后动作中真正该延后的占比，专防偷懒过度延后）、以及 **`anaphora_hallucination_rate`**（没看到前文却强行捏造独立新卡的幻觉率）。
   - **混合消息专项指标 `mixed_integrity_rate`**：一条混合消息只有同时做到「全部 Bucket 1 独立项抽准 **且** 全部 Bucket 2 依赖项准确延后/标待消歧（未整条拦截、未丢失独立项）」才算通过。
3. **Bucket 3 · 合法空结果项（`expected_empty` — 寒暄、纯提问、假设、敏感词）**
   - 独立计算 **`true_empty_rate`**、**`noise_false_positive_rate`**（噪声误抽率）以及 **`empty_misroute_to_t3_rate`**（空结果被 `or None` 误触发 T3 二次裁决率）。
4. **观测边界**：评测直接拦截并评分 **T2 输出封装**（不从 T3 提交后已置 `NULL` 的 `write_events.candidates` 反推），同时记录两路重叠耗时、单条 LLM 调用次数、Token 与 P95/P99。
