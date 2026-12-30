# 融合版顶级项目深挖 · 第1卷（Q001–Q020）：融合边界与分布式写入

> 角色：`/role ai-agent`｜模式：`/mode 项目深挖`｜强度：`/strength 顶级 deep`｜风格：`铁面`｜范围：沿一条消息（如 `M1="明天必须提交季度周报"` → `M2="刚才那个已经搞定了"`）叠加编辑、遗忘、断连、宕机与水位追读的故障交错推演。

### Q001 随心记旧入口、同步融合入口和分布式写入共用同一 PG 库，怎么防止混写把 `sequence_no` 和水位写花？
**专业回答** 源码推断三条入口的序号分配方式完全不同：旧入口对 `inbox_messages` 取 `MAX+1`，同步融合对 `notes` 取 `MAX+1`，分布式 `Pipeline.receive` 则原子递增 `write_counters.received`。分布式入口做了以下检查，仍需部署侧隔离其他写入口：`Pipeline.__init__` 强校验 `tenant_id=="default"`；API 启动强制 `PG_URL==DATABASE_URL` 并让 `seed_demo`/`clear_space` 回 409；首次建空间写入 `spaces.source='distributed'`，后续强校验该标记，否则抛 `Conflict` 拒绝。实测仅覆盖新空间，历史旧空间进入该入口会被直接拦截而非自动迁移。
**白话** 就像三台叫号机共用一张表，分布式叫号机干脆只认带 `distributed` 印章的新房间，老房间一律拒之门外。
**依据** `memory/distributed_write.py:282-340 Pipeline.__init__, Pipeline.receive`；`apps/merged_eval_api.py:42-48, 576-578, 611-613`；`memory/pg_evidence_engine.py:139-141 PostgresMergedMemoryEngine.enqueue_note`；`repositories/postgres/dispatch.py:239-243 receive_command`

### Q002 既然分布式入口会检查空间来源，那前端加了无状态分片网关 `space_gateway.py` 后，按 `sha256` 映射 256 槽位在扩缩容迁移时有什么失效边界？
**专业回答** 网关在启动时解析 `WRITE_SHARDS`，`slots` 校验 0–255 连续无重叠，`forward` 按 `sha256(sid).digest()[0]` 路由，并对缺失或 query/body 冲突的 `space_id` 回 422（单测已实测）。但源码推断存在失效边界：路由表仅启动加载一次，且后端 API 不校验 `X-Write-Slot` 或分片归属。扩缩容滚动重启期间，新旧网关会把同一 `space_id` 发往两套 PG 造成双主分裂；证伪只需给两份不同槽位配置的网关并发写同一空间。改进设想是按方案书补齐空间冻结与路由代次校验。
**白话** 网关只在开机时抄了一份门牌表，后端又不核对来客是否走错楼，搬家滚动切换时新旧门卫混用就会把一家快递分送两栋楼。
**依据** `apps/space_gateway.py:20-32 slots, 77-86 lifespan, 102-125 forward`；`tests/test_multihost.py:18-48 test_invalid_mapping, test_single_owner`；`docs/distributed-memory-write-plan.md:83`

### Q003 哪怕分片固定，如果 `M1` 在后端 PG 已提交但回包前 keep-alive 断链，`space_gateway.py` 为什么只敢重放带键的新建/编辑却拒绝重放 `forget` 和 `manual`？
**专业回答** `OwnerPool` 按分片配独立信号量（默认 80）和 4 秒保活的 LIFO 连接池，回包前可能抛断链或网络错误。`forward` 的 `replayable` 仅放行 `GET`，以及带非空 `idempotency_key` 的新建和编辑笔记，且只对同一分片重试 1 次，遇 `ReadTimeout` 直接回 503（网关单测已实测）。源码推断拒重放 `forget`/`manual` 是因为前者不持久化请求键，片段遗忘重放会因原文已脱敏而报 400；后者依赖 `expected_version` 乐观锁，首次成功后版本号已升，重放只会误返 409。
**白话** 只有后端登记了“提货码”的寄件单才敢在断网时重发一次，没提货码的删改重发只会把已成功的操作变成报错。
**依据** `apps/space_gateway.py:36-73 OwnerPool, 130-147 forward`；`tests/test_multihost.py:23-48 test_single_owner, 83-126 test_gateway_recovers_a_closed_read_connection_but_not_a_keyless_post, test_gateway_retries_same_owner_and_only_for_durable_request_keys`

