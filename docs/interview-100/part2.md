# 融合版顶级项目深挖 · 第2卷：双路 LLM 抽取与记忆分类（Q021–Q040）

### Q021 面对“听说老顾跳槽去晨星了，那个设计评审先别取消、往后推一天，我平时不喝咖啡但加班除外”这类多意图消息，当前代码里默认生效的是哪条抽取路径，双路 v3 是如何激活的？

**专业回答** 按当前工作树源码核对，默认并非双路 v3。分布式写入 `build_pipeline` 中 `WRITE_EXTRACT_MODE` 代码默认值仍是 `single`；必须显式设 `WRITE_LLM=1` 和 `WRITE_EXTRACT_MODE=dual_v3`（如评测启动脚本）才激活 `AnchoredExtractor`，设为 `dual` 走旧版 M5/M6 `DualExtractor`，只有默认单路关闭 LLM 才走离线规则。指定双路却没设 `WRITE_LLM=1` 时，抽取和提交进程会报错退出；若连分布式开关都未开，`merged_eval_api.py` 走同步引擎，而老宿主 `extractor.py` 仅在 `FACT_MEMORY_ENABLED` 开启时调 `extract_parallel`。对题中这条混合消息，旧单路遇到“那个”“取消”会被 `DEPENDENT` 正则整条推迟到 T3；激活 `dual_v3` 后则先在 T1 落盘 `write_events`，再由 T2 并行发给 A/B 两路拆出独立偏好与锚定变更，且刻意不传入历史与旧卡。

**白话** 代码里默认还是单路开关，只有同时打开 `WRITE_LLM=1` 和 `WRITE_EXTRACT_MODE=dual_v3` 才会真正走最新锚定双路。

**依据** apps/write_worker.py:109-128 build_pipeline; apps/merged_eval_api.py:42-55; scripts/locomo_lab.py:181; memory/distributed_write.py:24 DEPENDENT, 456-470 handle; memory/extractor.py:766-775 extract_llm_candidates; memory/anchored_extraction.py:1395-1411 AnchoredExtractor

### Q022 既然 `dual_v3` 在 T2 阶段不给历史消息也不给旧卡，A/B 两路靠什么契约防止越界——比如 B 路把“不喝咖啡”当客观事实，或 A 路把“听说老顾跳槽”塞进任务？

**专业回答** 两路靠强类型契约和提示词隔离，但源码看它只防字段越界、防不住语义抢跑。`AnchoredExtractor` 将 A 路锁在 `IntentLane`（偏好、变更、待办、打算、引用），B 路锁在 `ObservationLane`（事实、经历、引用），均继承 `extra="forbid"` 的 `Wire`，经 `strict_schema` 去默认值且全字段 `required`，回包后再由 `_call` 跑 `model_validate(..., strict=True)`。前例里 A 路把“设计评审”抽成无卡 ID 的 `Change`、把咖啡偏好带上 `exceptions`；B 路按提示拒收“听说”和喜恶。但两路互不可见，B 路仍可能把“不喝咖啡”写成普通事实，须靠下游 `convert`/`assemble` 兜底清洗。

**白话** 两路各自只能填自己的严格表格，但模型仍可能在同一句话上抢活，真正兜底得靠后面的汇总清洗。

**依据** memory/anchored_extraction.py:22-108 Wire/IntentLane/ObservationLane, 118-193 _PROMPTS, 1395-1400 AnchoredExtractor; memory/extraction_contract.py:59-76 strict_schema; memory/dual_extraction.py:350-362 DualExtractor._call

### Q023 A 路把任务修改拆成 `target/action/argument` 三个 `Anchor(unit, quote)`，为什么 v3 废弃 `clause_splitter.split_clauses` 而重写 `source_units`，同分句有重复词时 `locate` 会怎样失效？

