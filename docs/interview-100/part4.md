# 融合版顶级项目深挖 · 第4卷（Q061–Q080）：从查询到选证据与分布式推理

### Q061 为什么要把原文和记忆卡拆成两套词法加向量池再做 `_link_sources` 桥接，直接查合并索引不行吗？

**专业回答** 记忆卡是结构化演化视图，改写或状态更新后常丢掉原话措辞（例如原话写“周三把旧合同寄给老王”，任务卡更新后只剩“已完成：寄合同”），而原话没有按卡做权限隔离。因此 `retrieve_grounded_context` 先对 `memories` 与 `notes` 各自做词法加向量召回，仅在 `requester == owner_id` 时开放原话通道，防非 owner 借整条笔记读到未共享卡；再用 `_link_sources` 按当前 `note_revision` 把命中原话反查回活跃卡，加权 `0.75/(rrf_k+source_rank)`。源码推断有两个规模边界：`memory_vectors` 虽有 HNSW 索引但不含 `space_id` 列，跨空间过滤易退化；`note_embeddings` 仅建 `(note_id, model)` 主键而无 HNSW，单空间笔记大增时会退化为过滤扫描。后续设想是补原话向量索引并结合空间过滤优化。

**白话** 卡片管最新状态、原话保原始措辞，两路分着找既能守住权限，又能在卡片改写后顺藤摸瓜找回证据。

**依据** `memory/pg_hybrid_retrieval.py:237-359` (`_search_memories_single`, `_search_notes_single`)、`memory/pg_hybrid_retrieval.py:576-603` (`_link_sources`)、`memory/pg_hybrid_retrieval.py:841-858` (`retrieve_grounded_context`, `allow_raw`)、`alembic/versions/20260718_0007_memory_hybrid_retrieval.py:100-102` (`ix_memory_vectors_ready_embedding`)、`infrastructure/schema.py:289-297` (`NoteEmbedding`)。

### Q062 `search_memories` 对最多 7 个子句叠加 RRF，高频无关卡会不会靠多子句累分把冷门子问的真证据挤出 `pre_limit`？

**专业回答** 会，纯 RRF 累加确实存在“主问高频词卡霸榜、第二问冷门证据出局”的风险。例如问“喝咖啡和喝茶各有什么讲究”，某条泛泛提过“日常习惯”的卡在主问和多个子句都进前 10，按 `weight*(1.20/(60+rank))` 多次叠加就会盖过只命中“喝茶”的单卡。因此 `search_memories` 在截断到 `pre_limit=max(top_k*3, 24)` 前调用 `_round_robin_top_k`：跳过总问（索引 0），为每个子句依次保底 2 个最高分不重复文档，再用全局 RRF 填满余槽。源码推断其边界在于：`recall_queries` 最多出 6 个子句，保底就会占去 12 槽；若某子句前 2 名全是误匹配噪声，反而会挤压依赖全局语义的长尾卡。证伪方式是在 `TraceTodo-zh-100-Hard` 上做 `_round_robin_top_k` 开关消融，观察 `multi_evidence` 组召回变化。

**白话** 复合问题容易被话多的老熟人占满候补席，轮询保底就是硬给每个小问题先留两个前排座位。

**依据** `memory/pg_hybrid_retrieval.py:146-172` (`_round_robin_top_k`)、`memory/pg_hybrid_retrieval.py:360-426` (`search_memories`)、`memory/grounded_answers.py:278-284` (`recall_queries`)、`memory/fts_tokenizer.py:118-157` (`split_compound_query`)。

### Q063 上一题靠 `_link_sources` 桥接原话和卡片，单条笔记派生多张卡时，按 `pool_size` 截断还会漏卡吗？

**专业回答** 仍可能漏，只是比旧版大幅收敛。实测记录显示，旧版按“命中笔记条数”限制 `_link_sources` 返回卡数，单条偏好切换笔记同时派生新旧两张卡时，随机重建空间 20 次漏答 10 次；第 14–16 版改为统一按精排候选预算 `pool_size = max(24, 3 * top_k)` 截断后，独立重建 50 次全部通过。但源码分析仍有反例：`_link_sources` 按 `l.source_rank, m.event_time DESC, m.id LIMIT :lim` 取卡，若单条超长笔记（上限 32KB）拆出超过 24 张卡，较早或靠后排序的目标卡会被 `LIMIT` 裁掉，且后续送 CE 时 `mem_hits[:pool_size]` 也可能把低分桥接卡挤出。改进设想是按来源笔记配额或子句词项做二次筛选，并用单笔记超 24 卡的压测用例证伪。