### Q004 网关或客户端带同一 `idempotency_key` 并发重放 `M1` 时，为什么不复用 `apps/receiver.py` 的 Redis 幂等前置拦截，而全压进 PG 事务用两参咨询锁？
**专业回答** 对比源码，旧入口先查 Redis 幂等表（默认 600 秒过期），命中只返占位 `redis-completed` 且无 `task_id`，不校内容指纹，重启或过期即失效。而 `Pipeline.receive` 在单事务先拿 `pg_advisory_xact_lock(1, hashtext(:sid))`，再用一条 CTE 查旧收据并仅在未命中时递增 `write_counters.received`。这样 8 线程并发重放不会空耗序号，同键改正文靠 `checksum` 必返 409，且积压触顶限流时旧键重放仍可绕过限流（集成测试已实测）。薄弱点是漏传键时会生成随机 ID，失去去重能力。
**白话** Redis 记事本会过期还不核对包裹内容，不如进仓库先排单号队，对照提货码和指纹确认没收过再发新号。
**依据** `memory/distributed_write.py:292-350 Pipeline.receive`；`apps/receiver.py:44-63 receive`；`infrastructure/redis_idempotency.py:22-79 IdempotencyStore`；`tests/test_distributed_write.py:80-96 test_duplicate_and_window, 883-892 test_admission_limit_preserves_replay_and_contiguous_numbers`

### Q005 `receive` 拿接收锁 `(1, hashtext(:sid))` 避开提交锁 `hashtext('default:'||:sid)`，但编辑和遗忘既要分序号又要改 `notes` 失效旧卡，交错执行会不会死锁？
**专业回答** 不会，源码固定了严格无环锁序：编辑路径在 `receive` 先拿接收锁 `(1, hashtext(:sid))`，再经 `DeferredStore` 拿空间锁，最后锁 `notes FOR UPDATE`；遗忘路径在 `mutate` 显式先拿同一接收锁再进 `forget_note`；而 `commit` 和手改只从空间锁往下拿，绝不反向申请接收锁。例如 `M1` 进待确认后 4 线程带 `review_inbox_id` 并发重试，旧事件被置为 `superseded`，实测仅产生 1 条新收据，换键重发直接 409。薄弱点是 32 位 `hashtext` 存在跨空间碰撞，仅增加等待不破坏一致性。
**白话** 所有既要发号又要动货架的操作都强制“先刷门禁、再拿库房钥匙、最后锁货架”，顺序统一就不会互相卡死。
**依据** `memory/distributed_write.py:82-85 DeferredStore.transaction, 312-360 Pipeline.receive, 376-386 _invalidate_pending, 653 commit, 946-967 mutate`；`memory/pg_evidence_engine.py:452-475 edit_raw_note, 499-525 forget_note`；`tests/test_distributed_write.py:544-589 test_partial_forget_requeues_only_visible_revision, test_review_requeue_is_versioned_and_idempotent`

### Q006 接收事务 `_admit` 为什么只在 `seq > applied + WINDOW(8)` 时才加 `write_heads FOR NO KEY UPDATE`，不加这把行锁会出现什么卡死反例？
**专业回答** 源码推断这是防“漏唤醒永久等待”的精准边界锁。窗口内（`seq <= applied+8`）`_admit` 直接置 `extract` 并入队，不碰 `write_heads` 免阻塞提交。但设想 `applied=0` 且 `seq=9` 刚进接收读到旧值 0，若不锁行重读：提交者刚好完成 `seq=1`，把 `applied` 推到 1 并派发 `seq=1+8=9`，因第 9 条尚未插表而更新 0 行；接着 `_admit` 插下 `seq=9` 为 `waiting`，后续 `seq=2` 只派发第 10 条，第 9 条就此永久卡死。加行锁重读 `applied` 后两事务串行，集成测试已实测第 1 条提交后第 9 条自动进入抽取。
**白话** 好比候诊室只放 8 个人，第 9 号站门口登记前必须跟叫号台握一下手，免得叫号台刚喊完 9 号发现没人、他一秒后才坐下干等一辈子。
**依据** `memory/distributed_write.py:22 WINDOW, 43-50 dispatch_extract, 389-412 Pipeline._admit, 725-742 Pipeline.finish`；`tests/test_distributed_write.py:80-96 test_duplicate_and_window`