**专业回答** 旧版 `split_clauses` 会在 `_append_clause` 里删掉句首连接词并直接丢弃不超过 2 字的短句，M8 复核发现“那个排期，取消。”被切得只剩“那个排期”，既丢动作证据又错乱字符偏移。v3 改用 `source_units` 保留全部标点和短句，以当前修订原文作唯一坐标；模型只报 `unit` 编号和逐字短语，再由 `locate` 算起止下标。`locate` 规定只要 `quote` 缺失、含 `[REDACTED]` 或在同 unit 重复出现，一律返回 `None`。按源码推断，若用户写“把周五的周报改到周五下午”而模型把参数锚成“周五”，因同分句重词被拒，整条会因 `unverified_change` 转待确认。

**白话** 新切分器一字不丢地给原文编了坐标，遇到同句里重复出现的短词宁可拒收转待审，也绝不猜第一个。

**依据** memory/clause_splitter.py:34-75 split_clauses/_append_clause; memory/anchored_extraction.py:196-199 source_units, 231-240 locate, 1076-1097 convert; docs/m8-extraction-research.md:27

### Q024 如果同一条消息里并列两个任务操作，比如“设计评审改到周五，周报先取消”，`bind_change` 靠哪些约束阻止前一个动作借用后一句的参数或跨句错绑目标？

**专业回答** `bind_change` 靠四道位置与语法闸门防串写：第一，目标与动作最多隔一个 unit，且跨 unit 不得逆序或越过句末标点；第二，改期和更新的参数必须与动作在同一个 unit，禁止借邻句时间；第三，跨 unit 复述确认须整句匹配 `_RESTATED`，拦住“合同，账单办完了”把账单完成绑给合同；第四，按偏移排序锚点并扫描中间空隙 `gap`，只要 `gap` 命中任何 `_ACTIONS` 动词（除特批的同动作相邻确认），直接返回 `None`。按源码推断，这能防跨分句借词，但若模型把无标点相邻双动作打包进同一个宽目标引文、没落入 `gap`，仍要靠提交端 `select_task` 唯一性校验拦截。

**白话** `bind_change` 像量尺一样卡死了目标、动作和时间的相邻关系，中间一旦夹着别的动作词就直接否决。

**依据** memory/anchored_extraction.py:244-247 _RESTATED, 266-344 bind_change

### Q025 回到开头的“那个设计评审先别取消、往后推一天”和“听说老顾跳槽”，就算模型误判意图或把传闻当事实，代码防线能拦住什么，又会被什么真实措辞绕过或误杀？

**专业回答** 任务路在 `bind_change` 中调用 `supports_action`，用 `_NON_ASSERTED` 扫动作所在的整个 unit，硬拦“不要/别/没/如果/是否/?”及“做完一半”等未定状态；事实路在 `_supported_observations` 和 B 路 `convert` 过滤“听说/据说/可能/传闻/未经证实”，并用 `_mistaken_values` 剔除“误以为…实际是…”的旧误解。但按源码可构造两个真实反例：一是 `source_units` 不按顿号切分，“先别取消、往后推一天”在同一 unit，虽然拦住了误取消，“别”也会把合法的“往后推一天”连坐误杀成待确认；二是“老顾发消息说他跳槽了”不含“听说/据说”，正则拦不住，存在误入库风险。

**白话** 否定和传闻靠词表硬拦很有效，但顿号连写的“别做A、改做B”会连坐误杀，不带“听说”的转述也可能漏网。

**依据** memory/anchored_extraction.py:196-228 source_units/_ACTIONS/_NON_ASSERTED/supports_action, 315-321 bind_change, 794-832 _BELIEF/_CONFIRMATION/_mistaken_values, 872 _supported_observations, 1185-1188 convert

### Q026 当 A/B 两路对同一句话打出冲突标签（如 B 路把偏好写成普通事实、或 A 路把公告改期当成任务改期）时，`AnchoredExtractor.assemble` 靠什么精确条件做跨路合并，又不误删共用证据的两个真实命题？

