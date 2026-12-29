# 随心记与有迹（TraceTodo）记忆模块代码整理与冲突核实表

> 工作树：`feat/tracetodo-memory-eval`（基线 `b783f05`），只读参考：`local-reference/TraceTodo`（`f7fc6e8` + 7 处工作区变更快照）。
> 本文记录合并前的代码整理清单、两边架构对比、01–07 项冲突核实（区分早期设计与实际行为）以及工程取舍。

---

## 1. 基线测试记录

- **随心记基线**（`PYTHONPATH=. ../server/.venv/bin/pytest -q --tb=short`）：
  - **855 passed, 38 skipped**（耗时 21.50s，38 skipped 为需外部 PostgreSQL/Redis 环境的用例）。
- **有迹快照基线**（`PYTHONPATH=local-reference/TraceTodo/src ../server/.venv/bin/python -m unittest discover -s local-reference/TraceTodo/tests -q`）：
  - **80 passed, 2 errors**（2 处 error 均因只读快照未包含前端 `apple-app/*.swift` 文件，非记忆引擎问题）。

---

## 2. 两边入口、数据模型、存储与依赖对比

| 维度 | 随心记（宿主 `suixinji`） | 有迹（参考 `local-reference/TraceTodo`） | 合并方案与去重决策 |
| --- | --- | --- | --- |
| **写入入口** | `core/worker.py:process_record` → `memory/service.py:process_note_memory` → `memory/consolidator.py` / `task_cards.py` / `preference_cards.py` / `fact_memory.py` | `services/ingest_service.py` → `services/ingest_queue.py` → `services/change_service.py` | 以随心记 PostgreSQL + pgvector 为宿主单库，新增 `memory/pg_evidence_engine.py:PostgresMergedMemoryEngine` + `memory/pg_evidence_mutations.py`，零双写。 |
| **检索与问答入口** | `memory/service.py:memory_search / task_status_search`、`memory/repository.py`、`agent/query_pipeline.py` | `services/retrieval_service.py`、`storage/hybrid_search.py`、`services/ask_service.py`、`ask_notes_tool.py`、`ask_task_tool.py`、`task_matrix_service.py` | 新增 `memory/pg_hybrid_retrieval.py:PostgresHybridRetriever` 与 `memory/task_quadrants.py`，在宿主 PG 表上提供 `tsvector` GIN + `pgvector` RRF 混合召回、多子句轮询保底、按日期原话分页、动态四象限任务过滤与当前/历史双源带引用上下文。 |
| **数据模型与存储** | PG 表：`spaces`、`notes`、`note_embeddings`、`memories`、`memory_sources`、`memory_versions`、`memory_version_sources`、`memory_vectors`、`memory_relations` | SQLite 单库：`raw_notes`、`memories`、`memory_versions`、`memory_evidence_links`、`vector_records`、`ingest_jobs` | 通过 Alembic 迁移 `alembic/versions/20261228_0018_tracetodo_memory_merge.py` 直接扩展宿主 PG 原表（新增 `revision`、`sequence_no`、`is_forgotten`、`forgotten_spans_json`、`fts_tokens`、`user_locked`、`event_time`、`note_revision`、`quote`、`payload_json`、`evidences_json`），同库新增 `memory_ingest_jobs` 与 `memory_idempotency_records`，复用宿主 `spaces` 水位字段与 `note_embeddings`/`memory_vectors`（1024 维 pgvector）。 |
| **时间与隔离** | `core/time_tools.py`（`Asia/Shanghai`）、`memory/access.py:AccessContext`、`core/sensitive.py` | `BEIJING_TZ`（`+08:00`）、严格 `space_id` 隔离 | 统一收口到 `core/time_tools.py`（北京时间 `+08:00` + `parse_iso_datetime`）与 `memory/access.py`（租户/空间 + `AccessContext` + 敏感词拦截）。 |
| **离线依赖** | 依赖外部 OpenAI-compat LLM/Embedding API | 零外部依赖离线确定性哈希向量 + 规则抽取 | 运行代码不依赖 `local-reference/`；内置 `memory/fts_tokenizer.py:SemanticHashEmbedder(dimension=1024)` 与 `memory/offline_extractor.py`，在本地 Docker `pgvector/pgvector:pg16` 临时库上完整复现。 |

---

## 3. 重复逻辑盘点

