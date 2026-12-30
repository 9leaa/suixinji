# 随心记 × TraceTodo 融合版项目深挖

[打开离线练习页](index.html) · 可搜题号和关键词，折叠答案，标记待复习题。源文件的链接按当前工作树相对路径生成。

| 题号 | 主题 |
|---|---|
| Q001–020 | [分布式写入、幂等、队列、顺序提交与故障恢复](part1.md) |
| Q021–040 | [双路抽取、原文定位、冲突与成本](part2.md) |
| Q041–060 | [记忆更新、遗忘、人物画像与任务状态](part3.md) |
| Q061–080 | [混合召回、精排、推理池与压测](part4.md) |
| Q081–100 | [八工具问答、引用校验、失败样本与评测设计](part5.md) |

Antigravity 使用 Gemini Neon 极高，按 cs-tech-interviewer 的项目深挖模式、顶级强度自问自答。按用户指定题量分五卷，各卷内部连续追问。依据为本地 feat/tracetodo-memory-eval 工作树，含未提交文件。无外部 JD，按 AI Agent 方向组织。内容是项目模拟答辩，不代表个人履历或生产承诺。Codex 核对结构、抽查技术结论并校订部分表述，Q043、Q054、Q084 加入以下实测。

## 隔离库复现

临时 PostgreSQL 16 与 pgvector，迁移到 20261229_0021。两个独立空间运行，无外部模型调用。以下是本次观测，业务代码未修改。

### Q043 和 Q084 · 画像别名

按 tests/test_tracetodo_merged_pg.py 的 test_explicit_alias_uses_live_provenance_rechecks_at_rerank_and_never_mutates_identity 构造前三条记录。分别调用 retriever.profile、带 access_context=OWNER 的相同函数、ReadTools.execute 里的 get_profile。只比较同空间结果，不走 HTTP 或问答模型。

| 查询名 | 默认 profile | 显式 OWNER | M9 工具 |
|---|---|---|---|
| 小笙 | 别名、秦皇岛住址、北海工作地 | 北海工作地 | 北海工作地 |
| 林冉 | 别名、秦皇岛住址、北海工作地 | 别名、秦皇岛住址 | 别名、秦皇岛住址 |

### Q054 · 历史引用

通过 PostgresMergedMemoryEngine.record_note 依次写入下面两条消息。以 get_profile 返回的当前卡作为 E1 调 get_memory_history，再运行 ReadTools.validate。

| 消息日期 | 版本摘要 | 版本证据 | 工具返回原文 |
|---|---|---|---|
| 2024-02-01 | v1 居住城市为成都 | 我住在成都 | 我住在成都 |
| 2025-07-01 | v2 居住城市为上海 | 我住在成都、我现在搬到上海了 | 我住在成都 |

当前画像命中上海。历史工具给两个版本都配了成都，校验仍通过。证据存在、版本有效与证据支持当前结论是三项不同的检查。

## 核验范围

在一次性数据库与 Redis 中，问答、抽取、检索、网关及相关测试通过 287 项，分布式写入通过 46 项，Streams 与 Outbox 通过 24 项。合计 357 项。测试使用模拟模型或本地测试路径，未重跑付费模型、完整 LoCoMo 或多机压测。题稿涉及的既有性能数据沿用各题所引报告的环境、分母与限制。