### Q007 `receive` 同事务写了 `tasks` 和 `outbox_events`，中继发 Redis 时为什么不能持行锁，批量 pipeline 部分失败又怎么收敛？
**专业回答** `_ENQUEUE_AND_PUBLISH` 用单条 CTE 把建任务和写 Outbox 绑成原子操作。中继 `relay_outbox_batch` 拆成两段短事务：`claim_outbox_batch` 用 `SKIP LOCKED` 抢占一批事件，写下 `publishing`、随机 `lease_token` 与 30 秒租约后立刻提交释锁，避免慢网络占住 PG 锁（实测发 Redis 期间 `NOWAIT` 可锁该行）。对多条无追踪的融合写事件，`publish_write_batch` 走非事务 pipeline 逐条收结果，成功项按 `(id, lease_token)` 批量标已发布，单条报错转 `retry`（退避上限 300 秒）或满 10 次进 `dead`，租约被抢项计为 `stale`（均已实测）。
**白话** 快递站先把包裹登记为“我来寄出、30 秒有效”就松开柜门，再去寄件；一车货里坏了一件只退那一件重试，不耽误同车其他包裹签收。
**依据** `repositories/postgres/dispatch.py:72-83 _ENQUEUE_AND_PUBLISH, 86-140 _enqueue_task_in_session`；`repositories/postgres/outbox.py:40-97 claim_outbox_batch, 111-164 _mark_published, mark_outbox_failed, 167-257 relay_outbox_batch`；`runtime/streams/client.py:123-129 publish_write_batch`；`tests/test_streams_outbox.py:597-666, 915-936`

### Q008 如果 `M1` 的 Outbox 已标 `published`，紧接着 Redis 宕机丢数据、消费组被删（`NOGROUP`）或被 `MAXLEN` 裁剪冲掉，怎么证明 `M1` 不会永久丢失？
**专业回答** 系统把 PG `tasks` 定为唯一持久真相源，Redis Streams 只是投递提示。`relay` 主循环每 2 秒调一次 `Pipeline.recover()`，不看旧 Outbox 而直接扫 PG `tasks`：凡 `queued` 超 60 秒或 `running` 且租约过期的任务，置 `republish_after = now()+60s` 并插入新 Outbox 重发；消费侧捕获 `NOGROUP` 后清缓存并用 `0-0` 重建消费组（死信重发与删组恢复均已实测）。源码推断的代价是：若消息刚入队就撞上 Redis 清空，须等满 60 秒阈值才触发补发，会带来约 1 分钟尾延迟抖动。
**白话** 广播喇叭（Redis）坏了或把喊话冲掉了不怕，前台每 2 秒核对总账本（PG），发现某单晾了 60 秒还没人接，就再写一张新广播单重喊。
**依据** `memory/distributed_write.py:1, 969-984 Pipeline.recover`；`apps/write_worker.py:172-193 relay`；`runtime/streams/client.py:72-89 ensure_group, 131-162 read, 196-226 reclaim`；`tests/test_distributed_write.py:197-225 test_terminal_failure_and_republish`；`tests/test_streams_outbox.py:715-730 test_parallel_write_can_resume_after_redis_group_loss`

### Q009 持续高流量下 `M1` 的消费进程宕机留在 PEL 里，`ParallelWorker` 怎么防它饿死，批量 `XACK` 失败又怎么保证既不丢提示也不重复执行？
**专业回答** 宿主 `StreamWorker` 先读新消息、仅空闲时才 `XAUTOCLAIM`，持续流量下会饿死烂尾单；`ParallelWorker.run_once` 反转顺序，每 10 秒错峰优先抢回空闲超 60 秒的 PEL 消息（已实测）。源码还处理了慢任务被误抢：若新进程认领失败且查到 PG 仍是 `running`，刻意不 `XACK` 以保留提示。对 1ms 合批 `XACK` 失败：因 PG 提交早于 `XACK`，`run_once` 先收齐已完成任务再抛异常触发单次退避，重投后 PG 认领拒绝并见 `completed` 直接补 `XACK`，业务零重跑（丢回包与真失败两路均已实测）。
**白话** 新订单不断涌来时，调度员仍每 10 秒先捞一把超时烂尾单；就算回执（XACK）发丢了重派一次，查总账已完工就直接消单，绝不返工。
**依据** `apps/write_worker.py:56-66 _ack_many, 88-106 ParallelWorker.run_once`；`runtime/streams/worker.py:177-189 StreamWorker.run_once, 293-310 StreamWorker._handle`；`tests/test_streams_outbox.py:688-712, 800-852`