**白话** 原来命中几条原话就只带回几张卡，一记多卡必漏；放宽到整个精排候补容量后稳多了，但单条笔记拆出几十张卡时还是可能被截断。

**依据** `memory/pg_hybrid_retrieval.py:576-603` (`_link_sources`)、`memory/pg_hybrid_retrieval.py:854-858` (`pool_size`)、`memory/pg_hybrid_retrieval.py:916` (`mem_hits[:pool_size]`)、`docs/reports/m8-runtime/README.md:165`。

### Q064 还没跑 CE 就先用 `_resolve_person` 和 `_profile_cards` 把 `direct` 卡插到队首，别名冲突或中途改名会不会串人？

**专业回答** 不会靠模糊匹配硬串，而是用三层硬护栏防错人。第一，`_resolve_person` 扫描全空间含显式别名标记且未遗忘、修订号匹配的 `semantic` 卡，只在别名唯一指向单主体且无链式/环状跳转时展开（两人都叫同外号直接置 `ambiguous_person=True` 拒答），且非 owner 的 `access_context` 直接跳过别名扩展。第二，`direct` 直取仅在 `abstain_rerank_threshold <= 0.28` 时生效，调用方提高拒答阈值就会关闭直通，防绕过严格门控。第三，CE 返回后第 1213 行再次调用 `_resolve_person`，若推理期间别名原话被改或忘导致映射变化，立即拒答。源码推断的局限是仅覆盖 `ALIAS_MARKERS` 正则内的单跳显式别名，隐喻或二跳称呼不会自动联想。

**白话** 查明确人名属性时允许抄近道直取档案卡，但前提是绰号全库唯一且活着，算完重排还得再核对一遍，防中途改名串人。

**依据** `memory/pg_hybrid_retrieval.py:605-653` (`_resolve_person`)、`memory/pg_hybrid_retrieval.py:865-919` (`direct`, `abstain_rerank_threshold <= 0.28`)、`memory/pg_hybrid_retrieval.py:1213-1215` (别名二次复核)、`memory/grounded_answers.py:68-97` (`ALIAS_MARKERS`, `explicit_alias`)、`tests/test_tracetodo_merged_pg.py:385-491`。

### Q065 为什么要把记忆卡和原话合在一次 `_rerank` 里算，且去重 `searchable_text(for_rerank=True)` 凭什么让冷查询吞吐几乎翻倍？

**专业回答** 把记忆卡和原话合并进同一次 `score_pairs(query, docs)`，可把每条子句的跨网推理往返减半，回包后再按 `offset` 各自用本池 `max_rrf` 归一化，避免两池分数互相污染。实测曾定位到一个性能瓶颈：默认 `searchable_text()` 会把 `title`、`summary`、`event_summary` 和内部类型标签全拼进去，重复句大幅拉长 Transformer 序列；在 512 条冷查询、24 并发（MPS 限 2、CUDA 限 8）实测中，仅启用 `for_rerank=True` 剥离内部标签并用 `dict.fromkeys(fields)` 去重重复字段，吞吐就从 15.18 次/秒提至 24.08–29.34 次/秒，P95 从 3.00 秒压到 1.33–2.12 秒，且 512/512 引用正确。需说明该收益针对原文与卡片高度重合负载；证伪不伤召回要看第 2–10 组 478 题回归（实测 475/478）的开关对照。

**白话** 卡片和原话拼车跑一次重排省掉一半网络来回，再把卡片里反复粘贴的标题摘要删掉，模型少读废话，速度几乎翻倍。

**依据** `memory/pg_hybrid_retrieval.py:199-235` (`_rerank`)、`memory/pg_evidence_store.py:131-164` (`MemoryCardView.searchable_text`)、`docs/reports/m8-runtime/README.md:108-119` (`冷查询`实测表)、`docs/reports/m8-runtime/README.md:175` (`qa_replay.json`)、`docs/reports/m8-runtime/runtime_evidence.json:13760-13799` (`cold_read_protocol`)。

### Q066 `_rerank` 融合分用 `max` 取多子句最大 CE 概率，前半句高分但后半句无证据时，怎么防止整题绕过拒答？