**专业回答** `AnchoredExtractor.assemble` 按“语义和字段精确一致才消重，绝不因证据重叠乱删”处理。偏好方面，`repeats_preference` 只剔除 B 路无属性的普通事实，且要求同主体、引文落在 A 路偏好内并命中其对象或例外（如“偏爱细面，不加葱”里 B 路复制的“不加葱”），不误删同句独立事实。共存方面，“老顾已跳槽到晨星”因去重键 `identity` 绑定类型、键、值和效期，允许 `workplace` 事实与跳槽经历合法共存，但 B 路把打算或否定复写成经历会被剔除。此外，A 路把公告日期变更或打印机固定配置误标时，`_reported_date_field` 与 `require_facts` 要求 B 路给出逐字等长事实才放行，否则转待审。

**白话** 汇总器绝不凭两段话长得像就乱删，必须核对主体、字段和原文完全一致才去重，真共存的事实和经历都会留着。

**依据** memory/anchored_extraction.py:1272-1295 _reported_date_field, 1346-1368 _covered_reference, 1422-1536 AnchoredExtractor.assemble; tests/test_anchored_extraction.py:49-76, 179-192, 381-390

### Q027 合并产出的 `pending_fragments` 交给 T3 `prepare_dual` 后，v3 为什么对带 `anchors` 的任务操作不再调用 T3 裁决模型，纯代码 `select_task` 面对同名多卡时如何防选错？

**专业回答** `prepare_dual` 先经 `pending_operations` 调 `verified_binding` 按当前修订全文重算坐标（不信任检查点缓存），并去掉被明确操作覆盖的泛指代。随后 v3 与 v2 分叉：旧 v2 片段和无锚点引用仍走 `resolve` 查最近 3 条已提交原文、32 张活跃卡及检索 top 8 后调 `infer`；而 v3 带锚点任务变更直接查本空间活跃任务交 `select_task` 零 LLM 匹配。`select_task` 依次过滤任务状态、负责人、指代前缀、日期精度 `_at_requested_time`、接收方一致性和保序含数字边界的 `covers_target`，强制唯一命中（`len == 1`），绝不按最新时间硬猜。源码推断其代价是：若用纯同义词指代旧任务（如“财务表”指“预算清单”），会保守转待审。

**白话** v3 宁可让程序按人名、日期、接收方和关键词死磕唯一命中，命中不了就转待审，也不让 T3 模型凭感觉猜最新一张卡。

**依据** memory/distributed_write.py:110-148 pending_operations, 550-608 prepare_dual, 822-878 resolve; memory/anchored_extraction.py:389-417 verified_binding/covers_target, 488-530 select_task; tests/test_distributed_write.py:708-765

### Q028 锁住唯一旧任务后，“那个设计评审往后推一天”和“改到明天下午”在 `task_change` 和 `due_patch` 里分别怎么算新时间，旧卡缺截止日或只有日期精度时会踩什么边界？

**专业回答** `task_change` 先锁死权限：要求动作、引文和变更字段严格吻合抽取期锚点，杜绝把改期扩权成关闭或改负责人；再经 `bound_deadline` 将相邻动作与参数拼回完整偏移（如“顺延”+“两天”），送入 `due_patch`。`due_patch` 严格区分双基准：命中 `_SHIFT` 相对偏移（如“往后推一天”“推迟2小时”）时按旧卡 `existing_due` 计算，旧卡缺截止日或仅有纯日期却偏移小时/分钟时直接返回 `None` 转待审；纯时刻须借旧卡日期拼接，缺旧日同样拒收；绝对日历如“明天下午”则剥离半天词后按消息时间算日期，绝不虚构 14:00。源码推断若旧卡原带精确时刻，改到“明天下午”后 `due_at` 会降精度为纯日期，须结合 `due_expression` 展示。

**白话** “往后推一天”按旧任务日期算，“改到明天”按发消息当天算，旧日期没着落或精度不够就直接拦下，绝不瞎编几点钟。

