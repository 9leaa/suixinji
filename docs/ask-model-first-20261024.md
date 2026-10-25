# /ask 模型优先流程验收（2026-10-24）

分支：`codex/ask-model-first`。依据 `../workspace/ask处理流程重设计.md`，改造旧版 `query_agent.answer_question`，ASK V2 保留独立入口。

## 行为

自然语言先由模型判断 preference、semantic、episodic、task、note 五种意图；低置信度只记录。模型超时、调用失败或输出不合法时才用规则降级；规则也未命中时查询记忆和笔记。明确筛选语法及已有任务命令保留原入口。

每种意图先执行主召回，主召回为空才执行一次备用召回，两者都空才进入最多两步 ReAct 补救。历史问题仍可选择记忆历史或任务时间线。显式指定记忆类型时，不再叠加关键词推断的类型加分/惩罚。

尚在整理的笔记作为临时证据，与记忆共同参与回答，不再提前返回。笔记与记忆分别按 ID 去重，同一笔记产生的多条记忆保留。只有临时笔记且整理等待超时时，返回整理中模板。生成回答校验引用 ID，并统一保留证据与流程记录。

## 自动验证

- `make test PYTHON=.venv/bin/python`：918 passed，38 skipped，5 warnings。
- 所有 Git 已跟踪 Python 文件及新增 pipeline 的 Ruff 检查通过，`git diff --check` 通过。
- 完整 `make lint` 仍被工作区原有、未跟踪 eval 脚本中的 14 个错误阻塞；未改动这些无关脚本。
- 测试覆盖分类失败降级、低置信度、主备路由、临时证据合并、两步上限、重复查询、引用校验，以及本地和 PostgreSQL 检索的类型评分传递。

## 控制台验证

所有请求通过本地控制台提交，生命周期记录独立导出至 `output/ask-model-first/`；`verification.json` 提取真实的分类与路由事件，逐条完整 JSON 保留答案和证据。

| 意图 | 三条问题 | 结果 |
| --- | --- | --- |
| preference | 李娜对民宿是什么态度；出差订酒店的偏好；看长剧的习惯 | 3/3 模型分类正确，主召回 memory_search |
| semantic | 居住城市；职业；目前参与的项目 | 3/3 模型分类正确，主召回 memory_search |
| episodic | 去年海边经历；昨天活动；上次出差经历 | 3/3 模型分类正确，主召回 memory_search |
| task | 验收报告完成状态；数据库迁移进度；课程待办 | 3/3 模型分类正确，主召回 task_status_search 或 list_tasks |
| note | 验收报告原文；最近笔记；旅行原始记录 | 3/3 模型分类正确，主召回 semantic_search |

这 15 条主要验证路由。除李娜问题使用已有回放空间外，其余使用隔离空空间，不能据此宣称召回或答案质量提升。

六条历史偏好问题（上述三条及起床看法、办公室/会议态度、周报组织顺序）全部进入 preference。旧 sample30 文件保留在 `../workspace/preference-memory-eval/results/sample30-20261018-1905/`；当前数据库没有对应完整空间，不能完成同数据答案对比。已有李娜回放仍存在人物归属风险；本次未处理实体归属、证据完整性和阈值调优。

另验证 `/type`、`/tag`、`/filter`、既有任务清单命令，以及任务历史问题走 `search_tasks(view=timeline)`。

饮料偏好真实写入后查询得到两条记忆；自然即时查询时后台已完成整理，因此另用隔离笔记模拟 `enriching` 状态。运行 `6f42008fb59b4e918e32a96b05039a31` 同时包含一条 provisional 笔记与两条记忆，答案引用两个有效记忆 ID。模拟状态随后恢复；该结果属于受控集成验证，不代表自然并发竞态已经复现。

## 首次实现验收时的运行范围（历史记录）

仅重启测试服务，并在忽略的测试环境配置中启用意图模型。验收临时控制台使用回环地址 18081 与测试数据库，结束后停止；常规测试控制台仍为 18080。未重启生产服务、未发布、未向 MA-Relay 发送消息。控制台截图为 `output/ask-model-first/console-verified.png`。

## 后续清理：删除旧运行逻辑

- 删除 `_deterministic_route`、`_intent_route`、旧 `REACT_SYSTEM_PROMPT`，以及不再调用的质量判定和引用辅助函数。
- 结构化回答接口只复用统一的历史问题判定，不再执行旧分类。ASK V2 回答使用已有计划选择时间线；模型规划失败时使用 `query_intent.py` 的共享兜底规则。
- 删除检索器 `_query_memory_type`、`_intent_score` 及关键词类型加分。未传类型时只按证据相关性评分；明确传类型时保留类型约束。显式偏好查询仍保留正负偏好匹配，支持“我不喜欢什么”等省略对象的问题。
- 删除已无调用的 `QUERY_INTENT_MODEL_ENABLED` 配置及示例，模型分类不再受该旧开关控制。
- 旧复杂度规划器及特征模块移出 `agent/`，放入 `eval/legacy_query/`，仅供历史离线基准复现；应用不再导入。历史评测的原始结果不变，调用脚本及测试已迁移。

该轮清理提交时未重启服务。随后已按用户要求部署到本机生产和测试；引用校验修复也已部署。以下最新状态覆盖前面的阶段记录。