**专业回答** `_rerank` 排序时确实取各子句最大概率，再按 `0.58*prob + 0.22*max(0,vector_score) + 0.20*rrf/max_rrf` 融合，否则只命中单一子句的真卡会被均值拉低出局。为防前半句 0.99 替后半句背书，`_rerank` 同时把各子句原始概率记入 `clause_scores`，后续 `compose_answer` 逐个遍历 `targets` 时按 `dict(h.clause_scores).get(text)` 恢复该子问独立分数再判 `compatible`，缺项累加 `unanswered` 并转 `partial`。但实测仍有边界：第 10 轮 `m8-crosscheck`（正确拒答 15/16）中，一题前半句指定无记录设备编号、后半句追问维护措施，仍错引了其他记录，暴露出跨子句前提依赖未联动。改进设想是在 `compose_answer` 把前半句未命中实体标为硬前提，前提落空时禁止后半句借题作答。

**白话** 排位取最高分是不想埋没偏科证据，作答时再拆回各小问单独算分，但前后两句共享一个不存在的前提时仍可能漏判。

**依据** `memory/pg_hybrid_retrieval.py:214-224` (`_rerank`, `clause_scores`)、`memory/grounded_answers.py:1203-1226` (`compose_answer`, `clause_scores`)、`docs/reports/m8-runtime/README.md:153`。

### Q067 拒答门控同时有 `rerank_min_prob`、`abstain_rerank_threshold` 和 CRAG 核验，这三道闸门在参数和失败兜底上有什么隐患？

**专业回答** 源码里存在两处明显口子。第一，`PostgresHybridRetriever` 默认 `rerank_min_prob=0.08`、`abstain_rerank_threshold=0.28`，但在 `apps/merged_eval_api.py:482-489`，只要 `/api/ask` 传入非 0.28 的自定义阈值或关闭重排，新建实例就会把 `rerank_min_prob` 改设为 `0.01`（源自 `dev_calibration_grid.json` 中 `0.01` 保住 98.04% 召回、`0.12` 跌到 90.20% 的调参史），导致默认路径与自定义路径滤噪口径不统一。第二，开启 CRAG 后（Iter 4 实测把硬核集拒答率从 70% 推到 90%、盲测 test 100%），`verify_evidence_answerable` 在网络超时或 JSON 解析失败时竟返回 `{"answerable": True, "reason": "verifier_fallback"}`，属于 fail-open，LLM 抖动时会放过无答案幻觉。改进设想是核验失败时回落本地 `abstain_rerank_threshold` 与 `focus_attr` 门控。

**白话** 自定义阈值接口悄悄放宽了初筛门槛，而大模型拒答裁判报错时居然默认放行，上游一抖动就可能放跑幻觉。

**依据** `memory/pg_hybrid_retrieval.py:189-197, 997-1019, 1149-1211` (`rerank_min_prob`, `abstain_rerank_threshold`, `verifier_result`, `focus_attr`)、`apps/merged_eval_api.py:480-490` (`ask`)、`memory/llm_helper.py:137-175` (`verify_evidence_answerable`)、`docs/reports/flywheel/dev_calibration_grid.json:1-322`、`docs/reports/记忆系统多轮迭代与公开榜单测评结果书.md:27-39`。

### Q068 M9 问答 Agent 的 `pack()` 把证据硬压在 6000 UTF-8 字节和 10 条以内，二轮拼装和字节截断会不会把关键否定词或强证切掉？

**专业回答** 会，这是固定输入预算下的显式取舍。`pack()` 按 UTF-8 字节而非特定 tokenizer 控上限，是为了给字节级分词器提供保守上界；默认通过 `Piece.fragment(860)` 从 `anchor` 前 80 字符开窗，`read_source` 展开扩到 3200 字符。超 6000 字节时执行 `excerpt.encode()[:size].decode(errors="ignore")` 尾部硬切（剩不足 96 字节跳过），源码推断这可能切掉句尾反转条件（如“但后来取消了”）。二轮补查按 `([expanded] if expanded else []) + kept[:2] + extra.items + remaining_items` 拼装，一条展开的中文长原文就能吃掉大部分 6000 字节配额，把后排强证挤出窗口，且弱线索 `H` 不可直接引用。实测 6 题回放中 #138 即使看到展开原文仍把说话人颠倒，说明长度预算不能替代主体归因校验。证伪可用“末尾带反转条件的长笔记”扩充 `test_evidence_budget`。

**白话** 6000 字节的盒子一旦塞进展开的长原文就快满了，后面的新证据容易被挤出去，按字节硬切尾巴还可能把关键反转词切丢。