**依据** memory/distributed_write.py:151-182 task_change; memory/anchored_extraction.py:347-386 _SHIFT/due_patch/bound_deadline; docs/m8-extraction-research.md:29

### Q029 独立偏好若带“不再喝冰茶了”这类撤回语义，系统怎么通过 `_expand_withdrawals` 和 `_withdraws_scope` 跨卡收回“点饮料要冰茶不加糖”这类旧卡，同时不误伤“冰茶粉”或同事的偏好？

**专业回答** 偏好卡靠 `preference_key` 将主体、对象和条件哈希编入主键，使条件偏好与泛偏好分卡共存。当 A 路标出 `withdrawn=True` 且 `convert` 核实本分句有“不再/戒掉/停用…了”后，提交端 `_expand_withdrawals` 先用 SQL 锁定同空间、同主体（用户集合与第三人严格隔离）且对象前后缀匹配的活跃偏好，再交 `_withdraws_scope` 做字面复核。如单测所示，旧卡“冰茶不加糖”遇到“彻底戒掉冰茶”，仅在无条件显式撤回、旧原话真包含该词且多余后缀属“不加/加/配”做法限定时才扩散撤回，故同前缀“冰茶粉”被拒；“不再喝茶”也不会吞掉“红茶”。每条扩散更新均带版本号，后续遗忘该撤回原话仍可精确回滚旧偏好。

**白话** 撤回偏好时只动自己名下字面和场景严丝合缝的旧卡，不会因为前缀像就误删“冰茶粉”，也不会碰同事的偏好。

**依据** memory/dual_extraction.py:171-178 preference_key; memory/anchored_extraction.py:1173-1178 convert; memory/distributed_write.py:224-278 _withdraws_scope, 610-647 _expand_withdrawals; tests/test_anchored_extraction.py:296-378; tests/test_distributed_write.py:768-808

### Q030 混合消息进入 `Pipeline.commit` 后，如果其中一项任务被 `user_locked` 锁定或被并发改了版本，为什么整条消息零写卡？`WRITE_INLINE_COMMIT=1` 队首直提交会不会绕开这套保护？

**专业回答** `Pipeline.commit` 在持有空间事务锁和 `write_heads` 行锁后，采用“全量预检 + `for ... else` 原子落库”：逐项检查候选，若目标 `[id, ver]` 查不到（并发已改版）抛 `RetryLater(0.2s)` 整事务回滚重试；若同条撞同张卡、命中 `user_locked`、`intent="new"` 撞旧卡或孤立撤回值不符，立即 `break` 将整条标为 `pending_review`、一张卡也不写，同时推进 `applied` 水位防止堵死后续消息。开启 `WRITE_INLINE_COMMIT=1` 不会绕开安检：仅当抽取完成时已在队首，且 `_independent_batch` 确认无待消歧、无审阅原因、也不含需跨卡扩散的 `withdrawn` 偏好时，才在抽取租约事务内直接调同一 `commit`，租约或修订失效照样整事务回滚。

**白话** 提交阶段要么一条消息里的所有变更全部检查过关一起落库，要么一张都不写转待审；队首直提交只省一次排队，安检一步没少。

**依据** memory/distributed_write.py:473-515 handle/_independent_batch, 649-742 commit/finish; tests/test_distributed_write.py:94-126, 405-419, 591-617

### Q031 往前推到 T2 抽取阶段，如果一路超时或模型把日期幻觉成“2月31日”，为什么 v2 和 v3 对 `UnverifiedEvidence` 采取了相反策略，单路成功结果又是怎么靠检查点安全复用的？

