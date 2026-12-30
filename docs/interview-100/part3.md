# 融合版顶级项目深挖 · 第3卷：记忆整理、冲突更新与人物画像（Q041–Q060）

### Q041 同一空间里多个人物或同一人物带不同条件、周期的记录写入时，`_find_matching_memory_in_tx` 靠什么边界决定合卡还是新建，为什么 V3 抽取要关掉任务标题模糊匹配？

**专业回答** 写入合卡先按 `(space_id, memory_key, memory_type, status='active')` 精确查卡。以任务为例，离线抽取和 V2/V3 都把执行人、轮次、实例或周期编进 `canonical_key`；即便走标题兜底，`_find_matching_memory_in_tx` 也强制先核对 `assignee`、`instance`、`period` 与 `_extract_round_marker` 一致，再算字符二元 Dice 相似度 `>=0.55`，实测“我负责/小王负责压测报告”和“第一轮/第二轮回归”会保留 4 张独立卡。但源码里留了两个防误并补丁：一是旧偏好卡无条件时若新偏好带 `attitude` 且旧卡有 `conditions` 直接不合；二是 V3 锚定抽取把修改拆到了独立 `changes` 通道，因此 `Pipeline.commit` 显式传 `allow_title_match=False`，防止两个长得像的新待办被 Dice 误合并。薄弱点在于主体只靠字符串键，尚无全局实体表，跨别名记录写时无法归一。

**白话** 先对准钥匙编号，任务兜底还得先核对人、第几轮和时间段再比名字像不像，新版索性关掉模糊猜名字免得把两件新事揉成一件。

**依据** `memory/pg_evidence_engine.py:320-369` (`_find_matching_memory_in_tx`、`_extract_round_marker`、`_title_dice`)、`memory/distributed_write.py:693-695` (`Pipeline.commit`)、`tests/test_tracetodo_merged_pg.py:92-100` (`test_conflict_03_task_lifecycle_no_silent_reopen_and_dynamic_quadrants`)、`tests/test_distributed_write.py:626-652` (`test_scoped_identity_is_preserved_through_commit`)

### Q042 既然写入不建人物实体表，同空间出现“林冉也叫小笙”或两个“同学”重名时，读时怎么把同一人的散落记录拼起来又不串人？

**专业回答** 融合版选择“写时不改主体、读时动态解析”：`PostgresHybridRetriever._resolve_person` 只在当前 `space_id` 内查带 live 修订号且原文逐字包含别名线索词（`ALIAS_MARKERS`）的活跃语义卡，再由 `explicit_alias` 抽一跳映射。例如“林冉也叫小笙”生效时，查“小笙”能同时汇总“林冉住秦皇岛”和“小笙在北海工作”，并把别名出处放进 `identity_sources`；另一个空间的“周檬别名小笙”因 `space_id` 隔离完全不干扰。源码对同名碰撞采取宁缺毋滥：同空间新增“李双的外号是小笙”或“同学丁宇”与“同学方林”并存，导致 `len(claims[name]) != 1` 或多关系命中时，直接返回空集拒答；两跳别名链或环形别名也直接拒绝，避免误合。以上行为在真实 PG 回归中已验证，但一旦忘了那条别名笔记，两部分记录即刻解绑，且该解析依赖 `access_context is None`。

**白话** 写库时不强行给人物并户，查的时候才拿当前还有效的“谁又叫谁”作证，只要同空间有两个人撞名或拐两道弯就直接拒答不瞎猜。

**依据** `memory/pg_hybrid_retrieval.py:617-662` (`_resolve_person`)、`memory/grounded_answers.py:55-96` (`person_labels`、`person_name`、`explicit_alias`、`ALIAS_MARKERS`)、`tests/test_tracetodo_merged_pg.py:293-319` (`test_relationship_alias_requires_unique_live_person_across_the_space`)、`tests/test_tracetodo_merged_pg.py:368-420` (`test_explicit_alias_uses_live_provenance_rechecks_at_rerank_and_never_mutates_identity`)

### Q043 为什么直接查“小笙”能调出林冉的住址，而同一空间的 M9 画像工具却只查到小笙的工作地？

**专业回答** 两条路径都调用 profile。旧接口省略 access_context，检索器会根据当前有效、无歧义的别名证据展开主体。M9 的 ReadTools 则显式传入 OWNER。_resolve_person 只要看到非空权限上下文就直接返回字面主体，连本人也跳过了展开。普通搜索仍可能从原文命中相关内容，因此只能说别名扩展被跳过。修复时要分别测本人、共享访问、同名歧义和别名被遗忘，且要避免把无权限人物的存在泄露给其他人。

**白话** 两份资料能对上同一个人，但新工具带着权限信息进来，恰好跳过了认小名这一步。

**依据** `memory/qa_tools.py:19,133-136,205-209` ReadTools · `memory/pg_hybrid_retrieval.py:605-653,698-709` _resolve_person、profile · `apps/merged_eval_api.py:458-464` profile · 见 Q084 的实测。

### Q044 同一人物的矛盾事实乱序到达时，因果时间屏障怎么防旧事覆盖现状？如果两条矛盾记录的 `event_time` 完全相同，系统会怎么处理？