**依据** `agent/memory_qa.py:134-166` (`pack`)、`agent/memory_qa.py:293-301` (`run_agent`, `kept`)、`memory/qa_tools.py:107-111` (`Piece.fragment`)、`docs/reports/m9-agent/README.md:40-44`、`tests/test_m9_agent.py:55-87` (`test_evidence_budget`)。

### Q069 分布式写入里 `after_sequence` 读屏障只等 `memory_watermark >= target`，为什么屏障放行后查询仍可能漏召回刚写的记录？

**专业回答** 因为记忆提交水位与向量建索引是解耦的。分布式路径中，`DeferredStore.sync_note_indexes` 和 `sync_memory_indexes` 在事务内只同步更新 `fts_tokens` 并删除旧向量，把向量计算交给 `write_embed` 异步队列；而 `apps/merged_eval_api.py:barrier()` 只检查 `write_heads.applied >= target`（最多等 0.5 秒，超时返 202），不等向量就绪。双副本实测中就曾出现 Mac 侧 64 条记忆全部提交，但仅 45 条笔记和 34 张卡建完向量的瞬时滞后。此窗口内，近义改写问法无法命中 `pgvector`，只能退化靠 `tsvector` 字面匹配。M9 入口用 `qa_router.py:coverage()` 查 `note_embeddings` 修订号和 `memory_vectors.content_hash` 缺口，把 `unindexed_notes`/`unindexed_cards` 告知模型，要求勿将未索引判为不存在。改进设想是按场景提供等待向量水位的严格屏障选项。

**白话** 读屏障只管卡片落库和字面索引更新完，不管语义向量算没算好，所以刚写完就换个近义词去问可能一时漏召回。

**依据** `memory/distributed_write.py:74-105` (`DeferredStore.sync_note_indexes`, `sync_memory_indexes`)、`apps/merged_eval_api.py:249-263` (`barrier`)、`apps/qa_router.py:37-53` (`coverage`, `unindexed_notes`, `unindexed_cards`)、`docs/multihost-write.md:148`、`docs/reports/m8-runtime/write_barrier.json:1-217`。

### Q070 跨网跑 CE 或多轮工具要耗时数百毫秒，期间如果用户编辑或遗忘了同一条笔记，现有复核机制能完全挡住脏引用吗？

**专业回答** 能挡住绝大多数并发修改，但普通 `/api/ask` 与 M9 的隔离粒度不同。`retrieve_grounded_context` 在 CE 返回后，先以 `read_conn()` 核对 `memories.current_version`，再查 `_live_notes` 核对 `is_forgotten` 和 `revision`，最终拼引文时第 1279 行再验 `quote in n.visible_content()` 且 `cited == {s["note_id"] ...}`，不符就整题拒答“引用的原话已变更”。但源码推断这些检查跨越了多次独立 `read_conn()`，不是单一快照，在最后一次查询到回包之间仍有极窄提交窗口。M9 更严格：`ReadTools.validate()` 在单个 `REPEATABLE READ, READ ONLY` 事务里一次性校验全部暴露材料，且 `run_agent` 末轮对非 `search`/`read_source` 的结构化工具重跑比对 `latest != extra`，不一致直接抛 `StaleEvidence` 转 HTTP 409。

**白话** 普通问答在重排后分步核对版本号和原话，能拦截推理中途删改，但靠多次单查拼装；M9 则用数据库只读快照一次性通验全部材料，一有变动直接 409 打回。

**依据** `memory/pg_hybrid_retrieval.py:1034-1059, 1254-1283` (`retrieve_grounded_context`, `_live_notes`, `cited !=`)、`memory/qa_tools.py:334-376` (`ReadTools.validate`, `REPEATABLE READ`)、`agent/memory_qa.py:273-279` (`run_agent`, `latest != extra`)、`apps/qa_router.py:124-125` (`StaleEvidence`)、`tests/test_m9_agent.py:201-210, 265-281`。

### Q071 分布式模式下 `neural_pool.py` 按物理节点共享并发额、客户端故障时宁可抛 `NeuralUnavailable` 也不降级离线哈希，这样设计防什么？

**专业回答** 防向量空间污染与单卡过载。若分布式写入时模型闪断就静默降级到 `SemanticHashEmbedder`，1024 维伪向量会与 `BGE-M3` 混存同表，导致余弦相似度永久失真；因此 `TRACETODO_DISTRIBUTED=1` 下 `PluggableEmbedder` 启动不探活、置 `active_backend="pending"` 并锁死 `BAAI/bge-m3`，每次响应严检模型名、批长、1024 维和有限数（`validate()` 拦截 `NaN`/`Inf`），异常直接抛 `NeuralUnavailable` 转 503，由异步任务重试绝不落脏向量。同时，当同一 GPU 托管向量与 CE 两种服务时，`capacity.setdefault(node, Semaphore(...))` 按物理 URL 共享并发上限，防两角色并发叠加压垮单卡。以上行为已由多机单测覆盖验证。