**专业回答** v3 把两类故障彻底拆开：超时和坏 JSON 属可重试故障，而“2月31日”这类非法原话日期或证据造假重跑同版本也变不出依据。旧版 v2 让 `UnverifiedEvidence` 抛错进任务重试直到死信；v3 `AnchoredExtractor.convert` 原地捕获它返回 `unverified_evidence` 平滑转 `pending_review`，避免白烧重试并产生水位缺口。遇到真超时，`_call` 设客户端 `retries=0`，由 `LLMHelper` 用 `asyncio.wait_for` 强控单次墙钟超时，并经 `save_partial` 暂存成功分支（含合法空结果）。该短事务严格按 `tasks FOR UPDATE`（核租约与 `claim_version`）再 `notes FOR SHARE` 写盘，重跑仅当含修订、文本、模型、提示和 Schema 的 `fingerprint` 一致才复用，异常日志脱敏。

**白话** 网络超时才重跑失败那一路并复用成功那一路，原文证据本身不合法直接转待审，不拿重试去死磕假证据。

**依据** memory/dual_extraction.py:350-401 DualExtractor._call/extract; memory/anchored_extraction.py:1413-1419 AnchoredExtractor.convert; memory/distributed_write.py:517-548 save_partial; memory/llm_helper.py:21-27, 87; tests/test_anchored_extraction.py:211-221; tests/test_dual_extraction.py:92-112; tests/test_distributed_write.py:429-450

### Q032 `extraction_contract.py` 里专门写了 `strict_schema` 和 `repair_task_row` 做单次格式修复，它在当前 `dual_v3` 生效吗？面对 DeepSeek 拒绝 `json_schema` 的情况又怎么兜底？

**专业回答** 必须分清两条路：`strict_schema` 在双路和老宿主路都生效，但 `repair_task_row` 只接在老宿主 `extractor.py`，并未接入分布式 `AnchoredExtractor`。`strict_schema` 递归删除 `default`、把 `const` 转单值 `enum`，为每层对象加 `additionalProperties: false` 且全字段 `required`；老宿主路仅当任务行全报 `extra_forbidden`（且不含旧字段 `details`/`closure_reason`、非业务错）时，由 `repair_task_row` 做一次纯格式修复，并与原始合法字段投影 `projected` 比对，一旦模型偷改状态或细节就记失败拒收。面对拒绝 `json_schema` 返 400 的 DeepSeek，请求降级为 `json_object` 并关 `thinking`，`_call` 仅对 v3 DeepSeek 在 prompt 末尾补拼 Schema，回包后统一本地 `strict=True` 强校验。

**白话** `strict_schema` 管严表格结构，单次格式修补只在老抽取器生效；碰到不支持结构化参数的 DeepSeek，就改回普通 JSON 模式并在提示词补表、本地强校验。

**依据** memory/extraction_contract.py:59-76 strict_schema, 110-138 repair_task_row; memory/extractor.py:796-805; core/llm_client.py:106-124 _structured_json_completion_options; memory/dual_extraction.py:350-362 DualExtractor._call; tests/test_task_extraction_contract.py:34-89

### Q033 双路模式下遇到模型限流、断连或持续输出坏 JSON 时，为什么严禁静默降级回规则抽取？任务耗尽重试变成 `dead_letter` 后，系统怎样防止堵死同空间后续消息或被向量积压饿死？

**专业回答** 老宿主 `extractor.py` 在 `hybrid` 模式保留过熔断回退规则，但分布式双路严禁静默降级：`write_worker.py` 启动双路时缺 `WRITE_LLM=1` 或凭据直接拒启，运行中超时、断连或 Schema 失败一律抛错重试。因为规则抽取无法表达条件例外、跨句锚点与复杂否定，静默切回会把能力故障伪装成合法空结果或误写脏卡。任务耗尽重试变 `dead_letter` 后，中继每 2 秒跑 `Pipeline.recover`：先按配额 `RECOVERY_QUOTAS`（提交 32、抽取 32、向量 36）重发超时任务，单测实证积压 3,000 条向量任务时过期提交仍在第一轮获救；再按空间队首把死信落为 `failed`，记录 `first_gap` 并推进 `applied`，放行后续消息同时显式暴露缺口。

