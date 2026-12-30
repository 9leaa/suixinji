# 融合版双机写入

评测环境限定默认租户和新空间。所有服务绑定回环地址，两机通过 SSH 转发。外部只访问网关，分片 API 不做鉴权，不对公网开放。

```mermaid
flowchart LR
  C[客户端] --> G[空间网关]
  G -->|槽 0 至 127| A[Mac API]
  G -->|槽 128 至 255| B[406 API]
  A --> P[(Mac PG + pgvector)]
  B --> Q[(406 PG + pgvector)]
  P -->|Outbox| R[Mac Redis Streams]
  Q -->|Outbox| S[406 Redis Streams]
  R --> W[Mac Worker] --> P
  S --> V[406 Worker] --> Q
  A & W --> M[Mac 模型池]
  B & V --> N[406 模型池]
  M & N --> X[Mac MPS · Embedding + CE]
  M & N --> Y[406 CUDA · Embedding + CE]
```

## 路由和恢复

- 网关取 UTF-8 空间 ID 的 SHA-256 首字节为槽号。所有网关必须使用相同槽表。接收、编辑、遗忘、查收据、检索都需显式传 space_id。同空间仍按序提交，单个热点空间不会被拆开。
- 同一分片独占 PostgreSQL、Redis 和消费进程。数据库故障时原地重连，客户端使用同一幂等键重试写入。Redis 停机期间由 PG 的 Outbox 暂存任务。写入返回 202 表示接收事务已提交，completed 表示记忆处理完成，向量另行核验。
- 同一个模型地址的两种推理共享并发上限。默认轮询。选择 `MODEL_ROUTE=prefer_local` 时，两端分别把本地地址列在第一位，繁忙时借用远端。副本都忙则按到达次序向能处理该类请求的副本移交空位。每个池进程默认每个地址能同时处理 4 个请求，最多等待 64 个，等待上限 1.5 秒。超时、错误模型、非有限值或维度不匹配时尝试下一副本。全部不可用时请求失败，异步任务进入重试流程。已配置模型端点的分布式实例不会静默换用哈希向量。
- 网关为每个归属分片独立维护连接池。上游在返回响应头前断开时，读请求、带非空幂等键的新增和编辑可以原样重放一次。消息内容和键都要保持一致。不要把遗忘、人工修改或无键写入当成可安全重复的请求。
- 向量任务可以合并领取与提交。每个任务独立记录租约和尝试次数。推理时释放数据库连接，提交时按固定顺序锁定任务和来源，检查版本与内容摘要，只补向量。批提交异常后逐项重验租约并重试 SQL，Redis 在数据库提交后才收到确认。抽取与有序提交仍逐项执行。
- 两组 PG、Redis 是应用层水平分片。没有跨机数据复制、自动主备切换或在线迁槽。改槽表前需停写、排空、迁移并核对历史记录和幂等状态。不能把空库直接设成旧空间的新归属。

## 启动顺序

1. 两端各自安装服务依赖、配置独立 DATABASE_URL 和 REDIS_URL，按[单分片说明](distributed-write-validation.md)设置后端参数并迁移。模型环境额外安装 PyTorch 和 Transformers，两端使用相同 BAAI/bge-m3 和 BAAI/bge-reranker-v2-m3 权重。可设 NEURAL_MODEL_ROOT 指向包含两个同名子目录的目录。
2. Mac 模型监听 18488，406 模型监听 18081。没有现成隧道时，从 Mac 运行下列命令。复用已有转发时省略相应的 -L。

```sh
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:18081:127.0.0.1:18081 \
  -L 127.0.0.1:18486:127.0.0.1:18485 \
  -R 127.0.0.1:18488:127.0.0.1:18488 406-public
```

3. 各端运行下列命令，每个长驻进程独立终端，继承同一套环境。已有模型服务可复用。先启动模型与池，再启动 API 和四类 Worker。

```sh
python -m uvicorn apps.gpu_neural_server:app --port "$MODEL_PORT"
export EMBED_REPLICAS=http://127.0.0.1:18488,http://127.0.0.1:18081
export CE_REPLICAS="$EMBED_REPLICAS"
export TRACETODO_EMBED_URL=http://127.0.0.1:18487 TRACETODO_RERANK_URL=http://127.0.0.1:18487
python -m uvicorn apps.neural_pool:app --port 18487
python -m uvicorn apps.merged_eval_api:app --port 18485 --workers 2
python -m apps.write_worker relay
python -m apps.write_worker extract
python -m apps.write_worker commit
python -m apps.write_worker embed
```

4. Mac 网关及验收。/health 表示进程配置和计数，池的 /ready 按副本顺序检查服务声明的模型与维度。用实际推理探针对比两台设备。压测仅用于独立测试环境，会留下合成数据。