**白话** 宁可一时报错等重试，也绝不往向量库里掺“假哈希向量”，同时同一张显卡上的向量和重排必须共用一份名额。

**依据** `apps/neural_pool.py:16-30, 55-65` (`validate`, `lifespan`, `capacity`)、`memory/semantic_embedder.py:14-18, 76-81, 124-130, 168-186, 224-253` (`POOL_MODELS`, `NeuralUnavailable`, `PluggableEmbedder`, `PluggableReranker`)、`tests/test_multihost.py:157-179, 267-285` (`test_model_replica_limits_are_shared_across_roles`, `test_distributed_no_hash_substitution`)。

### Q072 `neural_pool.py` 排队时为什么弃用 `asyncio.wait_for` 改用 `asyncio.wait({grant})` 并在取消分支补调 `_release`，超时切副本时总耗时如何兜底？

**专业回答** 改用 `asyncio.wait({grant}, timeout=budget)` 是为了堵住槽位刚移交但调用方恰好被取消引发的名额泄漏。`_release` 会同步挑出最早兼容该副本的 waiter 删表并 `grant.set_result(node)`；若用 `wait_for`，外层在移交完成、协程恢复前取消会吞掉已到手的槽位，改为 `wait` 后在 `CancelledError` 分支检查 `if grant.done(): _release(grant.result())` 即可原路转交（例如 4 个排队协程里队首刚获移交就被取消，名额直接递给队二而不丢槽）。但源码推断总耗时边界存在放大风险：排队预算 `budget` 默认 `1.5s` 跨副本扣减，而每次发下游的 `httpx.AsyncClient(timeout=Timeout(6, connect=1))` 独立计 6 秒读超时，双副本先后读超时时单次 `infer()` 可拖至约 13.5 秒。改进设想是把总请求剩余 deadline 透传为单跳上游超时上界。

**白话** 手动移交排队名额最怕“刚递出去对方就撤了导致名额黑洞”，所以取消时必须归还；但排队限时和单次上游 6 秒超时分开算，双副本都卡死时总耗时会叠加。

**依据** `apps/neural_pool.py:67, 105-179` (`_release`, `_reserve`, `infer`, `httpx.AsyncClient`)、`tests/test_multihost.py:230-264` (`test_model_capacity_handoff_respects_order_roles_and_cancellation`)。

### Q073 为什么把 Mac MPS 并发上限从 8 降到 2（406 CUDA 维持 8）反而让冷查询 P95 从 5.8 秒降到 3.0 秒，写入从 4 降回 2 也快了 10 倍？

**专业回答** 根因是 MPS 串行化叠加本地池队头阻塞。`apps/gpu_neural_server.py:35` 为 MPS 设了进程级 `_inference_lock = threading.Lock()`（CUDA 为 `None`），因 BGE-M3 与 CE 共用同一 Metal 流，分词、计算和拷回全程串行。若池给 MPS 放行 8 或 4 并发，多余请求全堵在锁后干等，既无并行收益又拉长尾延、甚至撞 6 秒超时，还把本可由 `MODEL_ROUTE=prefer_local` 及时溢出到 406 CUDA 的流量滞留在 Mac。实测佐证：冷查询从 `8/8`（P95 5.16–5.91s）改为 `MODEL_REPLICA_LIMITS` 限 MPS=2、CUDA=8 后 P95 降至 3.00s；写入 `paced19`（2/8）Mac 入库至索引 P95 仅 0.78s，`paced20` 调到 4/8 暴涨至 7.91s；70 条/秒下 `prefer_local`（12.27s）显著优于全轮询 `paced17`（46.02s）。

**白话** Mac 显卡上两个模型只能排单队跑，塞太多请求只会原地堵车还不让路；把本机并发压到 2，多余流量才能及时溢出到 406 的 4090 上。

**依据** `apps/gpu_neural_server.py:32-36, 67` (`_inference_lock`, `_infer`)、`apps/neural_pool.py:39-44, 60, 151` (`MODEL_REPLICA_LIMITS`, `MODEL_ROUTE`)、`docs/reports/m8-runtime/README.md:92-119` (`paced16/17`, `paced19/20`, `冷查询`)、`tests/test_multihost.py:188-227`。