**专业回答** 在 `update_memory_in_tx` 中，对同一 `canonical_key` 的语义卡和自动偏好更新都有时间屏障：比如已有 2026-10 住上海，后补录 2022-05 住深圳，因 `inc_dt < cur_dt`，状态返回 `skipped_older_event`，当前 `value/title/summary/event_time` 保持上海，仅把“深圳”追加到 `previous_values`，同时仍自增版本号并把该补录笔记写入 `memory_versions` 与 `memory_sources`，实测 `test_conflict_06` 通过。但 `event_time` 完全相同时存在明显的双路径分歧（源码推断）：若两条矛盾落到同一张卡，`inc_dt < cur_dt` 为假，后者直接覆写前者且不报冲突，旧值沉入 `previous_values`；若落到不同卡（如“工作室代号轻风”与“河灯”不同 key），写库均保持 `active`，直到读时 `profile_assertions` 按 `(owner, slot)` 分组发现同一最大 `event_time` 有多值，才收进 `conflicts` 并让问答拒答（已实测）。后续要收口同时间戳单卡静默覆写，需在 `update_memory_in_tx` 为 `inc_dt == cur_dt` 且值不等增加冲突标记或转待复核。

**白话** 补记早年住处不会盖掉今天的新地址，但同一天记下两句打架的话时，落在两张卡上会报警拒答，落在同一张卡上却会被后一句悄悄盖掉。

**依据** `memory/pg_evidence_mutations.py:292-328` (`update_memory_in_tx`)、`memory/grounded_answers.py:442-472` (`profile_assertions`)、`tests/test_tracetodo_merged_pg.py:194-216` (`test_conflict_06_current_vs_history_and_causal_time_barrier`)、`tests/test_tracetodo_merged_pg.py:557-587` (`test_top_one_cannot_revive_a_competing_single_value_or_a_scoped_withdrawal`)

### Q045 偏好和事实不同，同一人可以“出差喜欢高铁、休息不喜欢高铁”并存，当他说“我不再喝酸梅汤”或“周末晨跑不再听电台”时，写时扩撤和读时压制怎么配合才不误杀？

**专业回答** 偏好按“主体+对象+条件”分卡，所以“出差喜欢高铁”和“休息不喜欢高铁”天然并存。遇到 `withdrawn=True` 时，`_independent_batch` 禁止内联直写，交给串行提交前的 `_expand_withdrawals`：按同空间、同主体查出带条件旧卡，经 `_withdraws_scope` 严格核对字面对象、修饰词和原文后，生成带 `[id, version]` 的连带撤回写回；实测撤回“酸梅汤”或“冰茶”不会波及同事，且忘掉撤回笔记可逐条件恢复。对未被写时合卡的局部撤回（如先记“日常晨跑听电台”，后记“周末晨跑不再听电台”），读时由 `profile_assertions` 结合 `_narrower_scope` 与 `_daypart_overlap` 压制宽域旧偏好。边界在于字面正则守卫无法识别近义改写（如“戒咖啡因”撤回“冰美式”），宁可保守不撤。

**白话** 带不同前提的喜好各记各的卡，说彻底戒了就按人精准连带划掉旧条件卡，只说周末戒了则读的时候压住宽泛旧喜好，既不连累同事也不乱猜近义词。

**依据** `memory/distributed_write.py:209-259,522-534,614-649` (`_withdraws_scope`、`_independent_batch`、`_expand_withdrawals`)、`memory/pg_evidence_mutations.py:329-335` (`update_memory_in_tx`)、`memory/grounded_answers.py:432-499` (`_daypart_overlap`、`profile_assertions`、`_narrower_scope`)、`tests/test_distributed_write.py:725-761` (`test_scoped_withdrawal_isolated_from_other_people_and_reversible`)

### Q046 当自动抽取撞上被 `user_locked` 锁定的卡，或混合消息里有一项不合法时，为什么单机引擎和分布式管线的处理语义截然不同？

**专业回答** 两条路径分别服务于不同隔离粒度。在单机同步引擎 `PostgresMergedMemoryEngine` 中，每条候选依次走 `update_memory_in_tx`：手动修改会校验 `expected_version`（SQL 条件带 `AND current_version = :ever`，失败抛 `VersionConflictError` 返回 HTTP 409）并默认置 `user_locked=True`；后续自动写入撞上锁卡时仅单条返回 `skipped_user_locked` 并保留用户锁态，同句其他候选仍可落库，实测见 `test_conflict_07`。但在分布式 `Pipeline.commit` 里，提交前会在空间锁下一次性预检整条消息的所有候选：只要遇到 `target` 版本变化就抛 `RetryLater(0.2s)` 触发重裁决，而一旦命中 `user_locked`、同卡多操作冲突（`conflicting_operations`）、找不到对应值的撤回（`unmatched_retraction`）或重复新卡（`duplicate_identity`），就立即中止循环，**整条消息一张卡都不写**并标为 `pending_review`（迁移 0021 新增 `review_reason`），同时推进 `write_heads.applied` 避免阻塞后续序号。取舍很明确：分布式把一条消息当成用户原子意图，防止“那个改到周五，我住杭州”被部分提交造成半残状态，实测见 `test_disallowed_change_blocks_entire_mixed_message`。