1. **北京时间与日期解析**：随心记 `core/time_tools.py` 与有迹 `domain/notes.py` + `domain/memories.py:parse_iso_datetime` 重复 → 统一收口到 `core/time_tools.py`。
2. **四类记忆与二态任务协议**：两边均采用 `task/preference/semantic/episodic` + `task_status in {todo, done}`，但随心记缺少 `close_reason`（`completed/cancelled/dropped`）一等字段与四象限动态提权 → 在 `memory/task_quadrants.py` 补齐并映射到宿主 `memories.scope`。
3. **版本审计与证据表**：两边均有 `memory_versions`、`memory_sources`/`memory_evidence_links`、`memory_relations` → 统一落在随心记 SQLite 表，避免维护两套记忆表。
4. **RRF 混合检索与分词**：随心记本地 SQLite 只有词法重合打分（无 FTS5、无本地稠密向量检索），有迹实现了 CJK bigram+unigram FTS5 + 余弦向量 + RRF → 迁入 `memory/fts_tokenizer.py` 与 `memory/hybrid_retrieval.py`。
5. **异常类型**：随心记散落 `TaskVersionConflict` / `CardVersionConflict` / `ValueError`，有迹集中定义了 `VersionConflictError`、`PermissionDeniedError`、`UserLockedError` → 统一在 `memory/models.py` 导出领域异常。

---

## 4. 冲突核实表（对照「03 随心记与有迹 · 项目拷打」第 01–07 节）

