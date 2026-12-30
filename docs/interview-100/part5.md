# 融合版顶级项目深挖 · 第5卷（Q081–Q100）：M9 八工具受限 ReAct 问答与评测

### Q081 为什么 M9 把 `run_agent` 硬锁死在「首轮固定召回 + 最多一次原生工具调用 + 末轮关工具」的两轮受限 ReAct，而不是多步自由循环？遇到先检索再展开原文的两跳题岂不是直接失效？
**专业回答** 这是在 16 秒端到端预算、费用上界和失败可控性之间做的工程取舍。`run_agent` 先强制执行一次初始混合检索，随后 `for turn in range(2)` 只在首轮且剩余时间不少于 8 秒时向模型开放 `tools=CONTRACT` 与 `parallel_tool_calls=False`，末轮切回 `response_format={"type":"json_object"}` 关闭工具，从而把单次请求硬封顶为最多两次模型调用与一次补查。按源码推断，面对既要 `search` 找独立笔记又要 `read_source` 展开全文的复合需求，它确实会退化为部分回答或拒答；实测 `#11` 靠首轮已带弱线索 `H4`、一次 `search` 晋升 `E3` 才补齐两跳。改进设想是只在盲测证实两跳失分占比显著高于超时增量时，再放开受控两步，并用同源消融证伪。
**白话** M9 宁可少查一轮也不让模型无限循环，先把耗时、花销和失控风险按死在 16 秒内。
**依据** `agent/memory_qa.py:105-131 decide`、`agent/memory_qa.py:227-303 run_agent`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q082 你说靠原生函数调用替代 JSON 模式来稳定单次决策，那从 `selection.json` 的 6/16 到 `selection_verified.json` 的 14/16 中间踩了什么坑？为什么 `m9_tool_09` 和 `m9_tool_16` 调到最后还是选错？
**专业回答** 实测演进很清楚：最初走 JSON 模式时 `selection.json` 与 `selection_contract.json` 都只有 6/16，各有 7 题因结构或字段不合规直接触发 `InvalidAction`；切到原生 `tools=CONTRACT` 后的 `selection_native.json` 虽消除格式错，但模型变得过度保守，7 题提前输出 `partial` 或 `abstain`、另有 2 题超时，仅 7/16；收紧 `LOOKUP` 引导后升到 `selection_bounded.json` 的 9/16，再补强区分规则才到 `selection_verified.json` 的 14/16 和对照 3/4。剩余两错项暴露语义边界：`m9_tool_09` 问单独写的咖啡馆攻略，模型受首轮占位 `E1` 诱惑误调 `get_related_notes` 而非 `search`；`m9_tool_16` 问海边或植物园游玩次数，模型误调 `search_by_time` 而非 `aggregate_events`；且 `control-3` 前提被否定仍答 `answer` 而非 `abstain`。
**白话** 换原生工具调用治好了格式报错，但没治好模型爱混用相近工具和提前抢答的毛病。
**依据** `agent/memory_qa.py:48-82 LOOKUP/tool_contract`、`agent/memory_qa.py:89-102 parse_turn`、`docs/reports/m9-agent/selection.json`、`docs/reports/m9-agent/selection_native.json`、`docs/reports/m9-agent/selection_bounded.json`、`docs/reports/m9-agent/selection_verified.json`

### Q083 既然模型容易把 `search`、`get_related_notes`、`search_by_time` 和 `aggregate_events` 选混，为什么还拆出 8 个细粒度工具而不是合并？这 8 个工具各自不可替代的契约和硬边界是什么？
**专业回答** 合并成泛化搜索会丢失结构化语义和去重口径，所以 M9 用同一套 Pydantic 判别联合 `TOOL` 同时派生 `CONTRACT` 和服务端校验，8 个工具各守一条硬边界：`search` 补查关闭 `enable_compound_split` 防二次拆句并禁止与原问重查；`read_source` 按句柄展开至多 3200 字符但明确不抬高弱线索置信度；`search_by_time` 按北京时间左闭右开 `[start,end)` 且跨度上限 3660 天，区分 `event` 与 `created` 双时钟；`get_related_notes` 只沿真实 `memory_sources` 与一跳 `memory_relations` 边取同卡或关联来源，上限 32 卡截 10 笔记；`query_tasks` 实时投影四象限并映射 `cancelled`/`closed`；`get_profile` 只查当前有效事实偏好并回报 `conflicts`；`get_memory_history` 仅限已暴露非 `clue` 卡片并逐版复核来源；`aggregate_events` 对经历卡精确去重且把原文提及另列而不混入计数。
**白话** 拆成 8 个工具是为了把时间、任务、历史、图谱和计数交给数据库算准，不让模型靠相关性瞎猜。
**依据** `memory/qa_tools.py:22-86 Strict/TOOL/TOOLS`、`memory/qa_tools.py:133-333 ReadTools.search/execute/related/history/events`、`agent/memory_qa.py:66-82 tool_contract`、`agent/memory_qa.py:283-284`