**白话** 单机模式遇到用户锁过的卡只跳过这一张，分布式模式则把整句话当成一个整体，只要里面有一项撞锁或越权就整句挂起等人工确认，绝不写一半。

**依据** `memory/pg_evidence_mutations.py:242-254,362-380` (`update_memory_in_tx`)、`memory/pg_evidence_engine.py:526-550` (`manual_update_memory`)、`memory/distributed_write.py:679-721` (`Pipeline.commit`)、`alembic/versions/20261229_0021_profile_review.py:11` (`review_reason`)、`tests/test_tracetodo_merged_pg.py:219-248` (`test_conflict_07_manual_cas_conflict_and_user_locked_protection`)、`tests/test_distributed_write.py:598-623` (`test_disallowed_change_blocks_entire_mixed_message`)

### Q047 后台抽取或异步向量编码耗时几秒时，如果用户中途修改或遗忘了原话，如何保证迟到任务不把旧内容写回复活，且并发加锁不会死锁？

**专业回答** 核心是“同事务行锁校验修订号 + 固定锁序”。写卡时，`commit_extracted_candidates` 和 `verify_evidences_in_tx` 都在 PG 事务内对引用 `notes` 行加 `FOR SHARE`，核对 `is_forgotten` 与 `revision`；只要抽取中途原话被编辑递增版本，迟到提交立抛 `StaleSourceRevisionError` 作废（已实测）。异步向量 `Pipeline.embed` 更严：落库前对 `notes`/`memories` 加 `FOR UPDATE`，同时比对 `revision/version` 和内容 `sha256` 校验和，过期直接丢弃（已实测）。为防死锁，分布式链路固定锁序为“入队锁 `(1, sid)` → 空间锁 `default:sid` → `write_heads`/`tasks` → `notes`”，如 `save_partial` 专门对齐 `tasks → notes` 顺序。边界是单机与分布式锁键不同，因此 `Pipeline.receive` 强制限定 `source='distributed'` 隔离空间，禁止混写。

**白话** 迟到的抽取和向量任务在写库前都会锁住原话行核对版本号和指纹，对不上就当场作废，同时规定所有事务按同一顺序拿锁避免互相卡死。

**依据** `memory/pg_evidence_store.py:331-339,462-486` (`transaction`、`verify_evidences_in_tx`)、`memory/pg_evidence_engine.py:271-318` (`commit_extracted_candidates`)、`memory/distributed_write.py:293,548-567,651-664,899-943,948-950` (`receive`、`save_partial`、`commit`、`vector_input`、`embed`、`mutate`)、`tests/test_tracetodo_merged_pg.py:170-191` (`test_conflict_05_late_extraction_blocked_inside_pg_transaction`)、`tests/test_distributed_write.py:157-182` (`test_late_edit_and_vector`)

### Q048 为什么系统要同时维护 `memory_sources`、`memory_versions.evidences_json` 和 `memory_version_sources` 三处来源记录？`memory_sources` 的联合主键会不会丢失同笔记多片段证据？

**专业回答** 三处各司其职：`memory_sources` 保存卡片“当前态”与源笔记的关系并加了 `ix_memory_sources_note_id`（迁移 0018），用于编辑/遗忘时的快速正反向定位；`memory_versions.evidences_json` 保存每个历史版本的完整修订号与逐字 `quote` 快照（迁移 0018）；`memory_version_sources`（迁移 0011）加 `ix_version_sources_note`（迁移 0020）则是把 JSONB 里的 `note_id` 规范化展开成关系索引，避免遗忘时全表扫描 `memory_versions` 的 JSONB。但源码暴露出一个明确的主键收敛边界（源码推断）：`MemorySource` 主键是 `(memory_id, note_id, relation)`，而 `_merge_evidences` 在内存按 `(note_id, note_revision)` 去重合并，随后 `_write_version_and_sources_in_tx` 先全删 `memory_sources` 再 `ON CONFLICT(memory_id, note_id, relation) DO UPDATE`。这意味着如果同一条笔记里有两句不同 `quote` 都支撑同一张卡，或同一笔记先后两个版本都留在 `merged_evs` 里，`memory_versions.evidences_json` 会存两条，但 `memory_sources` 只能保留最后写入的那一条 `quote` 与 `note_revision`。`docs/m8-extraction-research.md:101` 已指出这一现状并提出未来改为位置数组的改进设想，但当前表结构尚未落地。

**白话** 三张表分别管当前引用、历史文字快照和快速反查索引，但当前引用表按“卡片+笔记”只允许留一行，同一条笔记里若有多段话支撑同一张卡，后面一段会把前面一段的引文盖掉。

**依据** `infrastructure/schema.py:444-477` (`MemorySource`、`MemoryVersion`、`MemoryVersionSource`)、`alembic/versions/20260806_0011_memory_version_sources.py:15-26`、`alembic/versions/20261228_0018_tracetodo_memory_merge.py:46-63`、`alembic/versions/20261229_0020_source_recovery.py:11-14`、`memory/pg_evidence_mutations.py:34-109` (`_write_version_and_sources_in_tx`、`_merge_evidences`)、`docs/m8-extraction-research.md:101`