```sh
export WRITE_SHARDS=0-127=http://127.0.0.1:18485,128-255=http://127.0.0.1:18486
python -m uvicorn apps.space_gateway:app --port 18484
curl -s http://127.0.0.1:18487/ready
python -m eval.probe_neural_pool
python -m eval.load_distributed_write --port 18484 --count 64 --clients 8 --spaces 8
# 向量任务排空后，在两机分别对同一批次执行，PREFIX 取负载脚本打印的 prefix
python -m eval.audit_write_shard "$PREFIX" --slots 0-127    # Mac
python -m eval.audit_write_shard "$PREFIX" --slots 128-255 # 406
```

分片核对仅适用于上述只新增笔记的合成负载。两机 received 合计应等于请求总数。每个空间接收数、连续提交水位、完成数和笔记索引数应相等。另检查卡片索引、错分片和整条 Redis 流的待确认消息。单分片无样本时核对失败，应增加空间数。

### 固定到达速率和索引积压

下例使用隔离测试库、双机网关和规则抽取。使用未测过的序号范围，避免向量缓存命中。每个空间交替发送的请求数取决于总数和空间数。两者整除且启用 `--balanced` 时，每片收到同样多的请求。

```bash
python -m eval.load_distributed_write --port 18484 --rate 60 --balanced \
  --spaces 128 --clients 96 --count 8192 --serial-base 190000 --timeout 180
# 将第一行返回的 prefix 设为 PREFIX。以下两行分别在对应分片的数据库环境中执行。
python -m eval.audit_write_shard "$PREFIX" --slots 0-127 --timeline 15
python -m eval.audit_write_shard "$PREFIX" --slots 128-255 --timeline 15
```

`--timeline 15` 以该分片第一次接收为起点，每 15 秒统计尚未提交和已经提交但尚未完成索引的消息。按原文和对应卡片中较晚完成的向量任务计时。两台机器分别计算分位数，不能直接求平均。如果收据已完成但索引仍有积压，等待排空再核对，无需重发。该统计仅针对每条消息生成一张记忆卡的合成负载。

### 双路真实模型核验

两片各自启用 `WRITE_EXTRACT_MODE=dual_v3` 和 `WRITE_LLM=1`，通过已有的密钥配置连接模型。以下首条命令会发起真实推理。4、8、16 个隔离空间各写三条合成消息和一次带相同幂等键的重放。第二条命令只读原测试空间，要求原文、版本和分片都未变。

```bash
python -m eval.probe_dual_topology --port 18484 --spaces 16 > dual.json
python -m eval.probe_dual_topology --port 18484 --recheck dual.json
```

每空间检查序号、任务数量与版本、截止日、完成状态、人物与用户画像，以及当前值、历史值、偏好、任务四个回答的修订号和引文。实测记录见[双路测试](reports/m8-runtime/dual_scale.json)。

## 两个并发问题

| 复现条件 | 原因 | 修复 |
| --- | --- | --- |
| 同一新空间同时收到两条笔记 | 两个事务都判断空间不存在。一个先插入，另一个撞上空间来源唯一约束。只处理主键冲突覆盖不到这个约束。 | 接收事务先取独立的空间级 advisory lock，再建空间、校验幂等键、原子发号。事务结束释放，不包住模型调用。 |
| 接收与提交同时更新同一空间 | 接收方锁计数行再引用队首，提交方锁队首再校验计数行外键，双方都等对方释放。PG 中止其中一个事务。 | 计数用 UPDATE RETURNING，队首用 FOR NO KEY UPDATE。外键校验所需的 KEY SHARE 可与该锁共存，实际更新队首的事务仍互斥。 |

## 故障演练

### 刚写完就读取

只在隔离的规则抽取环境执行。两片先启动网关、模型池和 API，暂不启动 Relay 和 Worker。脚本会在 16 个新空间各写 2 条合成消息，然后重放并检查幂等冲突。

```sh
python -m eval.probe_write_barrier --port 18484
# 保存上一步输出的 prefix。重启两片 API，启动两端 Relay 和全部 Worker。
# 在两片用 eval.audit_write_shard 核对该批次处理和建索引完毕，再执行只读复核。
python -m eval.probe_write_barrier --port 18484 --resume "$PREFIX"
```

客户端把回执里的 `sequence_no` 作为 `after_sequence` 传给问答、任务和画像。等待 0.5 秒仍未处理到指定序号时返回 202，超过已收序号返回 409。处理进度达到要求后还要检查 `has_memory_gap` 和对应写入收据，失败、待确认与成功有不同含义。向量索引另做完成检查。实测见[双机恢复记录](reports/m8-runtime/write_barrier.json)。

### 服务中断及恢复