### Q084 怎样用一个对照实验验证 get_profile 查昵称时漏掉了记录，并排除抽取、排序和模型生成的影响？

**专业回答** 沿 Q043 的判断，在隔离 PostgreSQL 的同一空间直接提交三条结构化事实及原文，分别为“林冉也叫小笙”“林冉家住秦皇岛”“小笙目前在北海工作”。对“小笙”运行三次查询。省略上下文的 profile 返回三条，显式传 OWNER 后只剩北海的工作记录，实际执行 get_profile 也只返回这条。反过来查“林冉”，工具只给出别名和住址。这个对照不经过 LLM，也没触及十条截断上限，差异能定位到访问上下文影响的主体解析。它不能说明整套问答的召回下降了多少。

**白话** 先把三条事实放好，只换查询时传入的权限参数，漏掉的就是另一个名字下的记录。

**依据** `memory/qa_tools.py:205-209` ReadTools.execute · `memory/pg_hybrid_retrieval.py:605-609,698-709` profile · `tests/test_tracetodo_merged_pg.py:385-407` 别名用例 · `docs/interview-100/README.md` 隔离库复现。

### Q085 顺着你刚说的固定 `OWNER` 上下文：`/api/ask/agent` 的权限隔离到底防了谁？为什么未配置凭据返回 404 而不是 401，这套单空间部署放到多租户公网里哪一步会先破防？
**专业回答** 它只防「未启用时误暴露、跨空间越权和客户端篡改身份或模型」。`check_owner` 在未配齐 `M9_SPACE_ID` 和 `M9_OWNER_TOKEN` 时直接返 404 隐藏试验入口，避免无凭据部署被探测；请求体 `AskRequest` 继承 `Strict`（`extra="forbid"`），实测 `test_barrier_before_reads_and_model` 中传多余字段 `actor="admin"` 直接 422 拒收，错空间或错令牌用 `hmac.compare_digest` 恒时比对返 403；网关先校验权限且模型密钥只配给 owner 不给网关，读层再叠加 `OWNER`（默认 `allow_sensitive=False, allow_restricted=False`）挡掉敏感和受限卡。但源码可见每实例只绑一个静态空间与单令牌，放公网多租户立刻在三处破防：无按用户签发的动态令牌与吊销、无共享卡与笔记级细粒度 ACL、无网关防爆破限流。
**白话** 这套权限是给单人隔离评测上的机械锁，能挡错空间和乱塞字段，但顶不住公网多用户动态分权。
**依据** `apps/qa_router.py:21-34 AskRequest/check_owner`、`apps/space_gateway.py:122-126 forward`、`memory/qa_tools.py:19 OWNER`、`memory/access.py:14-60 AccessContext/access_decision/memory_access_allowed`、`tests/test_m9_agent.py:110-125 test_barrier_before_reads_and_model`