### Q049 遗忘级联和 M9 的 `get_related_notes` 都查询了 `memory_relations` 表，但融合版写入链路真的往里写关系边了吗？如果存在环或空表怎么办？

**专业回答** 源码检查可以直接戳破这个断层：融合版读侧和清理侧都接了 `memory_relations`，但**融合版写侧根本没写这张表**。具体看，`cascade_invalidate_note_in_tx` 用 `WITH RECURSIVE affected` 沿 `relation='derived_from'` 级联作废派生卡，且刻意用 `UNION`（而非 `UNION ALL`）自动去重从而在图有环时保证终止；`ReadTools.related` 也查了 `memory_sources` 种子卡及其 `memory_relations` 双向邻接卡（上限 32 张卡、返回最多 10 条其他笔记）。然而追踪写入代码发现：`offline_extractor.py` 虽然通过 `extract_wikilink_relations` 抽出了 `ExtractedRelation` 挂在 `cand.relations` 上，但 `pg_evidence_engine.py` 的 `_apply_candidate_in_tx` 和 `pg_evidence_mutations.py` 的建卡/改卡函数压根没有消费 `cand.relations`，全库只有旧随心记 `memory/repository.py:2362` 写过 `derived_from`。现有实测 `test_m9_agent.py:165-177` 测 `get_related_notes` 实际只走通了“同一张卡绑定两条 `memory_sources`”的同卡关联，未覆盖 `memory_relations` 跨卡边。结论是：该能力属于历史兼容与防环预留，若未来开放跨卡摘要或 `[[wikilink]]` 落库，必须补齐写入事务及对应的 PG 环路级联单测。

**白话** 遗忘和查关联的工具都提前接好了防死循环的图关系查询，但新版写入流程其实没往关系表里插数据，目前查关联全靠“多条笔记挂在同一张卡上”。

**依据** `memory/pg_evidence_mutations.py:527-538` (`cascade_invalidate_note_in_tx`)、`memory/qa_tools.py:216-237` (`ReadTools.related`)、`memory/offline_extractor.py:20-35,88-107` (`ExtractedRelation`、`extract_wikilink_relations`)、`memory/pg_evidence_engine.py:371-422` (`_apply_candidate_in_tx`)、`memory/repository.py:2362`、`tests/test_m9_agent.py:165-182` (`test_pg_all_eight_tools`)

### Q050 一句话里同时有居住地和咖啡偏好，局部遗忘其中一段时，`cascade_invalidate_note_in_tx` 为什么宁可用 `original.count(ev.quote) == remaining.count(ev.quote) > 0` 死规则也不让模型判断是否还受支持，它的假阴性和假阳性边界分别在哪？

**专业回答** `forget_note` 先把可见文本中的 `span` 替换为 `[REDACTED]` 并升修订号，随后 `cascade_invalidate_note_in_tx` 拒绝靠摘要相似度或模型推理“猜”同句记忆是否成立，而是硬性要求该卡引用的每条 `ev.quote` 满足原文与脱敏后出现次数完全相等且大于 0，才升级 `note_revision` 保活。例如“我住在上海。平时喜欢喝拿铁咖啡。”删“上海”后，拿铁引文次数保持 `1==1` 保留，上海卡被删（已实测）。这套确定性守卫有两类失效边界（源码推断）：假阴性（误杀）如“我住上海，爱喝上海牌咖啡”，全局替换“上海”会连坐删掉咖啡卡；假阳性（漏杀）如“我不是喜欢喝拿铁”若引文漏截了“不是”，删掉“不是”后引文计数仍是 `1==1`，卡被错留且语义反转。改进设想是抽取落盘字符起止偏移，只要遗忘跨度与所在分句相交就强制重抽。

**白话** 局部擦除只认原话引文是不是完好无损且次数没少，宁可多删也不瞎猜语义，但如果删掉的词碰巧也在另一半句子里出现就会连坐误杀，而如果引文漏截了前面的“不是”，删掉否定词反而会留下反话。

**依据** `memory/pg_evidence_engine.py:478-524` (`forget_note`)、`memory/pg_evidence_mutations.py:468-516` (`cascade_invalidate_note_in_tx`)、`tests/test_tracetodo_merged_pg.py:251-265` (`test_partial_forget_purges_target_while_preserving_sibling_memory`)、`tests/test_distributed_write.py:514-538` (`test_erasure_follows_evidence_through_history_and_overview`)

### Q051 多版本卡片的旧源笔记被遗忘时，`_restore_snapshot` 怎么区分“删最新笔记要回滚旧版”和“删最老笔记却要保活独立新主张”？迁移 0020 新增 `source_payload_json` 的代价是什么？