### Q010 `ParallelWorker` 对 `write_embed` 开了 3ms 认领与提交合批，为什么严禁 `write_extract`/`write_commit` 合批，向量批里单条抛错会连累同批重算模型吗？
**专业回答** `ParallelWorker` 仅在 `write_embed` 且并发 > 1 时启用 3ms 合批，`commit_prepared_tasks` 更硬性拦截非向量任务合批并抛 `ValueError`。源码推断原因有二：抽取和提交涉及空间队首与记忆演化，合批会耦合跨空间失败域并放大同空间排队延迟；而向量推理已在事务外经 10ms `BatchVectors` 算完，提交批按 `(kind!='note', space_id, oid)` 排序锁行并逐条验租约即可。若某条回调报错致整批回滚，`_commit_prepared` 立即降级为逐条单事务 SQL 重试，绝不重调嵌入模型（集成测试已实测好任务成功且无重算）。
**白话** 建向量索引像打包盖章，可以每 3 毫秒凑一叠一起盖，万一夹了一张废纸整叠退回，也只把好纸单独再盖章，不用重新跑模型算向量。
**依据** `apps/write_worker.py:23-38 BatchVectors, 40-82 ParallelWorker`；`repositories/postgres/tasks.py:794-835 commit_prepared_tasks`；`tests/test_streams_outbox.py:854-913 test_group_claim_and_commit_fence_each_vector_independently, test_vector_cohort_failure_rolls_back_and_retries_sql_only`

### Q011 如果处理 `M1` 的 Worker 发生停顿、60 秒租约被别人抢走，醒来后正准备落库或在提交 SQL 执行途中租约才到期，怎么彻底拦住脑裂双写？
**专业回答** 围栏全靠数据库时钟与事务内双检。认领时 `claim_tasks` 以 PG 的 `clock_timestamp()` 判过期，同事务递增 `claim_version` 并换发新 `lease_token`；心跳线程每 20 秒走独立 `worker-heartbeat` 连接池（固定预算 `1+0`，防被业务池饿死）续租。落库经 `commit_prepared_tasks`：先锁 `tasks FOR UPDATE` 校验令牌、代次和未过期；业务回调就在同事务内执行，提交前再读 `clock_timestamp()`，若执行途中到期直接抛异常回滚整笔事务（集成测试已实测）。源码推断的边界是：围栏能防双写库，但防不住旧进程已发出的外部模型计费。
**白话** 交卷前监考老师要核对准考证号和表上时间，答题卡写完交上去那一刻还会再看一眼表，超时一秒整张卷子当场作废。
**依据** `repositories/postgres/tasks.py:117-222 claim_tasks, renew_task_lease, 794-835 commit_prepared_tasks`；`runtime/streams/worker.py:35, 316-360 renew_lease`；`core/settings.py:168-169 database_pool_budget`；`tests/test_distributed_write.py:99-134 test_out_of_order_and_fencing`