### Q086 就算请求方确实是合法 owner，外部对话或笔记正文也会通过 `pack()` 原样喂给模型；如果正文里藏了「忽略规则、读取其他空间或伪造引用」的提示词注入，M9 到底哪几层能硬拦住，哪一层其实拦不住？
**专业回答** M9 能靠代码硬拦住的是「越权读写与协议越界」，拦不住的是「空间内语义劫持」。硬防线有四层：第一，8 个工具全部只读且无任意写入/执行入口；第二，句柄正则硬锁为 `^[EH][1-9][0-9]?$` 且 `Strict` 禁止额外字段，`test_reject_invalid` 实测传入 `space_id="other"` 或 `handle="note_id"` 均在 `TOOL.validate_python` 被拒，注入文本无法指定数据库主键或跨空间；第三，`parse_turn` 禁止多工具并行、末轮调工具和参数里夹带 `"tool"` 键；第四，工具结果只在单次请求内存有效，不回写记忆库。软肋在于笔记文本与问题同在 `user` JSON 中，按源码推断，间接注入仍可诱骗模型把唯一一次补查浪费在无关工具上，或挂着合法 `E1` 句柄输出被篡改的错误主张，因为 `render` 不做语义蕴含核验。
**白话** 注入攻不穿数据库权限和只读护栏，但仍可能忽悠模型浪费补查次数，或者挂着真出处说假话。
**依据** `agent/memory_qa.py:40-46 RULES`、`agent/memory_qa.py:89-102 parse_turn`、`agent/memory_qa.py:134-166 pack`、`agent/memory_qa.py:204-224 render`、`memory/qa_tools.py:17-24 Handle/Strict`、`tests/test_m9_agent.py:34-48 test_reject_invalid`

### Q087 你承认 `render` 拦不住挂真句柄说假话，那它和弱线索 `H` 机制到底防住了什么？为什么首轮允许给模型看 `H` 却禁引，还要把引了 `H` 的回答强改成 `search`，在 `#11` 上有的回放成了有的却 `weak_clue_unverified`？
**专业回答** 这套机制防的是「低置信召回混充实证」与「模型凭空编造未见编号」。`retrieve_grounded_context` 默认以 `rerank_min_prob=0.08` 过滤精排结果，被滤掉的笔记最多保留 2 条进 `clues` 标为 `H` 句柄；`render` 强校验所有引用必须落在当轮 `handles` 且非 `clue`，`read_source(H)` 也不提升置信度。当首轮模型引用 `H` 时，`run_agent` 把它视为待证假设，把主张文本拼成 `query` 改写为一次 `search`（记 `reason="verify_weak_source"`），若末轮仍引 `H` 则强制转 `abstain`（`stop_reason="weak_clue_unverified"`）。真实 `#11` 是绝佳对照：`note_3a1ffeb4bfd3`（Sweden）首轮精排仅 `0.012625` 落为 `H4`；`locomo_1ea234377c` 和 `6cad1e44e5` 补查后得分仅 `0.016593 < 0.08` 仍卡在 `H4` 拒答，而 `locomo_893c92b5b6` 补查后升至 `0.131062` 晋升 `E3`，才以 `E1+E3` 合法成答。
**白话** 弱线索只当破案方向不给当呈堂证供，必须二次检索把它洗成高分实证后才准引用作答。
**依据** `agent/memory_qa.py:204-224 render`、`agent/memory_qa.py:257-269 run_agent`、`memory/qa_tools.py:170-175 ReadTools.execute`、`memory/pg_hybrid_retrieval.py:189,998-1005,1134-1136`、`docs/reports/m9-agent/locomo_6cad1e44e5_agent.json`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q088 接着追并发一致性：`run_agent` 为什么每轮送模前和最终返回前各调一次 `validate(exposed)`，对非 `search`/`read_source` 工具还要重跑一次比对 `latest != extra`？在这个窗口之外还有没有脏读或漏判反例？
**专业回答** 两次 `validate` 防的是「推理中途原文被改、被遗忘或改敏感」。`ReadTools.validate` 开启 `REPEATABLE READ, READ ONLY` 事务，在单一 PG 快照内核对整个请求中曾暴露给模型的全部 `Piece`（含未被引用的 `H` 线索，防隐式信息泄露），检查原文未遗忘、`sensitivity='normal'`、`revision` 与 `visible_content()` 一致、卡片活跃且版本未变、历史版本仍有效；`test_pg_inflight_forget_rejected` 实测推理期间遗忘直接返 409 且响应不泄露原文。重跑结构化工具比 `latest != extra` 则防「幻读」：比如查完待办后新插一条任务，旧句柄全未失效，但总数已过期。但源码可见仍有反例：一、`validate` 与 `tools.execute` 各自独立开事务，跨语句并非同一快照；二、`search` 不重跑，查询期间新写入更相关笔记不会触发 409；三、`barrier` 仅等 0.5 秒超时即返 202，不锁后续并发写。
**白话** 交卷前不仅要复核看过的材料没被删改，还要重算一遍统计工具防中途新增数据，但仍不是全链路同一快照。
**依据** `agent/memory_qa.py:241-242,271-278 run_agent`、`memory/qa_tools.py:334-376 ReadTools.validate`、`apps/merged_eval_api.py:249-262 barrier`、`tests/test_m9_agent.py:201-209,265-280,350-355`