**专业回答** 核心在于区分“整版依赖全证据”和“单条独立主张可自足”。例如用户先记“我住在珠海”（v1），后记“我现在搬到苏州了”（v2）。若遗忘 v2，`_restore_snapshot` 的第一个 CTE 分支从 `memory_versions` 找到 `version < 当前版本` 且 `evidences_json` 全部仍 live 的最高版本 v1，把卡回滚到“珠海”并写成 v3（实测见 `test_forget_rolls_back_to_supported_version`）。但若遗忘的是更老的 v1，v2 的 `evidences_json` 同时含 `[v1, v2]`，整版回滚会失败；因此迁移 0020 给 `memory_versions` 加了 `source_payload_json`，`update_memory_in_tx` 仅在候选属于独立语义或带 `attitude` 的条件偏好时写入该字段，而绝不为“改期”这类增量任务写入。于是删掉 v1 时，第二个 `UNION ALL` 分支用 `source_payload_json` 搭配 `evidences_json->-1`（仅 v2）保活“苏州”并清除“珠海”（实测见 `test_removing_old_source_keeps_new_independent_assertion`）；反之删掉任务原笔记时因改期没有 `source_payload_json`，任务会保守失效而非留下无主改期。代价是 `docs/m6-memory-write-checks.md:27` 明确承认的：0020 未回填旧历史版本，升级前的老卡删掉首源会保守失效；且恢复快照时会清空 `tags` 与 `field_sources`。

**白话** 删掉最新那条记录就把卡片退回上一个证据完好的老版本，删掉最早那条则只保活像“已搬到苏州”这种能独立站得住的新句子，至于升级前的老数据宁可整卡作废也不冒险保留。

**依据** `memory/pg_evidence_mutations.py:397-465` (`update_memory_in_tx`、`_restore_snapshot`)、`alembic/versions/20261229_0020_source_recovery.py:11` (`source_payload_json`)、`docs/m6-memory-write-checks.md:27`、`tests/test_distributed_write.py:549-562,671-681,718-722` (`test_forget_rolls_back_to_supported_version`、`test_removing_old_source_keeps_new_independent_assertion`、`test_v3_anchored_change_and_receipts_with_same_window`)

### Q052 如果笔记还在异步抽取或待复核队列里就发生局部遗忘，怎么避免旧抽取写脏或后半句丢失？彻底遗忘后数据库里真的一点痕迹都不剩吗？

**专业回答** 分布式 `Pipeline.mutate("forget")` 把在途局部遗忘做成单事务闭环：先拿入队锁调用 `forget_note` 遮盖片段、升 `revision` 并撤销旧卡，再由 `_invalidate_pending` 清空旧 `candidates`、把 `pending_review` 置 `superseded`；若原版本还在 `waiting/extract/ready/commit/pending_review/failed` 且去遮罩后仍有剩余正文，就在同事务里直接分配新 `seq` 插队重抽（绕过 `WRITE_BACKLOG_LIMIT`），旧序号轮到提交时自动因修订过期作废（已实测）。彻底遗忘时，库内会物理删掉 `note_embeddings`、`memory_vectors`、`memory_sources`、`memory_versions`，并把 `notes`/`memories` 正文与载荷覆写为 `[FORGOTTEN]`（实测整行 `::text` 查无残留），且 `inbox_messages.text` 原本存空串、`_TRACE_LOG` 不落原文。边界在于文档明确未清理 PG 历史备份、WAL 和外部模型日志，单机 `memory_ingest_jobs.error_message` 也未被清扫。

**白话** 刚进队还没处理完就被局部擦除时，系统会在同一个事务里作废旧任务并把剩下的半句话插队重抽；彻底遗忘会清掉库里原文、版本和向量，但数据库历史备份和已经发给外部大模型的日志管不到。

**依据** `memory/distributed_write.py:362-363,945-965` (`Pipeline._admit`、`Pipeline.mutate`)、`memory/pg_evidence_engine.py:495-524` (`forget_note`)、`memory/pg_evidence_mutations.py:517-550` (`cascade_invalidate_note_in_tx`)、`apps/merged_eval_api.py:62-66` (`_record_trace`)、`docs/m6-memory-write-checks.md:27`、`tests/test_distributed_write.py:514-547,565-583` (`test_erasure_follows_evidence_through_history_and_overview`、`test_full_forget_after_edit_clears_superseded_history`、`test_partial_forget_requeues_only_visible_revision`)

### Q053 同一张居住地卡片经历 2022 杭州、2024 成都、2025 上海三个版本，问“我现在住哪”和“我最早住哪”时，`current_view` 与 `_timeline` 怎么把当前态和历史态的证据彻底隔开？

**专业回答** 存储层一张卡的 `memory_sources` 会累积多条笔记、`payload` 也留着 `previous_values`，如果不做视图裁剪，当前态问答很容易把旧笔记顺带引用出去或被旧地名误导。因此在 `query_mode == "current"` 和画像读取时，`grounded_answers.current_view` 会做三件事：剥离 `previous_values`；按 `scope["current_source_note_id"]`（语义/偏好卡）或 `scope["field_sources"].values()`（任务卡）把 `evidences` 裁成仅剩支撑现状的来源；并对固定属性重渲染摘要避免过渡句里夹带旧地名。只有 `detect_query_mode` 识别出历史线索词或年份进入 `history` 模式时，才额外调用 `_history_for` 拉取 `memory_versions`（SQL 侧用 `NOT EXISTS` 过滤掉含已遗忘或跨空间来源的版本，Python 侧再逐条核对 `note_revision` 和 `quote in visible_content()`）。更细的坑在于乱序补录：2022 杭州作为 `Historical backfill` 落库时，该版本快照的 `content` 仍记着现状“上海”，所以 `_timeline` 专门识别 `change_reason.startswith("Historical backfill")`，改取 `source_time` 和该条到达笔记的 `quote`，从而保证时间线正确排成“杭州→成都→上海”且三问各自只引对应单条笔记（实测见 `test_answer_profile_history_backfill_uses_current_live_sources`）。

