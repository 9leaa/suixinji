# M9 八工具试验版

保留 GET /api/ask。新增 POST /api/ask/agent，在隔离评测空间内由模型自主选择最多一个工具，末轮关闭工具。未配置凭据时该入口返回 404。未配置或未使用新路由的调用方保持原路径。

## 运行

在 memory-eval 工作树执行。依赖本地 Docker、同级 server 虚拟环境和可访问的 406 模型服务。环境说明见 [LoCoMo 预检](../external-locomo/README.md)。回放使用本机已保存的 conv-26 测试快照，仅恢复进一次性容器，不重新抽取，不调用裁判。快照不进 Git。

```sh
../server/.venv/bin/python -m scripts.locomo_lab --check
# 以下调用真实 Qwen Plus，产生费用。参数是从 0 开始的原题序号。
../server/.venv/bin/python -m scripts.locomo_lab --replay-m9 11 40 29 184 138 50
```

回放自动生成仅用于本轮的访问令牌，启动网关、owner API、PG、Redis 和 406 转发，结果写入本目录的独立文件。退出释放本轮资源。可切换 --mode single、clues、agent，依次对应单轮、单轮加弱线索、允许一次补查。HTTP 请求头 Authorization 使用 Bearer 令牌。请求体示例

```json
{"space_id":"locomo_e2e_m817__conv-26","question":"Where did Caroline move from 4 years ago?","after_sequence":75}
```

独立部署时，网关与 owner 设置相同的 M9_SPACE_ID 和 M9_OWNER_TOKEN，模型参数只给 owner。每实例只允许一个测试空间。M9_GATEWAY_SLOTS、M9_INFLIGHT、M9_READ_WORKERS、M9_MODEL_SLOTS 的默认值分别为 4、4、2、2，均为进程内限制。模型调用和检索不占用写入的工作线程。尚未验证多副本总配额、共享 GPU 隔离及持续吞吐。

## 工具契约

| 工具 | 入参 | 结果与边界 |
| --- | --- | --- |
| search | query | 换查询查卡片和笔记，补查不再次分句 |
| read_source | handle | 按本次句柄展开原文，最多 3,200 字符，受证据总预算限制，重读不会提高弱线索置信度 |
| search_by_time | start、end、clock | 按 event 或 created 排序，日期为北京时间，左闭右开 |
| get_related_notes | handle | 同卡或记忆关系边上的其他笔记，仅返回有真实链接的来源 |
| query_tasks | status、subject、quadrant | 待办、已完成、取消、已关闭或全部，可筛选负责人及象限 |
| get_profile | subject | 当前事实、偏好及冲突数量 |
| get_memory_history | handle | 已展示卡片的有效历史版本，逐一复核来源 |
| aggregate_events | subject、topic、other_topics、start、end | 统计有证据的经历记录，另查原文提及。按同主体、精确时间和规范化文本去重。关键词按子串匹配，无法保证跨日期或不同表述的同一事件都被合并 |

工具结果只在当前请求有效。服务端核验引用是否确实来自送模片段、来源版本与可见内容，不能据此判定语义推理一定正确。时间和清单只展示有限条目，more 表示候选未完全展示，需结合 trace 判断哪些片段真正进入回答模型。

## 验证记录

- 26 个 M9 用例，含 8 个工具的真实 PG 执行、无权限、旧版本、查询期间遗忘、单轮预算、并发拒绝、超时释放和网关不重放。与旧版 PG、问答、评测脚本一起运行共 134 项通过。另跑 46 项分布式写入集成测试通过。
- Antigravity 独立编写 [16 题](../../../eval/external/locomo/m9_acceptance.json)。[首轮](selection.json) 6/16，[最后一次](selection_verified.json) 14/16 对准工具，另有 3/4 直接作答或拒答动作符合预期。错项为独立检索与关联笔记、跨主题计数与按时间列笔记的混淆。第四个对照返回 answer 而非 abstain。使用同一合成占位上下文反复调试，衡量选工具，不是盲测准确率，也未验证每个参数值。
- [首轮网关](locomo_1ea234377c_agent.json) 有 1 次超时。[中间回放](locomo_6cad1e44e5_agent.json) 有无效决策和超时。[保留版本的 6 题回放](locomo_893c92b5b6_agent.json) 通过本机网关、临时数据库、406 GPU 和真实 Qwen Plus，6 个 HTTP 200，4 条 complete，1 条 partial，1 条 insufficient。10 条引用在 PG 中逐一匹配版本和可见原文区间。
- 对照原文，#11 瑞典、#29 日期、#184 吉他的核心事实有据。#138 虽标为 complete，但 D17:14 是 Melanie 分享画作，Caroline 在 D17:15 评论，模型颠倒了人物。#40 无法确定海滩总次数，D6:16 的照片分享时间不能证明露营年份。#50 未给出政治倾向推断。样本仅用于开发诊断。
- 另试了强化人物与事件日期约束的提示词。[工具选择](selection_attribution.json) 仍为 14/16 和 3/4。[网关回放](locomo_12f076e121_agent.json) 中 #138 补查原文后仍错误归因，#40 进一步给出证据不足的“至少两次”。未保留该提示词改动。后续应单独评估每条结论的主体、动作、事件时间能否被引用支持。
- 未完成完整 LoCoMo 回归、独立盲测集、多机读写混合压测。现有 API 为隔离 owner 评测入口，不应直接对公网开放。