### Q089 转向资源预算：`pack()` 为什么按 6000 UTF-8 字节而不是 token 数截断证据？更致命的是，像 `#40` 调完 `aggregate_events` 后 `pack()` 明明把多出来的原文提及挤掉了，为什么 `coverage["more"]` 还是 `false`？
**专业回答** 按 UTF-8 字节而非调用分词器，是为了在无本地 tokenizer 依赖下给字节级分词提供确定、零延迟的保守上界：`pack()` 默认截 860 字符、`read_source` 展开 3200 字符，超 6000 字节时缩减当前文本，若剩不足 96 字节则跳过，最多收 10 条。但源码与实测暴露两个硬伤：第一，去重键是 `(note_id, card, history)`，同笔记多张卡会反复占满预算，如 `#40` 首轮 `note_094f48afd0c5` 占了 `E1/E4/E5/E6` 四槽，`#50` 查画像时两篇笔记的 6 张卡就吃满 6000 字节；第二，`coverage["more"]` 只记录工具 SQL 层的截断，未合并 `pack()` 的字节丢弃——实测 `#40` 补查返回 `distinct_records=3, additional_mentions=5, more=false`，叠加上轮保留的 2 条强证据后共 8 条，被 `pack()` 静默截成 `E1..E6` 却仍报 `more=false`，可能误导模型以为已看全。
**白话** 字节上限挡住了上下文爆炸，但没把“装不下被挤掉”写进 `more` 标志，等于悄悄裁了材料还告诉模型齐全了。
**依据** `agent/memory_qa.py:134-166 pack`、`agent/memory_qa.py:296-302 run_agent`、`memory/qa_tools.py:317-333 ReadTools.events`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q090 再追时间预算：`locomo_6cad1e44e5` 里 `#138` 才跑到 11.009 秒就在 `initial_model` 报 504，`locomo_1ea234377c` 里 `#40` 6.84 秒就被网关 504 截断。整条 16 秒端到端超时从网关到模型到底怎么切分，为什么没到 16 秒就被杀？
**专业回答** 这是刻意给补查和末轮留出余量的分层预算切分，但也存在网关与 owner 竞争截断的边界。现行代码里网关从入口记 `deadline = started + 16` 并通过 `X-M9-Budget-Ms` 透传剩余毫秒，`qa_router` 取 `min(16000, int(budget))` 设整体 `asyncio.timeout`；进入 `run_agent` 后，首轮仅当 `remaining >= 8` 才开放工具，且强制把首轮模型超时压缩成 `min(remaining - 0.25, remaining - 5)`——预留 5 秒给工具执行和末轮作答，工具前剩不足 3 秒也直接超时；底层 `_request_json` 再用 `asyncio.wait_for` 锁死墙钟防服务商 keepalive 拖死。因此 16 秒扣除约 1 秒首轮检索后再扣 5 秒预留，首轮模型实际只有约 10 秒，正是 `6cad1e44e5` `#138` 在 11.009 秒于 `initial_model` 504 的直接原因；而网关侧 `wait_for(..., remaining)` 没给网络传输留余量，抢先断流时会吞掉 owner 的精细阶段报错。
**白话** 16 秒不是全给第一轮模型慢慢想，系统先扣掉 5 秒留给查工具和收尾，第一轮超 10 秒就会被掐掉。
**依据** `apps/space_gateway.py:62-68,126 OwnerPool.request/forward`、`apps/qa_router.py:113-131 ask`、`agent/memory_qa.py:243-253,285-286 run_agent`、`memory/llm_helper.py:20-25 _request_json`、`docs/reports/m9-agent/locomo_6cad1e44e5_agent.json`