| 序号 | 冲突主题 | 早期设计预期 | 实际代码行为（核实结果） | 合并实现与取舍 |
| --- | --- | --- | --- | --- |
| **01** | **终态失败与处理水位** | 失败应阻断或显著区分，不能让失败消息被误算作成功入库 | **随心记实际**：`repositories/postgres/tasks.py:fail_task` 在重试耗尽进入 `dead_letter` 时调用 `complete_inbox_stage_in_session(..., success=False)`，把 `inbox.memory_status='failed'` 并写入 `space.memory_gap_sequence_no`，随后 `_advance_watermarks_in_session` 过滤 `NOT IN ('completed', 'failed')`，因此**终态失败也会推进 `memory_watermark`** 以防队头阻塞；但 `memory/consistency.py:wait_for_memory_barrier` 只比较 `memory_watermark >= note_watermark`，**未透出 `memory_gap_sequence_no`**。<br>**有迹实际**：`services/ingest_queue.py:_execute_job` 在 `extraction_status == "degraded_error"` 时竟调用了 `job_repo.mark_completed(...)`，直接把降级失败算作 `completed`！ | **保留推进水位的活性设计，修复语义混同**：<br>1. 修复 `memory/consistency.py:wait_for_memory_barrier`，透出 `memory_gap_sequence_no` 与 `has_memory_gap`。<br>2. 合并引擎的 SQLite 队列在终态失败（包括 `degraded_error`）时**严格标记 `status='failed'`**（绝不记为 `completed`），推进 `processed_watermark` 避免卡死后续消息，同时记录 `failed_note_ids` 与 `memory_gap_sequence_no`，计数上严格区分 `succeeded_count` 与 `failed_count`。 |
| **02** | **连续消息依赖顺序** | 同一空间连续消息（如“建任务 → 改期 → 完成”或代词指代）应严格按到达顺序串行生效 | **随心记实际**：PG 路径按 `sequence_no` + `required_watermark` 阻塞后续任务；本地 `runtime/executor.py` 虽有 `get_space_lock`，但 `ThreadPoolExecutor` 多线程提交时无按空间 FIFO 队列，线程抢锁可能乱序。<br>**有迹实际**：`IngestJobRepository` + `IngestWorkerPool` 通过 `_active_spaces` + `ORDER BY created_at ASC, rowid ASC` 实现严格单空间 FIFO + 跨空间公平轮询。 | 在合并引擎中迁入按空间单调 `sequence_no` + 严格单空间 FIFO 队列（每空间同时最多 1 个在途抽取任务，跨空间并发公平调度），确保连续依赖消息严格按顺序提交。 |
| **03** | **任务更新与完成** | 二态协议（`todo/done`）、不跨主体/跨轮次误合并、普通更新不静默重开已完成任务、支持按状态/结束原因/四象限动态查询 | **随心记实际**：默认路径靠 `consolidator.py` 规则匹配；新 `task_cards.py`（默认关）实现了主体/轮次校验与防静默重开，但缺少 `close_reason` 独立过滤和四象限动态到期提权。<br>**有迹实际**：实现了二态+`close_reason`+四象限动态提权+主体/轮次防合并+防静默重开，但 `list_tasks` 未暴露 `close_reason` 过滤，且允许无前置 `todo` 时直接建 `done` 卡。 | 统一落宿主 `memories` 表（`task_status` 二态，`scope` 存 `close_reason/importance/urgency/quadrant/due_at/assignee/user_locked`）；保留主体+轮次边界与防静默重开；补齐 `as_of` 动态到期提权与 `close_reason`（`completed/cancelled/dropped`）精准过滤。 |
| **04** | **原文修订后旧卡失效** | 修改原话后，仅依赖旧修订号的记忆卡应立即失效并从检索/向量中清除 | **随心记实际**：默认 `storage/note_storage.py` 无 `revision` 字段，改原文不会使 `memories` 旧卡失效；仅 `fact_memory.py`（默认关）在 `fm_*` 侧通过文本哈希使 `fm_fact/fm_card` 失效，**不覆盖主表 `memories` 与向量**。<br>**有迹实际**：`edit_raw_note` 递增 `revision`，按 `memory_evidence_links` 级联将单源旧卡标 `superseded`、多源卡裁剪旧引用、级联失效 `derived_from` 推断卡，并同步清理 FTS 与向量。 | 在合并引擎实现原子化的 `edit_raw_note`：递增 `raw_notes.revision`，在同一事务中通过 `memory_sources` 级联失效单源旧卡（`status='superseded'`）、裁剪多源卡的旧来源、失效依赖其的 `inferred` 卡，同步清除 `memories_fts` 和向量，再基于新修订号重抽取。 |
| **05** | **迟到抽取结果的事务内修订校验** | 异步抽取耗时较长时，若期间原文已被修改或遗忘，迟到的抽取结果必须在提交事务内被拦截 | **随心记实际**：仅 `fact_memory.py:apply_plan` 在整理事务内校验 `source_revision`；主表 `apply_memory_decision` 不校验原话修订号。<br>**有迹实际（关键缺陷）**：`ingest_service.py:process_persisted_note` 仅在事务**外**读取 `fresh_note.revision != start_revision`，随后单独调用 `memory_repo.create/update_cas`；`ChangeService` 在事务内**未复核 `raw_notes.revision`**，存在经典 TOCTOU 竞态，迟到抽取仍可在并发改原文后写入幽灵卡片！ | **彻底消除 TOCTOU**：在合并引擎的 `BEGIN IMMEDIATE` 写事务**内部**，对每条证据 `(note_id, note_revision)` 查询当前 `raw_notes` 的 `revision` 与 `is_forgotten`；一旦 `is_forgotten == 1` 或 `current_revision != expected_note_revision`，立即回滚并抛出 `StaleSourceRevisionError`（记为 `cancelled_stale_revision`），杜绝迟到抽取覆盖或复活旧卡。 |
| **06** | **当前与历史事实区分** | 当前问题只返最新生效状态，历史问题须返完整版本演变（精确 `version`）及对应旧原话，且晚补录的旧历史不得覆盖当前事实 | **随心记实际**：有 `memory_versions` 与 `get_memory_timeline`，但本地 `search_memories` 仅扫 `active` 词法重合，不返回精确旧版本，也没有基于 `event_time` 的因果时间栅栏。<br>**有迹实际**：实现了 `semantic` 因果时间栅栏（C01，`skipped_older_event`）与 `current/history` 查询模式，但 `AskService._retrieve` 将 `history_versions` 截断为 5 条且未自动补齐历史版本关联的旧原话。 | 保留 `event_time` 因果栅栏（晚补录旧事实只追加 `previous_values` 与版本审计，不覆盖当前值）；查询侧按 `current/history` 严格分流，`history` 模式同时返回精确 `(memory_id, version)` 历史版本与关联旧原话，并剔除已遗忘/脱敏内容。 |
| **07** | **手改与后台更新的 CAS 冲突** | 并发修改须经乐观锁 CAS 检测；用户手改后自动加 `user_locked`，后台抽取/整理不得静默覆盖用户手改结果 | **随心记实际**：`apply_memory_decision` 仅对 `task-card-v2`/`preference-card-v1` 抛版本冲突，对普通记忆退化为 `pending_review`；**`update_memory` / `correct_memory` 无 `WHERE current_version = ?` 检查，也不设 `user_locked`**。<br>**有迹实际**：`MemoryRepository.update_cas` 强制 `WHERE version = ?`（冲突抛 `VersionConflictError`），手改置 `user_locked=True`，后台来源遇锁返回 `skipped_user_locked`。 | 1. 在宿主 `memory/repository.py:update_memory` 补充可选 `expected_version` CAS 校验与 `user_locked` 持久化。<br>2. 在合并引擎所有写路径强制 `WHERE id=? AND space_id=? AND current_version=?`（失配抛 `VersionConflictError`）；用户直改自动置 `user_locked=True`；后台抽取/整理遇 `user_locked` 返回 `skipped_user_locked`（仅明确任务状态变更保留用户锁定的象限与优先级，不覆盖手改字段）。 |

---

## 5. 整理范围说明

按清单要求，**只整理本次相关模块**：
- 宿主微整理：`core/time_tools.py`、`memory/models.py`、`memory/consistency.py`、`memory/repository.py`（保持 100% 向后兼容，不改前端、部署、飞书/Web 框架及 `eval/` 下 5 个未跟踪回归脚本）。
- 迁入与融合新增模块：`memory/fts_tokenizer.py`、`memory/task_quadrants.py`、`memory/offline_extractor.py`、`memory/evidence_engine.py`、`memory/hybrid_retrieval.py`。
- 离线评测与回归：`eval/eval_tracetodo_merged.py`、`tests/test_tracetodo_merged_memory.py`。