### Q074 `core/inference_batch.py` 为什么让 leader 睡完 `window_ms` 先抢 `self.resource` 再抢 `self.lock` 弹 `pending`，而且批内单条报错为何连累整批？

**专业回答** 先等 `self.resource` 再瞬时拿 `self.lock` 执行 `pending.pop(settings)`，是为了绝不抱着入队锁等 GPU，并让设备繁忙期间到达的新请求自动并入下一批（例如 MPS 正算上一批时晚到的请求直接拼进同一组，一次过锁算完）。拆成 `CallBatch` 与 `InferenceBatch` 是因为纯推理可用 `dict.fromkeys` 去重共享输出，而数据库领任务/提交/XACK 即使入参重复也必须保持各调用方独立。批内异常传播是合批代价：`predict` 报错或输出条数不符时，leader 只能把同一异常广播给整组 `waiter`。在 `apps/write_worker.py:73-82`，`_commit_prepared` 对批提交异常做了降级——逐项重验租约重试纯 SQL 回调，不重跑模型推理；`BatchVectors` 批推理失败则由外层任务重试队列隔离恢复。

**白话** 领队先抢显卡，抢到瞬间再把候车厅攒的同路人一把带走，既不堵门又能多拼车；拼车翻车会连累同车人，所以写库层补了“翻车后逐单重验重试”的保险。

**依据** `core/inference_batch.py:9-67` (`CallBatch`, `InferenceBatch`)、`apps/write_worker.py:23-36, 48-83` (`BatchVectors`, `ParallelWorker._commit_prepared`)、`tests/test_inference_batch.py:74-183` (`test_busy_device_does_not_seal_the_next_batch_too_early`, `test_batch_failure_releases_all_requests_and_the_next_batch_can_succeed`)。

### Q075 `core/inference_cache.py` 用 `pending` Future 合并并发冷 miss，交叉请求为何不会死锁，无重复冷查询开了它为何反而略慢？

**专业回答** 防死锁靠的是“先解己责、再等他人”：`fetch()` 持 `self.lock` 一次性把请求切分为命中 `found`、他人计算中 `waits` 和归己计算的 `missing`（登记新 `Future`），随即放锁，**先算完所有 `missing` 并逐个 `set_result`/`set_exception`，之后才在第 69 行等待 `waits`**。就算 A 持 `a` 等 `b`、B 持 `b` 等 `a`，两边都先算完自己的再等对方，无法成环。键用 `(setting, sha256(query), sha256(text))` 防分隔符混淆，值用 `array("d")` 省 Python float 对象并复制返还防污染。实测显示：16 并发错开 12ms 发 2 种重复题（`coldB8`→`coldB9`），8 轮向量和重排均由 16 批降至 8 批（`embed_joined=352`、`rerank_joined=224`）；但零重复冷查询 `before9`→`after9/base9b` 吞吐从 16.82 略降至 16.54/16.24 次/秒，印证全冷 miss 下只增加哈希与锁开销。

**白话** 拼单缓存规定“谁领的菜谁先炒完上桌再去等别人”，交叉点菜也不会死锁；但全都不重样时，这套拼单记账反而多花一点点零碎开销。

**依据** `core/inference_cache.py:10-75` (`InferenceCache.fetch`)、`tests/test_inference_batch.py:13-72, 100-108`、`eval/probe_inference_overlap.py:14-63`、`docs/reports/m8-runtime/runtime_evidence.json:13579-13757` (`coldB8`, `coldB9`)、`docs/reports/m8-runtime/README.md:110-119`。

### Q076 同样是 3ms 数据库合批，为什么 `write_embed` 合批让 406 索引排队 P95 从 43.72 秒骤降到 0.56 秒，而 `paced11` 给抽取和提交也合批领取却越调越慢？

**专业回答** 根因在于任务是否受单空间队头因果链约束。`write_embed` 只做无序向量补写，合并领取与 `commit_prepared_tasks` 批量提交可把几十次同步落盘 WAL fsync 压成极少事务（`write_barrier.json` 中 32 个 `write_embed` 仅产生 4–5 个 `completion_xids`），因此 `paced7` 把 406 索引排队 P95 从 43.72s 压到 0.56s。反之，抽取和提交受单空间串行水位约束，给 `write_extract`/`write_commit` 加 3ms 领取窗口会人为拖慢队首并沿空间串行放大，实测 `paced11` 使 406 提交 P95 从 6.44s 恶化到 20.24s 并被撤回。为防合批死锁与过期租约脏写，`commit_prepared_tasks` 禁止非 `write_embed` 混批，先按 `task.id` 加 `FOR UPDATE` 验租约，再按 `(kind != "note", space_id, oid)` 排序锁来源行核对修订与摘要，提交前再查 `clock_timestamp()` 确认租约有效。