- 本机 Redis 停机时，同一新空间并发重发 8 次，收据 ID 去重后为 1。406 的另一个空间照常完成。本机 Redis 用空实例重建后，积压任务自动完成。
- 阻断测试库新连接并断开旧连接。首次观察到 HTTP 500 和 Relay 退出。修复后再次阻断返回 503，恢复后相同幂等键返回原收据，新键取得下一序号，Relay 无需手动重启。
- 本机模型未启动时，经两端模型池向 406 发起推理。32 条写入全部完成，8 个空间各 4 条。出现跨机向量超时，重试后 32 条笔记和 32 张卡全部建好 1024 维索引。两个分片的三条 Redis 流均无待确认消息。

## 调参和验收

| 参数 | 用途 |
| --- | --- |
| SUIXINJI_DATABASE_POOL_SIZE / SUIXINJI_DATABASE_MAX_OVERFLOW | 每个分布式 API 进程的常驻连接和临时连接预算。普通 Worker 也按进程分配。总预算需包含心跳、迁移、管理和其他服务。 |
| WRITE_EXTRACT_CONCURRENCY / WRITE_COMMIT_CONCURRENCY | 规则路径的抽取与提交并发，默认各 4。LLM 路径由 SUIXINJI_LLM_CONCURRENCY_LIMIT 限制，每条双路消息占两个调用槽。 |
| WRITE_EMBED_CONCURRENCY / WRITE_EMBED_BATCH_MS | 配置模型端点后，每个向量 Worker 默认 16 个并发，等待 10 ms 合并模型请求。 |
| WRITE_EMBED_DB_BATCH_MS | 向量任务合并领取和提交的等待窗口，默认 3 ms。设为 0 逐项处理。 |
| MODEL_ROUTE / MODEL_MAX_INFLIGHT / MODEL_QUEUE_MS / MODEL_MAX_WAITERS | 模型池选路、单副本在途上限、等待毫秒数和等候人数。多个模型池的限额独立计算。 |
| MODEL_REPLICA_LIMITS | 可选 JSON 对象，例如 `{"http://127.0.0.1:19688":2}`。键为该池已配置的副本地址（去掉尾部斜杠），值为正整数。同地址的两种模型共用额度，其他副本沿用默认值。 |
| WRITE_INLINE_COMMIT | 在抽取 Worker 设置为 1 可让已排到队首且无待解析片段的结果在原事务内按序提交，默认关闭。仍须运行独立提交 Worker 处理先抽完的后续消息、偏好撤销和待解析变更。 |
| NEURAL_BATCH_WINDOW_MS | 推理服务跨请求合批的等待毫秒数，默认 0。MPS 上的设备计算串行执行。 |

对照压测用固定速率和等量空间，换一个未用过的序号段，避免模型缓存影响结果。验收按每个分片的接收数、已应用序号、索引数、未完成任务和 Redis 待确认数核对。分阶段对比见[运行记录](reports/m8-runtime/README.md)。

## 早期双副本验证

Mac MPS 与 406 RTX 4090 CUDA 均运行 FP16。两份模型权重的 SHA-256 分别核对一致。两条合成文本的跨设备向量余弦相似度最小值 0.9999987。会议时间问题的相关文档得分分别为 0.990292、0.990329，无关文档均为 0.000017。这只验证副本兼容性。

双机各使用 2 个 API 进程，Relay、Extract、Commit、Embed 各 1 个进程。抽取使用规则。第一轮双副本测试的四次检索均返回 200，两端模型池都实际调用了两个 Embedding 和两个 CE 副本。406 池记录过一次向 Mac 请求向量失败，切换副本后任务全部完成。

| 客户端 / 空间 | 接收 / 完成 | Mac / 406 | 接收请求每秒 | 接收 P99 | 观察到记忆水位追平 |
| --- | --- | --- | --- | --- | --- |
| 8 / 8 | 64 / 64 | 24 / 40 | 4.83 | 4691.86 ms | 17.55 s |
| 32 / 16 | 128 / 128 | 64 / 64 | 27.73 | 3434.07 ms | 19.30 s |

两轮最终核对共 192 条笔记和 192 张卡的向量全部就绪，无错分片、未完成任务或 Redis 待确认消息。第二轮进行中曾观察到 Mac 上 64 条记忆均已提交，只有 45 条笔记和 34 张卡已建索引。轮询时间含跨机检查开销。

同一个 HTTP 客户端分别连续访问两端 /health 各 10 次，中位耗时 Mac 0.61 ms、406 经公网 SSH 511.49 ms。跨机延迟明显，无法从本次结果推断内网容量。未验证持续高吞吐、跨机主备切换或 LLM 抽取效果。[原始核对结果](reports/distributed-write-multihost.json)中的模型计数按进程累计，第二轮双副本计数包含第一轮双副本的请求。