**白话** 问现状时先把卡片上的旧值和老出处全遮掉只留当前那条证据，问历史时才翻版本库，遇到倒序补记的旧事还专门改读那条原话的时间和句子，避免把现状重复当成过去。

**依据** `memory/grounded_answers.py:394-411,561-592` (`current_view`、`_timeline`)、`memory/pg_hybrid_retrieval.py:727-768,986-987,1013-1024` (`_history_for`、`retrieve_grounded_context`)、`tests/test_tracetodo_merged_pg.py:269-290` (`test_answer_profile_history_backfill_uses_current_live_sources`)

### Q054 历史版本都通过了 ReadTools.validate，为什么 v2 的住址已经变成上海，引用仍可能指向成都？

**专业回答** 在隔离 PostgreSQL 中依次写入“我住在成都”和“我现在搬到上海了”。v1 的证据只有成都，v2 累积了成都和上海两条证据。当前画像正确返回上海，但 ReadTools.history 校验了整个列表后，只用 refs[0] 构造返回片段，导致 v2 的摘要是上海，原文却是成都，validate 仍通过。这个反例只需要两版，不能推断每张卡都会错。修复应优先按版本来源匹配具体证据，无法唯一定位时展示多条或明确存疑，再回归检查遗忘、回填和同一笔记多次修订。

**白话** 旧原话是真的，但它证明的是上次的住址。只查原话还在不在，发现不了引用配错版本。

**依据** `memory/qa_tools.py:242-265,334-376` history、validate · `memory/pg_evidence_mutations.py:45-46,105-110,255` _merge_evidences · `tests/test_m9_agent.py:155-162,168-189` pg · `docs/interview-100/README.md` 隔离库复现。

### Q055 大模型思考回答要耗时几秒，期间如果有人改了原话、触发遗忘或新写入一条冲突卡，M9 的 `ReadTools.validate()` 用 `REPEATABLE READ` 能全部拦住吗？

**专业回答** 能拦住“已暴露对象的变更”，拦不住部分路径的“新插入幻读”。`ReadTools.validate()` 在单个 `REPEATABLE READ, READ ONLY` 事务快照内，把所有送模 `pieces`（含不可引用的低分线索 `H`）逐一核对：`notes` 的修订号、可见内容、未遗忘与 `sensitivity='normal'`，`memories` 的活跃态、ACL 和 `current_version`，以及历史版本是否仍活跃；任一项漂移就抛 `StaleEvidence` 返回 HTTP 409（已实测）。`run_agent` 末轮还会重跑结构化工具（如 `get_profile`、`query_tasks`）比对 `latest != extra`，捕获集合增删。但源码推断的盲区是：`run_agent` 跳过了 `search`、`read_source` 和首轮直答；若思考中途同空间新写入一张同槽位冲突卡或第二条同名别名卡，而原卡版本未动，`validate()` 只查旧 ID 会漏放。改进设想是将空间写水位 `write_heads.applied` 纳入校验，有推进时触发槽位重检。

**白话** 回答前系统会开一个只读快照把模型看过的笔记和卡片逐个查一遍，改过、删过或变敏感都会拦截报 409；但如果不走结构化工具，思考中途新冒出来一张打架的新卡，只查老编号还是会被漏过去。

**依据** `memory/qa_tools.py:318-357` (`ReadTools.validate`)、`agent/memory_qa.py:240-248` (`run_agent`)、`memory/pg_hybrid_retrieval.py:976-995,1084-1085` (`retrieve_grounded_context`)、`docs/m9-qa-agent.md:107`、`tests/test_m9_agent.py:185-194,251-267,306-312` (`test_pg_stale_and_scope`、`test_pg_inflight_forget_rejected`、`test_pg_card_change_detected`)

### Q056 仓库里同时有老版 `semantic_profile_projections` 缓存投影表和融合版读时现算的 `retriever.profile()`，为什么要推翻画像缓存？读时计算会在什么规模撞墙？

**专业回答** 放弃缓存是为了根治编辑和遗忘后的脏读与幻觉。老随心记迁移 0013 建了 `semantic_profile_projections`，按 `(space_id, facet)` 异步调 LLM 生成摘要再叠加 delta；但它主键不含人物主体（难隔离第三人），LLM 自由文本无法逐字校验来源修订号，且防抖窗口内易吐出已遗忘内容。融合版迁移 0021 改为只建局部索引 `ix_memory_live_subject`，让 `retriever.profile()` 现查活跃卡并跑 `profile_assertions`，实现零缓存失效、零模型开销、改删即刻一致。源码推断的瓶颈在于：`_profile_cards` 查询不带 `LIMIT`，单人物一旦攒下数千条未归并的 `statement` 散卡，全量拉库再批量 join `memory_sources` 和 Python 内存分组会拖慢尾延迟，且别名解析跨多条短读连接。可用单人灌入 5,000 条散卡测 `/api/profile` P95 证伪，后续可按单值槽位与开放陈述分页拆查。