清理后验证：`make test PYTHON=.venv/bin/python` 为 **921 passed、38 skipped、5 warnings**；现存已跟踪 Python 文件及新增离线模块的 Ruff 检查通过，`git diff --check` 通过。新增回归断言覆盖未指定类型时，关键词不能使某种记忆类型获得额外分数。


## 最新：按 MA-Relay #9 收敛为单一查询流程

用户要求暂不修改历史查询措辞。当前唯一问答入口为 `answer_question → query_pipeline.run`，已删除 ASK V2 入口、影子模式、额外预检索的结构化回答接口，以及上一轮迁入离线评测目录的旧复杂度规划器。

保留当前主流程调用的查询工具、证据快照、任务命令和记忆写入模块；保留历史数据集、报告和原始运行记录。混合测试文件中只删除旧流程专属用例，偏好／任务来源与遗忘校验迁到当前检索返回值。

### 删除文件清单

- `agent/ask_executor.py`
- `agent/ask_models.py`
- `agent/ask_plan_validator.py`
- `agent/ask_planner.py`
- `agent/ask_workflow.py`
- `agent/cross_encoder_reranker.py`
- `agent/evidence_resolver.py`
- `agent/fact_resolver.py`
- `agent/note_reranker.py`
- `eval/external/ask_v2/run_full_lifecycle_eval.py`
- `eval/external/longmemeval/run_longmemeval_oracle.py`
- `eval/external/longmemeval/run_longmemeval_s_retrieval_v2.py`
- `eval/large_live_retrieval_eval.py`
- `eval/layer3/run_layer3_eval.py`
- `eval/legacy_query/__init__.py`
- `eval/legacy_query/query_planner.py`
- `eval/legacy_query/query_route_features.py`
- `eval/p4_query_routing_eval.py`
- `eval/resume_memory_system_benchmark.py`
- `eval/run_massive_memory_benchmark.py`
- `tests/test_ask_v2_workflow.py`
- `tests/test_evidence_resolver.py`
- `tests/test_layer3_cycle1_repair.py`
- `tests/test_layer3_stage0_evaluator.py`
- `tests/test_layer3_stage1_evidence_bundle.py`
- `tests/test_layer3_stage2_seed_vectors.py`
- `tests/test_layer3_stage3_answer_decision.py`
- `tests/test_layer3_stage6_conflict_contract.py`
- `tests/test_layer3_stage7_structured_claims.py`
- `tests/test_layer3_v2_evidence_exposure.py`
- `tests/test_layer3_v2_history_claim_groups.py`
- `tests/test_layer3_v2_mixed_language.py`
- `tests/test_layer3_v2_no_answer_gate.py`
- `tests/test_longmemeval_v2_resilience.py`
- `tests/test_note_reranker.py`
- `tests/test_query_route_features.py`

### 删除的旧接口和辅助函数

`_answer_is_no_answer`, `_candidate_topic_text`, `_clarification_answer`, `_conflict_answer`, `_evidence_identity_key`, `_fuse_memory_results`, `_item_query_overlap`, `_mixed_language_query_rewrites`, `_parse_list_limit`, `_query_ambiguous_reference`, `_query_conflict_intent`, `_query_current_intent`, `_query_history_intent`, `_query_requested_attribute`, `_relevant_evidence_items`, `_selected_evidence_answer`, `_stale_history_fallback`, `_supported_claims_from_bundle`, `_timeline_claim_groups`, `_topic_compatible`, `answer_question_result`, `decide_answer`, `get_note_for_evidence`, `parse_list_constraints`

### 环境与进程

- 两套 `.env` 清理 ASK V2、旧意图开关、旧复杂度／分解／改写开关；继续保留现用意图模型超时、整理屏障和记忆写入配置。环境配置不入库。
- 当前飞书接收进程实际为 PID 26800，已停止；relay 中的 23467 是旧 PID。`local_services.py` 已删除 receiver 启动项。
- 18120 的旧控制台确认为 PID 5206，已停止。当前控制台仍为 18080。
- 自动记忆整理继续关闭。

### 最终验证与部署状态

- 代码提交：`ea98e83`，已重启本机 production 和 test 服务加载；并非仅重启测试环境。现在共 15 个服务正常运行，不含飞书 receiver。
- 全量测试：806 passed、38 skipped、5 warnings；数量下降来自删除旧流程专属测试。已跟踪 Python 文件 Ruff、控制台 JavaScript 语法及 diff 空白检查均通过。
- 控制台真实请求 `f3c908daafa64d1ab1ed28da057edf31`：查询“我啥时候开始不喜欢喝牛奶的”，状态 completed，`query_flow=model_first`；1 次意图分类、2 次模型结构化生成（分类＋回答）、0 个 V2／影子节点。正确回答“12岁之后”，引用牛奶卡片，未触发答案降级。
- API `/health` 返回 ok，18080 控制台 HTTP 200；确认飞书接收进程数为 0，18120 无监听。
- 验收使用临时账号会话，验证后已撤销；未更改原消息和原运行记录。证据位于 `output/ask-model-first/single-pipeline-smoke.json`。
- 工作区原有未跟踪评测草稿和结果未纳入此提交；本次清理清单针对已跟踪旧实现及相关测试／执行脚本。