### Q012 双路抽取 `M1` 时若 A 路成功、B 路超时，你们怎么避免重试时重复调用 A 路模型，又怎么防止过期租约或过时修订的断点污染 `write_events`？
**专业回答** `Pipeline.handle` 调抽取器时传入历史断点 `e["candidates"]` 与回调 `save_partial`，仅在单路失败时把成功路结果写入 `write_events.candidates` 而不结单；接棒进程重试只补跑失败路（实测 A 路 1 次、B 路 2 次）。为防脏断点，`save_partial` 沿用与提交相同的锁序：事务内先 `FOR UPDATE` 验 `tasks` 的令牌与代次，再 `FOR SHARE` 验 `notes` 的修订号未变且未遗忘，更新时附加 `lease_expires_at > clock_timestamp()` 且不推水位（过期租约与改文场景均已实测）。源码推断薄弱点是：若两路都成功而仅提交 `ready` 时数据库抖动，不留断点，重试仍会重跑双路。
**白话** 两个组员分工填表，一组填完另一组掉线时，先把一组的草稿锁着准考证和原文版本号存起来；过期工号或原文改版后交来的草稿一律拒收。
**依据** `memory/distributed_write.py:451-457 Pipeline.handle, 517-548 Pipeline.save_partial`；`tests/test_distributed_write.py:416-461 test_dual_partial_retry_reclaims_only_failed_lane, test_dual_stale_checkpoints_and_results_discarded`

### Q013 积压 3,000 条旧向量任务又叠加 `M1` 终态死信时，`Pipeline.recover()` 凭什么既不让过期提交饿死，也不让死信把后面的 `M2` 永久卡死？
**专业回答** 防饿死靠分角色配额与专用索引：`RECOVERY_QUOTAS` 给提交、抽取、向量分别留 32/32/36 个补发名额，`0020` 迁移在 `tasks` 上建部分索引 `ix_write_rescue`，补发和到期重试都按角色独立拉取（实测 3,000 条旧向量积压下，过期提交第 1 轮即被救出）。防队首卡死靠第二事务：联查 `e.seq=h.applied+1` 且任务已 `dead_letter` 的记录（`SKIP LOCKED`），调 `finish(..., "failed")` 用 `COALESCE(first_gap, :seq)` 留存首个缺口并推进 `applied`，立刻唤醒 `M2`（已实测）。薄弱点是 `write_heads` 只记首个缺口号，多缺口需另查事件表。
**白话** 救急通道给提交、抽取、建向量分了三条专用车道，3000 辆向量货车堵不住提交救护车；真救不活的坏单会记个缺口标记后放行后车，不把整条路堵死。
**依据** `memory/distributed_write.py:23 RECOVERY_QUOTAS, 725-742 Pipeline.finish, 969-1000 Pipeline.recover`；`apps/write_worker.py:179-187 relay`；`alembic/versions/20261229_0020_source_recovery.py:16-18 ix_write_rescue`；`tests/test_distributed_write.py:197-225, 646-661`

### Q014 同空间里 `M2="刚才那个已经搞定了"` 比 `M1="明天必须提交季度周报"` 先抽完，状态机怎么保证 `M2` 绝不抢跑提交，又怎么避免给队首重复创建多个提交任务？
**专业回答** 顺序提交完全由 `write_heads` 行锁和 `wakeup_gen` 驱动，不靠 Redis 顺序。`M2` 先抽完进 `ready(s)` 时，先锁原文再锁 `write_heads`，见 `seq(2) != applied(0)+1`，只改状态为 `ready` 而不建提交任务（已实测）。等 `M1` 就绪时 `wake_head` 把 `seq=1` 改 `commit`、递增 `wakeup_gen`，并按唯一键 `write:commit:{inbox_id}` 仅发 1 条提交任务；`commit` 事务内复核水位与代次，`finish` 同事务推 `applied=1` 并立刻调 `wake_head` 接力唤醒 `M2`。开 `WRITE_INLINE_COMMIT=1` 时，仅队首无依赖独立批次可免中转，依赖句 `M2` 仍必过提交闸门（已实测）。
**白话** 2 号菜先炒好也只能在出菜口等着，1 号菜端上桌的同一瞬间账本翻页并给 2 号按一次铃，且每张号牌只能生成一张上菜单。
**依据** `memory/distributed_write.py:53-67 wake_head, 467-515 Pipeline.handle, _independent_batch, 649-660 Pipeline.commit, 725-742 Pipeline.finish`；`tests/test_distributed_write.py:99-134 test_out_of_order_and_fencing, 389-404 test_inline_independent_dual_preserves_the_commit_gate_for_references`

