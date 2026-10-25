# 查询视角与历史相关性修复（2026-10-25）

分支：`codex/ask-model-first`。依据 Relay #10、#12、#14 共识实施，仅重启本地 test；production 进程 PID 文件前后完全一致，未部署服务器。

## 改动

- 同次分类输出 intent、view、任务清单 status，并记录各自来源。缺少/非法 view 时保留合法 intent，仅 view 规则兜底；分类整体失败才整体兜底。
- 当前/历史/清单路由不再重新按关键词判断。兜底历史规则仅认明确变化表达；“之前说的书”默认 current。否定状态先于肯定状态。
- 历史检索传递调用方 min_score；带词法/向量分的行复用现有 lexical>0 或 semantic>=0.4 条件，其余用调用方分数线。逐行记录分数与保留结果；去掉首条重叠豁免及多版本优先，按相关性再按版本数排序。
- 非任务历史由模型生成并校验引用；任务时间线复用任务身份检查，通过才套模板。任务身份噪声移除“从开始到完成”等过程词。
- 实测发现自然语言未完成清单仍被 task_commands 提前截走，现改为模型分类后执行 list_tasks。保留完整分页清单、访问控制、未完成/已结束过滤、编号快照、会话隔离及并发锁；清单等待记忆处理超时时不声称结果完整。
- 结构化任务卡清单为空时直接报告无任务，不从普通笔记拼凑任务。旧任务命令中的明确完成操作继续保留。

## 验收

`make test PYTHON=.venv/bin/python`：845 passed、38 skipped、5 warnings；改动文件 Ruff 与 git diff --check 均通过。

通过本地 test 控制台/聊天同源 HTTP 接口提交真实请求，读取生命周期记录；没有做浏览器视觉验收。前三项用现有账号记录，其余用独立临时账号的受控任务卡（登录修复 todo→done、测试报告 todo）。受控数据通过 repository 创建，查询经过实际模型与 worker；它验证查询，不代表抽取验收。临时账号已清理。

| 问题 | 实际 intent / view / status | 工具 | 实际回答（去来源） |
|---|---|---|---|
| 我们之前说的那家咖啡店在哪？ | note / current / None | semantic_search | 没有找到关于“之前说的那家咖啡店”位置的记录。现有记录只涉及离职回青岛、喝牛奶等话题，无法确认咖啡店在哪。 |
| 我对牛奶的态度有什么变化？ | preference / history / None | memory_history → semantic_search | 你记录过：12岁前喜欢喝牛奶；12岁之后不再喜欢喝牛奶，并且对酸奶也开始有所抵触。你还曾回想自己是从什么时候开始不喜欢喝牛奶的。现有记录只呈现了“12岁前喜欢→12岁后不喜欢”这一变化，没有更多后续变化信息。 |
| 我12岁前喜欢喝什么？ | preference / history / None | memory_history → semantic_search | 你记录过：12岁前喜欢喝牛奶；12岁之后不再喜欢喝牛奶，并开始对酸奶有所抵触。 |
| 登录修复任务有什么进展？ | task / current / None | task_status_search | 登录修复任务已结束，当前状态为已完成（done）。 |
| 我还有哪些没完成的任务？ | task / list / todo | list_tasks | 当前已保存的未完成任务共 1 项，以下全部列出： /  / 任务 1：提交测试报告 /   提交测试报告待办 /  / 可以按名称说“合同打印好了”，或回复“任务1、任务5请标记完成”。编号对应本次清单；重新列出后以新清单为准。 |
| 登录修复从开始到完成经历了什么？ | task / history / None | search_tasks | 用户；登录修复；待办；登录修复待办依次经历了todo、done。 |
| 我已经完成了哪些任务 | task / list / done | list_tasks | 当前已保存的已结束任务共 1 项，以下全部列出： /  / 任务 1：登录修复 |
| 我还没做完的有哪些 | task / list / todo | list_tasks | 当前已保存的未完成任务共 1 项，以下全部列出： /  / 任务 1：提交测试报告 /   提交测试报告待办 /  / 可以按名称说“合同打印好了”，或回复“任务1、任务5请标记完成”。编号对应本次清单；重新列出后以新清单为准。 |

- 模拟分类超时：“我之前说的书叫什么” → rule_unmatched / current / view_source=rule_fallback；单元测试和 test 环境直接调用均验证。
- 受控任务历史身份检查 matched=true，answer source=history_template；相关/无关任务的模板分支均有单元测试。
- 牛奶历史主查为空后降级查笔记，由模型正确回答，不宣称主历史检索已直接命中。
- 在另一轮真实文本写入验收中，登录待办及完成记录未形成可查询任务卡；当前查询降级笔记后还附带了报告待办。该轮单独留档，不当作任务历史模板通过。受控数据补验成功；抽取异常与相关但不完整/无关证据问题均未在本次扩大修改。

完整记录：`output/ask-model-first/views-acceptance.json`、`views-task-controlled.json`、`views-task-fixture.json`。

## 只核实、未改动的检索问题

1. `agent/query_agent.py::semantic_search` 的 PostgreSQL hybrid 路径没有把 min_score 传给 `repositories/postgres/notes.py::hybrid_search_notes`。向量可用且有已嵌入笔记时，按近邻排序返回候选，无相似度门槛；不能绝对说“有任何笔记就必然非空”，未嵌入/向量调用失败/访问过滤仍可能为空。
2. ReAct 统计口径：审计时 test 数据库全部生命周期历史中，34 个不同运行记录了 react_remedy，19 个明确 entered=true，18 个记录了补救工具调用。包括历史测试运行，不是生产触发率。最初验收前当前账号：7 个有判断事件，1 个进入，1 个调用工具。统计时间早于本轮后续验收，不是持续更新的总数。
3. `memory/fact_retrieval.py::rank` 确实使用 lexical>0 或 semantic>=0.4。普通 semantic memory_search 咖啡店问题返回 `fact_48d8a22369e8ca378dc22681`，lexical=0、semantic=0.4031907347、融合 score=0.2620739776；模型生成答没有咖啡店位置记录，未把青岛作为答案。详细原始结果：`views-retrieval-audit.json`。

## 其他规则/模板路径审计（未修改）

- `memory/time_query.py`：自然语言日期清单仍由规则解析并直接排版；有日期、所有者、访问与状态过滤，不是语义相关性判断。该入口仍绕过模型分类，应单独决定是否纳入统一分类。
- `query_pipeline.exact_route`：显式 /type、/tag、/filter 按字段过滤后直接列记录；属于明确命令，无额外语义核对。
- `_synthesize_answer` 失败或引用不合法时，降级展示已找到记录，未再判断这些记录是否能回答问题；保留降级标记，不应把此输出当成完整回答。
- 任务清单按所有者/状态枚举，不解释 query 中额外的主题限制；有主题限定的清单仍可能过宽，列为后续问题。
- 任务明确完成命令按编号快照/名称解析执行，属于写操作；日期、清单快照及身份检查有各自边界，未整体移除。

“结果不相关”和“相关但不完整”的有界补查机制按共识留到后续，本次未增加。
