# 分布式记忆写入 · 本地运行与验收

适用范围为融合版评测服务。默认沿用同步写入。开启新模式需使用独立的 PostgreSQL + pgvector 库和 Redis 实例或逻辑库，仅在受信任的本机环境使用。评测服务只支持默认租户，没有接入生产鉴权。旧空间不会自动迁移。

## 运行

本轮版本要求各分片先迁移至 `20261229_0020`。变更说明见[写入保护与独立盲测](m6-memory-write-checks.md)。下文历史吞吐数据对应当时的版本与开关。

在已安装项目依赖的环境中设置 DATABASE_URL 和 REDIS_URL。TRACETODO_EVAL_PG_URL 如已设置必须与 DATABASE_URL 完全一致。以下命令在同一工作树运行，各长驻进程继承同一环境。

```sh
export PYTHONPATH=. TRACETODO_DISTRIBUTED=1
export STORAGE_BACKEND=postgres TASK_QUEUE_BACKEND=redis_streams COORDINATION_BACKEND=redis
export TRACETODO_EVAL_PG_URL="$DATABASE_URL"
alembic upgrade head
python -m apps.write_worker relay
python -m apps.write_worker extract
python -m apps.write_worker commit
python -m apps.write_worker embed
python -m uvicorn apps.merged_eval_api:app --host 127.0.0.1 --port 18082 --workers 2
```

每个长驻命令在独立终端启动。复现本次压测需额外启动一个 extract 和一个 commit。每个空间最多预抽取 8 条，WRITE_BACKLOG_LIMIT 默认 1024，超限返回 429。独立的接收事务锁保证同空间首次创建与后续请求走相同队列。提交用空间状态行和代次检查，每个就绪队首创建唯一持久任务，提交完成后同事务检查下一条，避免常驻轮询。

未配置外部模型时使用规则抽取和离线哈希向量。启用真实模型需为抽取与提交进程配置 WRITE_LLM=1、MEMORY_LLM_BASE_URL、MEMORY_LLM_API_KEY 和 MEMORY_LLM_MODEL。开启[双路 LLM 抽取](m5-dual-llm-extraction.md#启用与回退)还需在这两个进程同时设置 WRITE_EXTRACT_MODE=dual。所有进程采用相同 TRACETODO_EMBED_URL。神经向量 Worker 在 10 ms 内合并同时到来的请求。切换模型需重建索引。仅使用允许发送给模型的数据。

## 接口与验证

- POST /api/notes 传 space_id、content、稳定的 idempotency_key。返回 202 和 inbox_id、note_id、sequence_no、revision。重复键不同内容返回 409。
- GET /api/writes/{inbox_id}?space_id=... 查询进度。pending_review 表示关联不明确，未改卡。failed 为处理缺口。superseded 表示旧修订已失效。
- GET /api/ask 和 /api/tasks 可传 after_sequence。等待超过 500 ms 返回 202 processing。记忆水位不代表向量已就绪。
- 在无消费进程的独立测试库执行以下集成测试。压测则需要另起全套进程和单独空库。负载脚本保留生成的数据。

```sh
RUN_WRITE_INTEGRATION=1 python -m pytest -q tests/test_distributed_write.py tests/test_tracetodo_merged_pg.py tests/test_streams_outbox.py tests/test_redis_coordination.py tests/test_postgres_repositories.py tests/test_stage4_resilience.py tests/test_stage5_dispatch_performance.py tests/test_worker_database_paths.py
python -m eval.load_distributed_write
python -m eval.load_distributed_write --count 64 --spaces 1
python -m eval.load_distributed_write --count 500 --spaces 100 --skew
```

## 规则抽取压测

单机、8 个闭环客户端、真实 HTTP、PostgreSQL 和 Redis，规则抽取与离线向量。常规与单热点各跑三轮，倾斜流量一轮。每轮使用新空间，P99 只统计接收接口，完成时间从开始发请求计至轮询发现所有空间水位追平。逐条回查收据。

| 负载 | HTTP 202 / 完成 | 接收条数每秒 | 接收 P99 | 记忆全部完成 |
| --- | --- | --- | --- | --- |
| 8 空间，每轮 128 条 | 384 / 384 | 292–426 | 29–57 ms | 2.20–3.19 s |
| 1 空间，每轮 64 条 | 192 / 192 | 89–118 | 83–134 ms | 2.08–2.41 s |
| 100 空间，单空间占 80% | 500 / 500 | 103 | 131 ms | 14.65 s |

倾斜场景中热点空间接收 P99 为 135.88 ms，其余空间为 28.12 ms。以上为小样本短时验证。未验证多机网络分区、真实 LLM/GPU 语义质量、万级持续吞吐及 30 分钟稳态。生产迁移、租户级预算、自动扩缩容和待确认交互仍需补齐。