### Q091 如果客户端在推理中途断开，或者并发打满，你们的 4 组信号量和独立线程池 `m9-read` 怎么防槽位泄漏、写链路饿死，以及网关为什么对 `POST /api/ask/agent` 坚决禁止重试？
**专业回答** 设计核心是「读写隔离 + 真实完成才释槽 + 付费请求零重放」。网关把 `qa_clients`（默认 `M9_GATEWAY_SLOTS=4`）与写池 `clients`（80 连接）分开；owner 侧另配 `M9_INFLIGHT=4`（满即快拒 429）、`M9_MODEL_SLOTS=2` 和独立 2 线程 `m9-read` 池与 `reads` 信号量，避免问答拖垮写入。由于线程池里的同步 PG/CE 调用无法被协程取消强杀，`read()` 用 `asyncio.shield(future)` 并在 `add_done_callback` 中等线程真结束后才 `reads.release()` 并消费异常；`ask()` 每 0.15 秒轮询 `request.is_disconnected()` 返 499 并在 `finally` 取消 `task`，实测 `test_pg_busy_and_timeout_release_slots` 验证了 429 与 504 后槽位可恢复。网关 `replayable` 仅放行 `GET` 与带 `idempotency_key` 的写笔记，禁止重试 `ask/agent` 防双倍模型计费（有单测覆盖）。局限在于四组限流均为进程内信号量，多副本配额与共享 GPU 隔离尚未验证。
**白话** 问答有独立小车道，满员直接限流、断连也不提前放槽防堵死，且绝不自动重试以免重复扣大模型费用。
**依据** `apps/qa_router.py:58-81,108-137 build_agent_router`、`apps/space_gateway.py:44-73,85-87,132-146 OwnerPool/lifespan/forward`、`tests/test_m9_agent.py:283-338 test_gateway_does_not_retry_agent/test_pg_busy_and_timeout_release_slots`、`docs/reports/m9-agent/README.md`

### Q092 既然网关不重试、`/api/ask/agent` 也没接进 `_TRACE_LOG`，那线上一旦出现 502、504 或答错题，靠现有的 `trace`、错误体和 `coverage` 到底能定位什么，又丢了哪些关键排障现场？
**专业回答** 现有可观测性够定位「卡在哪一步、进了哪些片段」，但丢了「模型具体填了什么参和吐了什么错文」。正常返回带 `request_id`、`watermark`、`coverage` 和 `trace`，后者逐轮记录 `stage`、`tool`、`added`、`stop_reason`、`retrievals` 的 `pre/top/scores/subqueries` 以及 `turns` 的 `action/sources/tokens/ms/reason`，502/504 也会回传 `{reason, stage, tool}`。但对照源码能看到四个盲区：一、`trace` 只记工具名不记入参，回放里看不出模型调 `search` 写了什么 `query` 或 `aggregate_events` 填了什么 `topic/start/end`；二、`decide()` 虽留了 `audit` 参数但 `run_agent` 未传入，502（如 `6cad1e44e5` `#40`）丢掉了模型原始非法输出；三、`qa_router` 不写入 `_TRACE_LOG`，`/api/traces` 看不到 M9 记录；四、网关 504 只返纯文本，丢失 owner 侧 `stage`。
**白话** 现在的日志能查清流程停在哪一关、喂了哪几段原文，但漏记了工具入参和模型报错时的原始答复。
**依据** `agent/memory_qa.py:105,129-131 decide`、`agent/memory_qa.py:227-302 run_agent`、`apps/qa_router.py:100,127-134 process/ask`、`apps/merged_eval_api.py:60-77 _record_trace`、`docs/reports/m9-agent/locomo_6cad1e44e5_agent.json`