**白话** 提前算好的画像缓存一遇到改原话或删记忆就容易吐出过期脏话，新版干脆借局部索引每次现算保证绝对同步，代价是单个人物攒到几千条零散记录时内存汇总会变慢。

**依据** `alembic/versions/20260815_0013_semantic_profile_projections.py:16-35`、`memory/semantic_profile_projection.py:133-196,219-284` (`refresh_semantic_profile_projection`、`semantic_profile_lines`)、`alembic/versions/20261229_0021_profile_review.py:12-13` (`ix_memory_live_subject`)、`memory/pg_hybrid_retrieval.py:684-710` (`_profile_cards`、`profile`)、`memory/grounded_answers.py:442-490` (`profile_assertions`)

### Q057 当问答入口只召回 `top_k=1` 时，被挤出前 1 名的同槽位冲突卡或更晚的局部撤回卡会不会让旧值“诈尸”？为什么槽位直查要硬编码卡死在 `abstain_rerank_threshold <= 0.28`？

**专业回答** 系统用“同槽位旁路复核 `_profile_peers`”防旧值诈尸。举个真实回归用例：同日写入“工作室代号是轻风”和“河灯”两张卡，或先写“日常晨跑听电台”、两天后写“周末晨跑不再听电台”，即使 Cross-Encoder 故意给旧卡打 `0.99`、新卡打 `0.01` 且 `top_k=1`，阶段 4 仍会调用 `_profile_peers` 按同主体和槽位拉回库里其他活跃竞争卡，交给 `compose_answer` 跑 `profile_assertions([*by_id.values(), *profile_peers])`。最关键的纪律在 `grounded_answers.py:1025`：算完立刻过滤回 `c.memory_id in by_id`，也就是说竞争卡**只能否决过时或冲突的 Top-1，绝不能绕过 `top_k` 偷偷塞出未召回的新文本**，从而安全拒答（实测见 `test_top_one_cannot_revive_a_competing_single_value_or_a_scoped_withdrawal`）。而阶段 3 前的 `direct` 槽位直查与 `replacement_ids` 保送机制，在 `pg_hybrid_retrieval.py:880,895` 特意加了 `self.abstain_rerank_threshold <= 0.28` 门控：默认阈值 `0.28` 下允许结构化槽位把低分正确卡从重排里捞回来，但一旦调用方把拒答门槛调严（例如测试里设为 `0.9`），必须尊重更严的语义门槛，不再开直查后门，实测见 `test_direct_profile_slot_recovers_low_score_but_respects_custom_threshold`。

**白话** 就算只取第一名且排序模型偏爱旧答案，系统也会去库里把同一个人同一项的竞争记录和撤回记录顺手拉出来做一票否决；但如果业务方特意调高了严格门槛，直查捷径就会自动让位。

**依据** `memory/pg_hybrid_retrieval.py:664-682,880-906,982-985` (`_profile_peers`、`retrieve_grounded_context`)、`memory/grounded_answers.py:1022-1025` (`compose_answer`)、`tests/test_tracetodo_merged_pg.py:456-480,557-587` (`test_direct_profile_slot_recovers_low_score_but_respects_custom_threshold`、`test_top_one_cannot_revive_a_competing_single_value_or_a_scoped_withdrawal`)

### Q058 为什么 `/api/ask` 的自由文本兜底查询 `free_ids` 连“曾经挂过一张已撤回卡”的笔记都要封杀，而 M9 的 `aggregate_events` 却反过来把未成卡原话放进 `additional_mentions`？

**专业回答** 两者分别对应“规则直接定论”和“提示模型存在未核实线索”。`/api/ask` 的 `free_ids` 用 `NOT EXISTS` 同时排除了未完成 `write_events`、未完成 `memory_ingest_jobs` 以及任何在 `memory_sources` 或 `memory_version_sources` 挂过卡的笔记：哪怕卡片已撤回（`retracted=True`）或无权限，原话也不得借自由文本兜底复活（已实测）。相反，M9 `ReadTools.events` 若完全隐藏未成卡原话，模型查“小王徒步几次”会误答 0 次；因此它把已去重经历卡计入 `distinct_records`，未覆盖的原话单列为 `additional_mentions` 并标注“需核实说话人与事件”，绝不累加结构化计数（已实测）。但 M9 回放实测暴露了真实短板：LoCoMo `#40` 中模型看到额外原话线索后仍外推成“至少两次”。说明文字警示挡不住大模型过度计数，后续需在服务端校验计数主张与 `distinct_records` 对齐。

**白话** 规则直答必须防止被撤回或没权限的卡片靠原文复活，所以宁可封死；而 Agent 数事件次数时把没成卡的原话单独标成“待核实提及”提醒别漏看，只是目前大模型有时还是会忍不住把提及算成次数。