**白话** 建向量互不挨着，拼单写盘能省掉大量磁盘同步等待；但抽取和提交必须按序排队，硬拼单拖慢领头羊，整条队全跟着晚点。

**依据** `apps/write_worker.py:45-83` (`ParallelWorker`, `WRITE_EMBED_DB_BATCH_MS`)、`repositories/postgres/tasks.py:117-187, 794-835` (`claim_tasks`, `commit_prepared_tasks`)、`memory/distributed_write.py:899-943` (`vector_input`, `embed`)、`docs/reports/m8-runtime/README.md:77-89` (`paced6/7/10/11`)、`docs/reports/m8-runtime/write_barrier.json:103-112, 179-188`。

### Q077 系统过载时网关、API、M9 路由和模型池如何分级反压，为什么 `qa_router.py` 要用 `asyncio.shield` 加回调释放读槽位而不是直接 `finally`？

**专业回答** 链路按资源域分层限流而非放任雪崩：`space_gateway.py` 用独立 `OwnerPool` 隔离普通写读（`WRITE_OWNER_CONNECTIONS=80`，等 20s 满抛 `PoolTimeout` 转 503）与 M9 问答（`M9_GATEWAY_SLOTS=4`，满直接 429，按 `X-M9-Budget-Ms` 倒计超时返 504）；写入 API 在 `seq - applied > WRITE_BACKLOG_LIMIT(1024)` 时拒收返 429，PG/模型故障返 503；模型池在 `waiters >= 64` 或排队超 `1.5s` 时返 503 + `Retry-After: 1`。在 `qa_router.py:66-78`，因为 PG 查询跑在 `ThreadPoolExecutor`（默认 2 线程）中，Python 线程无法被协程 `cancel()` 强杀；若客户端断连（499）或超时（504）后立刻 `finally: reads.release()`，旧线程仍占着线程与 DB 连接，新请求涌入会击穿上限。用 `asyncio.shield(future)` 加 `add_done_callback(finished)` 才能保证等同步任务真退出再还槽位并收异常。

**白话** 过载时每层按各自容量果断拒客，而且线程池里的数据库查询停不掉，必须等它真跑完才还名额，否则新旧请求叠在一起会把连接池冲爆。

**依据** `apps/space_gateway.py:36-88` (`OwnerPool`, `M9_GATEWAY_SLOTS`, `WRITE_OWNER_CONNECTIONS`)、`apps/merged_eval_api.py:121-129, 223-231` (`database_unavailable`, `unavailable`, `accept`)、`memory/distributed_write.py:349-350` (`WRITE_BACKLOG_LIMIT`)、`apps/qa_router.py:56-79, 108-138` (`build_agent_router`, `read`, `ask`)、`apps/neural_pool.py:45-47, 176-178`、`tests/test_m9_agent.py:303-339`。

### Q078 `paced22`/`paced23` 压测中网关自动重放了 24 次 POST 和 17 次 GET，为什么它坚决不重放遗忘、人工修改和 M9 问答？

**专业回答** 因为 keep-alive 断链（`RemoteProtocolError`）可能发生在“上游已提交事务、响应头尚未发回”的模糊态，网关只敢重放同分片下具备服务端持久幂等契约的请求。`apps/space_gateway.py:130-146` 规定 `replayable` 仅放行 `GET` 以及带非空 `idempotency_key` 的 `POST /api/notes`、`PUT /api/notes/{id}`（重试原分片原请求体，后端 `Pipeline.receive` 查 `inbox_messages` 原样回旧收据、同键异容返 409）。而 `forget` 与 `manual` 未持久化请求键，盲目重放可能二次脱敏或把已成功的 CAS 更新误报 409；`ask/agent` 涉及真实 LLM 扣费和长耗时，不重放可防雪崩与重复计费。实测 `verification.json` 记录 `paced22`/`paced23` 累计 41 次 `RemoteProtocolError` 均精准重放且客户端零失败，该重试边界已由网关与 Agent 回归单测覆盖。