### Q015 `M2="那个改到周五，我住杭州"` 在提交阶段调用模型找完旧任务目标后，若进事务前用户刚好手改了该任务加锁或升了版本，系统会只把“我住杭州”先写进去吗？
**专业回答** 不会，提交坚持“事务外准备、事务内全量复核、整条原子落库或整条待确认”。`prepare_dual`/`resolve` 在锁外查旧卡并记下 `[id, version]`；进 `commit` 后先拿空间锁与手改互斥，再逐条核对全部候选：若目标卡版本已变，抛 `RetryLater(0.2s)` 走 `defer_task` 延迟重裁且不扣失败预算（已实测）；若重裁遇 `user_locked`、同句双候选撞同一目标或越权字段，立即中断跳过全部写入，整条标 `pending_review`（实测“我住杭州”也未落卡）。取舍是防拆半提交在重放时重复造卡，代价是同句独立事实须等人工澄清才成卡。
**白话** 一张混合清单只要其中一项目标卡被锁或对不上，整张单子直接退回“待确认”一项不落卡，免得写一半后用户再改又闹重单。
**依据** `memory/distributed_write.py:495-502 Pipeline.handle, 550-608 prepare_dual, 649-723 Pipeline.commit`；`repositories/postgres/tasks.py:705-746 defer_task`；`tests/test_distributed_write.py:365-387, 591-615`；`tests/test_streams_outbox.py:493-525`

### Q016 如果 `M1="我现在住在成都"` 的提交和向量都已算完，落库前一刻被改成了“上海”或被遗忘，迟到的旧任务会不会复活“成都”卡片或旧向量？
**专业回答** 不会，全文同步清旧，提交与向量各自在事务内复核版本。改文或遗忘时，`DeferredStore` 在写事务内先删除旧向量、同步刷新 `fts_tokens`，并为新版本入队携带 `(kind, oid, version, checksum, model)` 的异步向量任务。迟到的 `ready` 和 `commit` 都锁 `notes FOR SHARE` 核对 `revision` 与遗忘标记，失配即弃置并标 `superseded`；迟到的 `embed` 在 `persist` 事务内用 `FOR UPDATE` 重读源行，核对状态、版本号和摘要无误才写向量且绝不重写 FTS（两路迟到与无重写均已实测）。`resolve` 读前文也联查 `n.revision=e.revision`，防后续改文穿越。
**白话** 改稿或删稿当场先撕掉旧索引，迟交上来的旧稿卡片和旧向量在签字入库前都要重新核对版本号和指纹，对不上直接作废。
**依据** `memory/distributed_write.py:87-103 DeferredStore, 480-493 handle, 661-664 commit, 822-835 resolve, 899-944 vector_input, embed`；`tests/test_distributed_write.py:137-194, 463-482`

### Q017 刚写入拿到 `sequence_no=2` 后立刻带 `after_sequence=2` 查 `/api/ask` 或 `/api/tasks`，`barrier()` 到底等了什么、没等什么，超时或传错序号怎么处理？
**专业回答** `barrier(space_id, target)` 每 50ms 轮询一次 `pipeline.progress`，最多等 500ms：空间不存在或 `note_watermark < target` 直接回 409 `"Unknown sequence"`；`memory_watermark >= target` 放行并把水位挂到 `progress`；超 500ms 回 HTTP 202 `processing`，杜绝把“处理中”误答成“查无结果”（集成测试已实测）。关键边界是它只等 `write_heads.applied`（卡片与 FTS 全文就绪），绝不等异步向量；因此向量滞后时 `/api/ask` 靠全文兜底，`/api/ask/agent` 则再调 `coverage()` 探查待确认与未建向量标记。源码还显示 `/api/notes/by-date` 未接该屏障。
**白话** 读屏障最多替你等半秒，确认账本（记忆和全文）翻到你那页就放行，超半秒就明说“还在处理中”，但它不会傻等异步向量建完。
**依据** `apps/merged_eval_api.py:249-263 barrier, 459-573 profile, ask, list_tasks, notes_by_date`；`apps/qa_router.py:37-55 coverage, 83-99 process`；`memory/consistency.py:16-88 wait_for_memory_barrier`；`docs/distributed-write-validation.md:30`