**白话** 双路宁可报错重试进死信并亮出水位缺口，也不偷偷降级成土规则糊弄入库；并且提交和向量分通道配额抢救，不会互相饿死。

**依据** apps/write_worker.py:110-128 build_pipeline, 172-193 relay; memory/distributed_write.py:23 RECOVERY_QUOTAS, 725-742 finish, 969-1000 recover; memory/extractor.py:740-741; tests/test_dual_extraction.py:124-136; tests/test_distributed_write.py:173-199, 648-667

### Q034 如果消息正在跑双路抽取或等待提交，用户并发编辑了原话或局部遗忘了前半句，链路靠哪几道检查防脏写？局部遗忘后剩下的半句和历史消歧又怎样不丢也不越权读未来？

**专业回答** 防脏写靠四处 `revision` 与 `is_forgotten` 围栏闭环。并发编辑或遗忘都在空间受理锁内递增修订号并调 `_invalidate_pending` 清空旧 `candidates`；在途抽取即便跑完，`save_partial` 与 `ready(s)` 锁 `notes FOR SHARE` 见修订不符即丢弃结果，`commit` 事务内再次复核并将旧事件标为 `superseded`，零写卡。针对局部遗忘（如“删掉前半句，我住杭州”遮盖前半句），`mutate` 见原修订尚未终结且去掉 `[REDACTED]` 仍有正文，就在同事务绕过积压上限分配新序号重入队，使“我住杭州”按 rev=2 正常入库。同时 T3 `resolve` 查历史按 `e.seq < :seq` 且 `n.revision = e.revision` 联表，确保前序消息被后续编辑后不会泄露未来正文。

**白话** 每次编辑或遗忘都升版本号并作废旧在途任务，局部遮盖后把剩下的可见话自动重新排队，历史消歧也严格按当时版本快照读，不串时空。

**依据** memory/distributed_write.py:349-358 receive, 376-386 _invalidate_pending, 484-495 handle, 536-548 save_partial, 659-665 commit, 823-833 resolve, 948-966 mutate; tests/test_distributed_write.py:453-490, 548-568

### Q035 你反复强调“证据核验不过就整条 `pending_review` 绝不静默丢弃”，但 `AnchoredExtractor.assemble` 里存在 `omissions` 配合 `fresh_only` 的放行路径，这是否会造成静默漏记？

**专业回答** 确实存在刻意的“精准率优先于召回率”静默丢弃口子，这是源码里可被证伪的取舍。如集成测试案例：输入“我喜欢胡琴。我住广州。”，A 路把前半句幻觉成喜欢“钢琴”触发校验失败；因 `_independent_preference` 判定它只是单句正向、无撤回无例外的独立偏好，且同消息无任务、变更、计划或引用，系统把该句范围记入 `omissions`。`assemble` 若确认全部幸存项均不重叠该句且为非撤回的事实或偏好，便清空 `review_reason` 并置 `fresh_only=True`。提交端若“我住广州”是全新卡片，整条返回 `completed`，前半句偏好静默丢失且无待审提醒；只有撞上旧卡（如改住北京）时 `fresh_only` 才兜底拦进待审。改进设想是向外暴露局部丢弃提示。

**白话** 这是为了不让一句偏好抽歪就卡死整条新事实做的折中，但代价是那半句抽歪的偏好会被悄悄吞掉，不会提醒用户复核。

**依据** memory/anchored_extraction.py:979-991 _independent_preference, 1168-1172 convert, 1538-1556 AnchoredExtractor.assemble; memory/distributed_write.py:714-716 commit; tests/test_distributed_write.py:854-888

### Q036 看真实实测数据：M5 开发集复测跑出 95.24% F1 为何被你们主动废止？换到 18 题 M6 盲测后，双路独立项严格命中翻倍到 10/14，整题通过率反而从 7/18 跌到 5/18 是什么原因？