**白话** 断网时分不清对面到底写没写成功，所以网关只重发只读查询和自带防重单号的新增/编辑，绝不重发会重复扣费或破坏状态的遗忘、改卡和 Agent 请求。

**依据** `apps/space_gateway.py:114-149` (`forward`, `replayable`, `X-Write-Slot`)、`memory/distributed_write.py:300-333` (`Pipeline.receive`)、`docs/reports/m8-runtime/verification.json:56-100` (`gateway_cumulative_counters`)、`tests/test_multihost.py:106-123` (`test_gateway_retries_same_owner_and_only_for_durable_request_keys`)、`tests/test_m9_agent.py:283-301` (`test_gateway_does_not_retry_agent`)。

### Q079 从 `paced4` 调优到 `paced13` 再到读写并发 `during23`，多机场景下哪些延迟来自 SSH 隧道、哪些来自 PG 连接超配、哪些来自读写争抢？

**专业回答** 实测把三类瓶颈拆得很清晰。第一是跨机链路底噪：`distributed-write-multihost.json` 连测 10 次 `/health`，Mac 中位数仅 0.61ms，406 经公网 SSH 达 511.49ms，直接抬高跨机请求下界。第二是 PG 同步提交与连接超配：406 保持同步落盘，3840 条对照中 `paced6` 盲目加并发与连接后，406 提交 P95 从 2.50s 恶化到 10.01s、索引排队飙至 43.72s；经批量向量提交（`paced7`）、合并同组 XACK（`paced10`）、队首无依赖内联提交（`paced12`），至 `paced13` 把连接池收敛为每进程 12 不超配（抽取 16、独立提交 4），406 提交 P95 骤降至 0.96s、索引排队 0.97s。第三是读写争抢 GPU 与 PG：第 17 版固定 1024 查，单读 `baseline17` 吞吐 22.14 次/秒（P95 626ms），叠加 `paced23` 持续写（6144 条/123.6s）后，`during23` 吞吐降至 14.93 次/秒、P95 升至 942ms（P99 1158ms），`paced22` 中 406 独立问答 P99 曾达 5.75s。

**白话** 跨机延迟里有半秒是公网隧道自带的底噪，数据库盲目加连接反而互相踩踏、收紧不超配才把提交压回 1 秒内，读写同时跑时抢显卡和库会让问答吞吐掉三成。

**依据** `docs/reports/distributed-write-multihost.json:325-350` (`health_samples_ms`)、`docs/multihost-write.md:150`、`docs/reports/m8-runtime/README.md:77-91, 121-133` (`paced4`–`paced13`, `baseline17`, `during23`, `paced22/23`)、`infrastructure/database.py:85-120` (`get_engine`)。

### Q080 报告反复声明“不代表生产容量”“端到端未过验收”，现有压测与评测口径究竟有哪些盲区，下一轮如何真正证伪？

**专业回答** 现有口径刻意守住了真实性（用 `--serial-base` 避开缓存、`--balanced` 控分片方差、`audit_write_shard.py` 分机算分位绝不求平均），但也显露五处盲区：一、Mac 跑 Docker tmpfs 而 406 同步落盘，且跨公网 SSH（511ms），均不能代表内网双持久化盘容量；二、长稳写（`paced21` 5 分钟 15360 条）走的是规则抽取与相似会议句，真双路 LLM 仅短测 16 空间 48 条（`dual17`）；三、读写并发只查已写完空间，未测同空间写入瞬间热读；四、质量配对两版共用模型缓存，耗时不可作性能对照；五、独立端到端写入测试（`m8-field`）问答 19/25（76%<85%）、画像 66.7%（<90%），明显低于预构造卡 32/32 与已知卡回归 475/478。下一轮证伪设想：切内网与双机同构持久化盘，联合运行“真双路 LLM 持续写 + 同空间热读 + 30 分钟稳态 + 全新盲测集 + 每条结论主体/时间自动审计”。

**白话** 现在的压测很老实地把缓存、时钟差和内存盘水分全标了出来，但也正因如此，还得补一场“内网落盘 + 真大模型持续满载 + 同空间边写边读”的生产硬仗。

**依据** `eval/audit_write_shard.py:15-151` (`progress_curve`, `trace_writes`)、`eval/load_distributed_write.py:18-45` (`bench_prefix`, `--serial-base`, `--balanced`)、`docs/distributed-write-validation.md:49-51`、`docs/multihost-write.md:70-82, 150`、`docs/reports/m8-runtime/README.md:5-17, 77-78, 127-159`、`docs/reports/m9-agent/README.md:41-45`。