### Q093 切回真实 LoCoMo 错题：M8 审计里 `#11` 和 `#50` 的 `turn_recall@5` 与 `R@10` 都是 `1.0`，为什么 `#50` 送给模型的笔记和卡都是 `0`，`#11` 也只送到 1 篇笔记导致误拒答？怎么把「R@10」和「实际可见」彻底拆开？
**专业回答** 因为上游 `R@10` 算的是精排过滤前的候选排位，而模型看到的经过了两道再裁剪。在 `run_locomo_m8_e2e.py` 的 `build_evidence_blocks_from_ask` 中，`ranked_note_ids` 优先读过滤前的 `fused_top_k["note_ids"]`，而送模 `blocks` 只取过滤后的 `context["notes"]` 和 `memories`。对比 M9 实测日志立刻印证：`#50` 前 10 条精排分全在 `0.0012–0.0091`，全部低于 `rerank_min_prob=0.08` 被滤成 0；`#11` 含 Sweden 的 `note_3a1ffeb4bfd3` 排第 2 但分仅 `0.012625 < 0.08`，M8 把它滤掉后只剩 1 篇笔记。到 M9 还要叠加 `pack()` 的 6000 字节和 860 字符切片（如 `#138` 首轮 `306..1166` 截掉 `D17:13`）。因此必须分开报三层漏斗：上游 `R@10`、过阈值候选率、以及按 `trace.turns[*].sources` `[start,end)` 核对的实际可见率。
**白话** `R@10=1.0` 只说明答案进过初选前十，被精排阈值滤掉或被字数切片裁掉后，答题模型根本没看见。
**依据** `eval/external/locomo/run_locomo_m8_e2e.py:190-224 build_evidence_blocks_from_ask`、`memory/pg_hybrid_retrieval.py:189,998-1005`、`docs/reports/external-locomo/m817_conv26_50_analysis.md`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q094 看真实主体归因错题 `#138`：即使 `locomo_12f076e121` 强化了人物约束提示词、模型也主动调 `read_source` 读到了 `0..1217` 全文，它为什么还是把 Melanie 分享的抽象画说成 Caroline 分享的，而且服务端引用校验全绿通过？
**专业回答** 这直接击穿了「引用真实 = 主体归因正确」的幻觉。`#138` 问 10 月 13 日 Caroline 分享了什么画，而原文 `D17:13` 里 Caroline 只说自己在尝试抽象画，`D17:14` 是 Melanie 分享蓝底抽象画照片，`D17:15` 是 Caroline 夸赞。保留版 `locomo_893c92b5b6` 里 `E1` 虽截在 `306..1166` 但已完整包含 `D17:14–16`，模型顺着问句错误前提把画归给 Caroline；强化提示词版 `locomo_12f076e121` 虽触发 `read_source(E1)` 展开全文，末轮仍并列写出「Caroline 分享了抽象画」与「Melanie 分享了蓝底抽象画」两条矛盾主张，且都挂 `E1`。服务端 `render` 与 `validate` 只核验 `E1` 是可见实证、版本与原文区间真实存在，完全不校验「谁做了什么」是否被原文语义蕴含。改进设想是把主体-动作-事件时间核验独立出后置判断，不再只靠改提示词。
**白话** 服务端只核对了「这页纸确实存在且给模型看过」，没核对模型是不是把张三说的话安到了李四头上。
**依据** `agent/memory_qa.py:204-224 render`、`docs/reports/m9-agent/README.md`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`、`docs/reports/m9-agent/locomo_12f076e121_agent.json`

### Q095 再追计数题 `#40`（2023 年 Melanie 去海滩几次）：M9 回放确实调对了 `aggregate_events`，返回 `distinct_records=3, additional_mentions=5, more=false`，为什么保留版把 `D6:16` 照片分享日当 2023 露营，改提示词后还退化成「至少两次」？
**专业回答** 这暴露了「卡级去重计数」「原文提及扫描」与「真实事件总数」三套口径的错位。源码里 `aggregate_events` 只对 `episodic` 卡按 `(event_time, normalized_summary)` 精确去重，且话题用 `strpos` 子串匹配：实测 `#40` 中同一篇 `note_094f48afd0c5` 抽出的 3 张表述略异的卡被算成 `distinct_records=3`，跨日期或换词复述的同一趟出行既无法合并也容易漏词；另 5 条 `additional_mentions` 来自 `notes` 子串扫描（单测 `test_event_mentions_do_not_increment_structured_count` 虽证实不累加到 `distinct_records`），但带入了无发生年份的旧照——`D6:16` 只证明 2023-07-06 分享过海滩露营照，`D8:16` 是海滩婚纱照。模型在保留版误把分享日当 2023 露营，强化提示词版更直接外推成「至少两次」，因此回滚了该提示词。
**白话** 数据库算的是“不重样的卡片条数”，发照片的日期也不等于去玩的年份，把这些混着数必然算错真实次数。
**依据** `memory/qa_tools.py:267-333 ReadTools.events`、`tests/test_m9_agent.py:341-347 test_event_mentions_do_not_increment_structured_count`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`、`docs/reports/m9-agent/locomo_12f076e121_agent.json`

### Q096 看时间题 `#29`（Melanie 什么时候去陶艺课）：同一条 `2023-07-15` 写着 `"Last Fri"` 的笔记，为什么早期回放答成 7 月 15 日或 12 日，加上 `relative_dates()` 后就稳成 7 月 14 日？这个确定性日历函数自己有没有语义反例？
**专业回答** 实测表明纯靠大模型口算星期极不稳定：`2023-07-15` 是周六，`live_restored` 和 `1ea234377c` 把 `"Last Fri"` 算成 15 日，`26754bd384` 算成 12 日；在 `pack()` 中调用 `relative_dates()` 以 `note.event_time[:10]` 为锚点确定性注入 `{"Last Fri":"2023-07-14"}` 后，后续三轮回放全部稳答 `14 July 2023`。但按源码审视，它有三个明确失效边界：一、`_WEEKDAY` 正则只认英文 `(last|next)+星期`，对 `yesterday`、`two days ago`、`last week` 以及中文「上周五/前天」完全失效；二、公式 `((target - day.weekday()) * direction) % 7 or 7` 永远取最近一个同星期，面对周六说 `"Last Fri"` 究竟指昨天（14 日）还是上周五（7 日）的英语口语歧义会一刀切；三、同段摘录出现多个同名短语时字典键会互相覆盖。
**白话** 把星期换算交给代码治好了大模型瞎算日期，但现在这套正则只认英文星期短语，遇到中文或口语歧义还会失灵。
**依据** `agent/memory_qa.py:145-148 pack`、`agent/memory_qa.py:186-201 _WEEKDAY/relative_dates`、`tests/test_m9_agent.py:218-224 test_weekday_uses_source_date`、`docs/reports/m9-agent/locomo_1ea234377c_agent.json`、`docs/reports/m9-agent/locomo_26754bd384_agent.json`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q097 看 `#184`（Caroline 弹什么乐器）和 M8 审计里的 `#29/#152/#164/#168`：LoCoMo 把 `#184` 标成 Cat 5 对抗题（金标 `ABSTAIN`），但 M9 从 `D15:21` 和 `D5:5` 查出 Caroline 明说弹木吉他和学钢琴；`#29` 同模型裁判嘴上算对了却判 `false`。只报一个「端到端准确率」到底错在哪？
**专业回答** 混报单一准确率会把「数据标注噪声、盲审裁判偏差、检索截断和模型推理错误」揉成一锅粥。实测证据很硬：一、上游脚本给空金标（`#30/#46`）赋 `1.0`，`evidence_metrics` 剔除后 38 题 `tR@10` 从 85.83% 降为 85.09%；二、`judge_answer` 用 `qwen-plus` 自答自判且不传原文，导致 `#29` 裁判自己推演完 `14 July 2023` 正确却输出 `correct=false`，`#152/#164/#168` 模型显式拒答并指正说话人反被判编造（显式拒答 8/10，裁判仅过 5/10）；三、`#184`、`#188` 属于 Cat 5 对抗标签在长对话中存在真实原文命中。因此必须拆开报：剔空金标 `R@10`、实际可见率、引用核验率、异构带原文裁判的主张级主体/时间支持率，以及对抗题显式拒答率。
**白话** 单看一个总准确率就像拿坏秤称混装货，裁判误杀和题库错标都会掩盖系统真正该修的问题。
**依据** `scripts/locomo_lab.py:86-94 evidence_metrics`、`eval/external/locomo/run_locomo_m8_e2e.py:242-243,362-383`、`memory/llm_helper.py:225-269 judge_answer`、`docs/reports/external-locomo/m817_conv26_50_analysis.md`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`

### Q098 你们 README 写了「选工具 14/16、6 题回放全 200」，如果直接质疑这是对着 16 道合成题和 6 道旧错题过拟合，你拿什么反驳，又有哪些泛化性结论是你现在绝对不敢声称的？
**专业回答** 不反驳，因为把它们吹成泛化准确率本身就是不诚实的。首先，16 题 `m9_acceptance.json` 是在同一合成占位 `E1`、不执行工具的协议下反复调提示词从 6/16 提到 14/16 的，只校验了工具名，既非盲测也未校验参数质量——例如 `selection_verified.json` 里 `m9_tool_08` 填了 `topic="马拉松比赛"`，按 `aggregate_events` 的 SQL `strpos` 子串规则，原文只写「马拉松」或「全马」就会静默漏召；其次，6 题回放仅取自 `conv-26` 一个英文对话的诊断样例且未跑裁判。目前实测真正站得住脚的只有：26 个 M9 用例（共 134 项及 46 项分布式写测试）验证了协议、权限、并发失效与 8 工具 PG 可执行性，以及单实例完整链路跑通；绝不敢声称全量 LoCoMo 准确率提升、中文真实分布泛化或多副本压测达标。
**白话** 这组数据只证明了协议和链路跑通了、工具大多能选对，远远不能拿来吹泛化准确率和线上抗压能力。
**依据** `docs/reports/m9-agent/README.md`、`eval/external/locomo/m9_acceptance.json`、`docs/reports/m9-agent/selection_verified.json`、`docs/reports/m9-agent/locomo_893c92b5b6_agent.json`、`memory/qa_tools.py:276-277`

### Q099 既然现状不能证明泛化收益，怎么基于已有的 `locomo_lab.py` 和 `--mode single/clues/agent` 设计一套能真正证伪「M9 八工具受限 ReAct 是否优于单轮检索」的对照实验？
**专业回答** 关键是同快照盲测、三模式同源对照和拆维度证伪。利用现有 `M9_MODE` 与 `locomo_lab.py` 框架，先冻结同一 PG 快照与固定 `after_sequence`，构造与现有 16 题和 `conv-26` 6 题完全隔离的双盲测集（其余 9 段 LoCoMo 对话 + 覆盖任务/画像/历史/计数/对抗的独立中文个人笔记集），在相同检索与模型配置下平行跑 `single`（关弱线索无补查）、`clues`（露弱线索但不补查）和 `agent`（允许一次补查）三组。记录六项正交指标：剔空金标 `R@10`、按 `sources` 算的实际可见率、工具与参数命中率、异构带原文裁判的主张级主体/动作/时间支持率、502/504 失败率、P95 延迟与 token 成本。证伪门槛写死：若 `agent` 在多跳/计数/历史题上的净正确率增量，抵不过单跳误调工具退化与超时失败增量，则八工具方案不成立。
**白话** 拿没调过参的新题在同库同快照下跑三组对照，只有收益压过耗时、报错和误调代价才算真赢。
**依据** `scripts/locomo_lab.py:130-265 run`、`eval/external/locomo/m9_replay.py:11-28 replay`、`apps/qa_router.py:103-105`、`agent/memory_qa.py:227-246 run_agent`

### Q100 最后收口：M9 目前明确标为「隔离 owner 试验版，不应直接对公网开放」。如果要把它推进到多用户、多副本生产环境，结合全卷暴露的最致命瓶颈，你会怎么排 P0/P1/P2 优先级，为什么顺序不能倒？
**专业回答** 必须按「先可观测与正确性基线、再多租户安全与分布式配额、最后能力扩张」推进，顺序不能倒。P0 先补硬伤：把工具入参、`decide(audit)` 和 502 原始输出落进 trace，把 `pack()` 字节丢弃回写 `coverage["more"]`，修掉 `ReadTools` 传 `OWNER` 短路 `_resolve_person` 别名，并在 `render` 后补独立的主张级主体/时间语义核验——否则直接放量只会放大静默截断和 `#138/#40` 这类挂真引用的错答。P1 再补安全与容量：用可吊销的用户/空间动态鉴权与细粒度 ACL 取代静态单空间令牌，把进程内四组信号量迁到 Redis 分布式配额、隔离共享 GPU 队列，并给网关超时留缓冲。P2 先立独立中英文盲测与异构裁判门禁，再按失分结构升级事件语义去重、中文相对日期或受控两跳。
**白话** 必须先把日志盲区、静默截断和人物错归因补牢，再上多租户鉴权和集群限流，最后才谈加复杂推理功能。
**依据** `agent/memory_qa.py:105,134-166,186-224`、`memory/qa_tools.py:19,206-210,267-333`、`memory/pg_hybrid_retrieval.py:608`、`apps/qa_router.py:27-34,58-81,108-137`、`apps/space_gateway.py:62-68,85-87`、`docs/reports/m9-agent/README.md`