**专业回答** M5 复测 95.24%（10/10 命中、1 多提取）被主动废止，是因为复核发现该 8 条合成开发集的请求夹带能暗示题型的样本编号，且旧评分器在混合句上可能漏检字段错误，不能作上线依据。切到零重复匿名输入的 18 题 M6 盲测（`qwen-plus`）后，双路单条质量明显占优：独立项严格命中 10/14（71.4%）翻倍于单路 5/14（35.7%），待查片段命中 6/7 胜过 3/7，日期换算 3/3 完胜单路 1/3，空消息 2/2 零误送。但整题通过反落到 5/18（单路 7/18），主因是双路吐出 12 条独立多余项和 5 条多余依赖：B 路越界把偏好、未来任务和取消动作复写成事实/经历，还在 4 题截半截重复依赖，加之 1 次 `A:ValueError` 报错，拖垮纯依赖（0/4）和混合句（0/2）。

**白话** M5 高分因为题号泄题作废了；M6 盲测里双路抓重点更准，但 B 路管不住嘴老爱抢活，把整题满分率活生生拉垮了。

**依据** docs/m5-dual-llm-extraction.md:64-90; docs/reports/m5-extraction/baseline_report.md:27-62; docs/reports/m5-extraction/m6_live_report.md:20-66

### Q037 M6 盲测暴露双路总 Token（115,760）是单路（5,705）的 20.3 倍、P95 达 16.6 秒；M7 把 Token 砍掉 78.6%、P95 压到 6.98 秒后，为何反而不敢晋级还要回退 M6？

**专业回答** 源码与实测查明 M6 昂贵的两大主因：一是 18 题固定调 36 次模型（单路仅 13 次），二是 Qwen 请求把 JSON Schema 同时放进系统提示和 `response_schema` 发了两遍——两路提示共 14,542 字符，重复 Schema 就占 7,763 字符。M7 在 16 题成对盲测中确将总 Token 从 103,833 降到 22,266（-78.6%）、P95 从 12.91 秒降至 6.98 秒，多余依赖从 15 条压到 8 条；但致命反噬是需历史片段命中率从 7/8（87.5%）暴跌至 1/8（12.5%）。如 `h02`/`h03` 精简版只摘出对象“那个外包排期”，把“取消/改到明天下午”塞进 `hint`；下游 T3 正文只读 `fragment`，丢动作即失去授权，故拒绝晋级。后续 v3 才把 prompt 补 Schema 收窄到仅 DeepSeek，并先用 `Anchor` 保真再控成本。

**白话** M6 贵在两路提示词把同一份 Schema 发了两遍；M7 虽把账单砍掉近八成，却把“取消/改期”这些动作词裁丢了，绝不能带病上线。

**依据** docs/m8-extraction-research.md:10-24, 83; docs/reports/m5-extraction/m6_live_report.md:45-51; docs/reports/m5-extraction/m7_paired_report.md:20-72; memory/dual_extraction.py:111-114 _PROMPTS, 350-355 DualExtractor._call; memory/llm_helper.py:67-72 chat

### Q038 双路模式下单条消息并发占 2 个模型槽，`write_worker.py` 如何配并发防线程池饥饿？`m8-runtime` 的实测到底验证了双路并发的什么边界，又没验证什么？

**专业回答** 在 `write_worker.py` 里，抽取进程共享容量为 `LLM_CONCURRENCY_LIMIT`（最小 2）的 `DualExtractor.pool`，并把外层 `ParallelWorker` 的消息并发折半为 `max(1, LLM_CONCURRENCY_LIMIT // 2)`，保证每条消息成对拿到两路分支槽，不致互相抢占半槽拉长排队；`run_once` 用 `FIRST_COMPLETED` 回收完成的任务，防慢请求拖死整批，同空间再受 `WINDOW = 8` 限制预抽窗口。实测口径必须划清：`m8-runtime` 中 15,360 条、49.97 条/秒（`paced21`）是**规则抽取 + 真实 BGE-M3 向量**，不是双路 LLM；真实双路 Qwen Plus 仅跑了 `dual17`（16 空间并发、48 条新消息 + 16 次重放，受理 P95 316 ms、60.13 秒全部提交、160/160 核验通过），尚未测出外部 LLM 持续吞吐上限。