**依据** `memory/pg_hybrid_retrieval.py:1091-1109` (`retrieve_grounded_context`)、`memory/qa_tools.py:264-316` (`ReadTools.events`)、`docs/m9-qa-agent.md:71`、`docs/reports/m9-agent/README.md:41-42`、`tests/test_tracetodo_merged_pg.py:527-554` (`test_unstructured_citation_needs_a_completed_visible_revision_without_links`)、`tests/test_m9_agent.py:298-304` (`test_event_mentions_do_not_increment_structured_count`)

### Q059 任务记忆为什么坚持 `task_status` 二元态加 `close_reason` 而不是直接用四个枚举状态？普通更新禁止静默重开，以及 `scope["field_sources"]` 细到字段级溯源有什么盲区？

**专业回答** 压成 `task_status (todo/done) + close_reason ("", completed, cancelled, dropped)` 是为兼容随心记二元任务表与 TraceTodo 业务语义：底层只需区分“待办/已闭环”，`query_tasks` 和 M9 `Tasks` 再按 `close_reason` 细切已完成、已取消和已关闭，实测取消任务绝不会混入待办或已完成列表。状态守卫在 `update_memory_in_tx`：唯有显式 `reopen_task` 能把 `done` 改回 `todo`，普通 `update` 带 `task_status="todo"` 会被剥离，防复述静默复活旧任务（已实测）。因任务常跨越“建卡→改期→取消”多条笔记，`scope["field_sources"]` 按字段记录最新来源 `note_id`，供 `current_view` 裁证据和 `statement` 挂取消上下文。但源码有两个盲区（源码推断）：一是仅跟踪 `title/task_status/due_at/description/blockers/location/related_items` 7 个字段，改象限或进度备注不入表；二是 `_restore_snapshot` 回滚会直接 `pop("field_sources")`，回滚后退回保留全量累积来源。

**白话** 任务底层只分“没做完”和“已结束”，靠结束原因细分完成还是取消，普通补充绝不许悄悄重启已完成任务；字段级出处表能把改期和取消各自对齐到对应原话，但漏记了象限等几个字段且回滚时会整表清空。

**依据** `memory/task_quadrants.py:13-14,104-116` (`TASK_STATUSES`、`TASK_CLOSE_REASONS`、`normalize_task_payload`)、`memory/pg_evidence_mutations.py:146-147,267-291,347-354,446` (`create_memory_in_tx`、`update_memory_in_tx`、`_restore_snapshot`)、`memory/grounded_answers.py:400-401,514-519` (`current_view`、`statement`)、`memory/qa_tools.py:194-207` (`ReadTools.execute`)、`tests/test_tracetodo_merged_pg.py:102-119,590-596` (`test_conflict_03_task_lifecycle_no_silent_reopen_and_dynamic_quadrants`、`test_empty_todo_list_does_not_cite_a_closed_task`)

### Q060 任务的四象限动态升级靠 `project_live_task_payload` 在读时按 `as_of` 实时计算，但 `user_locked=True` 时为何既保留动态 `effective_urgency` 又丢掉了 `deadline_bonus` 和 `blocker_penalty`？全量拉进 Python 投影在什么规模下会撑爆？

**专业回答** 读时按 `as_of` 动态升级象限避免了定时刷库写放大：`compute_effective_urgency_and_quadrant` 在距截止 `<=168h/48h/24h/0h` 时拉高 `effective_urgency` 并叠加 `2.5/6.0/10.0/15.0` 的 `deadline_bonus`，有阻塞扣 `3.0`，实测距截止 20 小时 Q2 任务自动升 Q1。但 `project_live_task_payload` 在 `user_locked=True` 分支存在计分分歧（源码推断）：它锁住象限、保留动态 `eff_urg`，却把 `priority_score` 重算成 `base + imp*5 + eff_urg*4`，**漏掉了 `deadline_bonus` 和 `blocker_penalty`**，导致超期锁 Q1 的任务排序反可能输给未锁普通临期 Q1。另有两个扩展边界：M9 `ReadTools.execute(Tasks)` 未透传 `as_of`（历史评测回放无法对齐参考时间）；`query_tasks` SQL 不下推 `close_reason`、`quadrant` 和 `LIMIT`，全量拉回 Python 投影排序再切片。单空间灌入万级历史任务即可证伪，改进设想是把 `close_reason` 提列索引、统一锁卡计分公式并透传参考时间。

**白话** 任务紧迫度不在数据库里定时刷，而是每次查询按当下时间现算；但代码在“用户手动锁象限”的分支里漏算了临期加分和阻塞扣分，而且查询时把所有任务全拉进内存排完序才分页，任务攒多后肯定变慢。

**依据** `memory/task_quadrants.py:50-101,148-188` (`compute_effective_urgency_and_quadrant`、`project_live_task_payload`)、`memory/pg_hybrid_retrieval.py:546-592` (`query_tasks`)、`memory/qa_tools.py:194-207` (`ReadTools.execute`)、`tests/test_tracetodo_merged_pg.py:121-146` (`test_conflict_03_task_lifecycle_no_silent_reopen_and_dynamic_quadrants`)