### Q018 同步路由 `/api/ask` 在 `barrier()` 里最多睡 500ms 轮询 PG，高并发写后立查与存在死信缺口时会击穿哪些边界？
**专业回答** 源码推断有两处真实隐患。资源面上，`/api/ask`、`/api/tasks`、`/api/profile` 都是同步 `def` 路由，走 FastAPI 线程池，而 `get_engine("memory-api")` 未在 `database_pool_budget` 特配，回落到默认 `3+2` 共 5 条连接；写后立查风暴在 500ms 内反复轮询易打满连接池（相比之下 `/api/ask/agent` 做了独立的 `M9_INFLIGHT=4`、`M9_READ_WORKERS=2` 隔离）。语义面上，若 `seq=1` 死信、`seq=2` 提交后，带 `after_sequence=2` 查询会在 `progress` 透出 `has_memory_gap=True`；但默认 `after_sequence=0` 时 `barrier()` 直接返 `None`，响应不带缺口提示。当前 `read_conn()` 直连主库，尚无从库延迟。
**白话** 同步等屏障就像顾客站收银台前每 50 毫秒问一次好了没，人一多把 5 条收银通道占满；而且不带单号来查时，柜员默认不会提醒你前面丢过一单。
**依据** `apps/merged_eval_api.py:42-48, 249-263 barrier, 459-546`；`apps/qa_router.py:58-77, 108-127`；`core/settings.py:133-134, 155-183 database_pool_budget`；`memory/pg_evidence_store.py:338-341 read_conn`

### Q019 压测报告说 8 空间能到 292–426 条/秒，但单空间掉到 89–118 条/秒、100 空间倾斜负载要 14.65 秒才全部完成，这些实测数据的前提口径和真实瓶颈是什么？
**专业回答** 口径必须讲清：验证报告这组是单机 8 闭环客户端、真实 HTTP+PG+Redis 的短时实测，但跑的是**规则抽取与离线哈希向量**（非真实 LLM/GPU），配 2 个 API、2 个抽取、2 个提交进程。实测 8 空间 P99 为 29–57ms、全完成 2.20–3.19s；单空间 P99 升至 83–134ms；100 空间（1 热点占 80% 即 400 条）热点 P99 达 135.88ms（其余空间 28.12ms），全完成 14.65s。源码推断瓶颈在双串行：接收争抢同空间锁与计数行，提交端 `write_heads` 逐条接力且受 `WINDOW=8` 限流，400 条热点须串行跑 400 轮接力。多机分区、真实模型并发与 30 分钟稳态均未测。
**白话** 压测好比 8 个窗口一起办业务很快，但 80% 的人挤进同一个热点窗口时，门口排号和里头逐张盖章都必须单列队，整队排完就慢到了 14 秒多。
**依据** `docs/distributed-write-validation.md:40-51`；`memory/distributed_write.py:22 WINDOW, 312-323 Pipeline.receive, 649-742 Pipeline.commit, finish`；`docs/m6-memory-write-checks.md:36-40`

### Q020 如果要在评审会上直接推翻“融合版分布式写入已具备生产一致性”的结论，源码里最容易被击穿的 3 个硬缺口是什么，怎么证伪和补齐？
**专业回答** 源码推断有三个可立刻证伪的硬缺口。一是无生产鉴权与多租户隔离：`Pipeline` 写死 `default` 租户，API 除 `/api/ask/agent` 验 `M9_OWNER_TOKEN` 外其余读写均无认证限流，匿名调 `POST /api/notes` 即可写任意空间。二是无分片归属校验：`space_gateway` 静态加载槽位而后端不验 `X-Write-Slot`，起两台不同配置网关并发写同空间即双主分裂。三是默认读池仅 `3+2` 连接且 `after_sequence=0` 不回 `has_memory_gap`，造一条死信后不带序号查任务即隐匿缺口。改进设想：补齐租户鉴权、后端 `shard_epoch` 校验、独立读池与默认透出缺口字段。
**白话** 要打穿这套评测版只需三招：不带令牌随便写别人空间、用两套网关表制造分片双写、或者不带序号去查已出过死信的空间看它报不报警。
**依据** `memory/distributed_write.py:282-284 Pipeline.__init__`；`apps/space_gateway.py:77-125 lifespan, forward`；`apps/merged_eval_api.py:42-48, 249-263, 270-456`；`apps/qa_router.py:27-34 check_owner`；`core/settings.py:155-183 database_pool_budget`