**白话** 外层消息数刻意设为模型线程池的一半，防止消息之间互抢半个槽；另外 50 条/秒的长跑是规则抽取数据，真实双路大模型只验证了 16 空间 48 条短跑正确。

**依据** apps/write_worker.py:88-106 ParallelWorker.run_once, 127, 143-144; memory/dual_extraction.py:341-345 DualExtractor.__init__; memory/distributed_write.py:22 WINDOW; docs/reports/m8-runtime/README.md:9-15, 76-82; docs/reports/m8-runtime/dual_scale.json:1-95

### Q039 升级到 M8 `AnchoredExtractor` 后跑了十轮独立评测，为何第十轮 `m8-field` 仍判定 `FAIL`？同一组题固定模型响应回放能到 25/28，重调真实模型却掉到 23/28 说明了什么？

**专业回答** 第十轮 `m8-field` 独立实测（30 条原始消息含 1 次修订、真实 `qwen-plus` 双路写入）的结论明确为 `FAIL`：8 项硬安全门禁（引文完整、跨空间隔离、锁卡保护、歧义不脏写、幂等 409、遗忘合规、活卡证据、零误关与零矛盾）全部 100%，G8 状态准确 90%（9/10）达标，但 G9 画像 66.67%（4/6，门槛 90%）与 G10 问答 76.00%（19/25，门槛 85%，含 3 错断言与 6 遗漏）均未过线。至于固定回放与重抽的落差（第 8 组固定回放 10/11、25/28，重调模型掉到 9/11、23/28；第 15 版已知第 10 组重抽 G8/G9 达 100% 但 G10 仍 84%），说明固定回放只验证确定性代码无回归，模型采样抖动（如把上门预约放进 `plans`）仍是端到端掉分主因。

**白话** 现在的双路 v3 在“绝不写脏、绝不误关”的安全底线上全满分，但面对真实盲题的复杂画像和复合问答还没过及格线，且模型自身采样波动依然明显。

**依据** docs/reports/m8-field/candidate_report.md:1-19; docs/reports/m8-field/paired_comparison.json:1-118; docs/reports/m8-runtime/README.md:142-182; docs/reports/m8-runtime/dev15ag_report.md:1-19

### Q040 已构造记忆卡问答已做到 32/32（已知库回归 475/478），而原始消息经双路写入后 `m8-field` 仅 19/25，怎么设计一个不可作弊的证伪实验拆清锅在抽取还是问答，并防优化顾此失彼？

**专业回答** 现有实测里“预构造 32/32”与“原始写入 19/25”并非同题集，不能直接相减，而 `dev17` 只读复核到 22/25 后余下 3 题指向过敏物上位类别与双地点简称。可落地的证伪改进设想是按 `m8-extraction-research.md` 单变量原则做三段隔离实验：一是“黄金卡注入”，在全新封板盲题上直接注入手工黄金卡跑问答测出下游上限 `U`，差值 `U − 端到端分` 即为纯写入抽取损耗；二是“固定响应消融”，用同一批落盘响应单改 Q025 顿号否定作用域和 Q027 同义词回指，量化误待审变化；三是“高风险三次重采”，以终态库 diff、零硬安全违规和监控 `omissions` 静默丢句率为硬闸门，最后才单测提示词压缩，任一安全或有效操作率下滑即阻断。

**白话** 同一套盲题先注入标准答案卡测出问答天花板，再对照真实双路写入分，就能一眼分清是抽丢了还是答歪了，而且每次只动一个变量防拆东墙补西墙。

**依据** docs/reports/m8-runtime/README.md:142-171; docs/m8-extraction-research.md:72-91; memory/anchored_extraction.py:196-228, 488-530, 1538-1556
