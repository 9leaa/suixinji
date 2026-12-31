"""Dedicated task stress-test dataset appended into `test_mega_all_domains` (`task300_*` prefix).

Reference date: 2026-12-30 (Beijing time).
Includes:
  - 32 fresh user todo tasks across Q1 (8), Q2 (8), Q3 (8), Q4 (8) with realistic deadlines,
    blockers, locations, progress notes, and user_locked overrides
  - 8 fresh completed tasks (close_reason='completed')
  - 6 fresh cancelled tasks (close_reason='cancelled')
  - 4 evolved task pairs (v1 -> v2: completed, cancelled, deadline postponed, blocker resolved)
  - 10 third-party tasks (小赵, 阿杰, 小周, 同事小陈, 表哥)
  - 6 idle-chatter decoy notes mentioning task-like ideas that are NOT real tasks
"""

from __future__ import annotations

from typing import Any

SPACE_ID = "test_mega_all_domains"
PREFIX_NOTE = "task300_note_"
PREFIX_MEM = "task300_mem_"

# (key, content, title, payload_extra, user_locked)
USER_TODO_TASKS: list[tuple[str, str, str, dict[str, Any], bool]] = [
    # --- Q1: Urgent + Important (due within 24-48h from 2026-12-30 or high imp + blocker) (8) ---
    ("q1_1", "明天下午五点前必须提交Q4财务审计底稿，目前卡在等法务盖章。",
     "提交Q4财务审计底稿",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5,
      "due_at": "2026-12-31T17:00:00+08:00", "blockers": ["等法务盖章"]}, False),
    ("q1_2", "今天晚上九点前要修复iOS端推送崩溃热更包，测试环境已经复现问题。",
     "修复iOS端推送崩溃热更包",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5,
      "due_at": "2026-12-30T21:00:00+08:00", "progress_notes": ["测试环境已复现"]}, False),
    ("q1_3", "明天上午十点前得把核心客户年度续约报价单发给大客户总监。",
     "发送核心客户年度续约报价单",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5,
      "due_at": "2026-12-31T10:00:00+08:00"}, False),
    ("q1_4", "1月1日中午十二点前必须完成线上主库SSL证书轮换，否则元旦接口会中断。",
     "完成线上主库SSL证书轮换",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5,
      "due_at": "2027-01-01T12:00:00+08:00"}, False),
    ("q1_5", "明天下午三点在B栋三楼大会议室给CTO做记忆架构复盘汇报，PPT还差压测页。",
     "给CTO做记忆架构复盘汇报",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5,
      "due_at": "2026-12-31T15:00:00+08:00", "location": "B栋三楼大会议室", "progress_notes": ["PPT还差压测页"]}, False),
    ("q1_6", "明天中午十二点前要把加急保密协议原件顺丰寄往深圳分公司。",
     "寄出加急保密协议原件",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 5,
      "due_at": "2026-12-31T12:00:00+08:00", "location": "深圳分公司"}, False),
    ("q1_7", "1月1日下午六点前必须核对完跨年大促限流阈值配置，卡在等运维给最新峰值日志。",
     "核对跨年大促限流阈值配置",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 4,
      "due_at": "2027-01-01T18:00:00+08:00", "blockers": ["等运维给最新峰值日志"]}, False),
    ("q1_8", "今晚十点前把生产环境Redis慢查询报警规则上线。",
     "上线Redis慢查询报警规则",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 5,
      "due_at": "2026-12-30T22:00:00+08:00"}, False),

    # --- Q2: Important + Not Urgent (due 10-25 days out, high imp, low urg, no blocker) (8) ---
    ("q2_1", "1月15日前完成明年第一季度技术路线图规划文档。",
     "完成Q1技术路线图规划文档",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2,
      "due_at": "2027-01-15T18:00:00+08:00"}, False),
    ("q2_2", "1月20日前重构用户画像检索缓存层，目标把P99压到80毫秒以内。",
     "重构用户画像检索缓存层",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2,
      "due_at": "2027-01-20T18:00:00+08:00", "progress_notes": ["目标P99压到80毫秒以内"]}, False),
    ("q2_3", "1月18日前准备年度晋升述职材料，重点整理记忆系统从79%到99%的演进数据。",
     "准备年度晋升述职材料",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2,
      "due_at": "2027-01-18T18:00:00+08:00"}, False),
    ("q2_4", "1月22日前把多租户数据隔离压测用例补充进CI自动化流水线。",
     "补充多租户隔离压测进CI流水线",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 2,
      "due_at": "2027-01-22T18:00:00+08:00"}, False),
    ("q2_5", "1月25日前带新入职的两位后端同学做一次分布式写入架构串讲，地点在A座502。",
     "给新同学做分布式写入架构串讲",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 2,
      "due_at": "2027-01-25T15:00:00+08:00", "location": "A座502"}, False),
    ("q2_6", "1月28日前梳理完全年云资源成本优化清单，重点评估GPU按需伸缩。",
     "梳理全年云资源成本优化清单",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 2,
      "due_at": "2027-01-28T18:00:00+08:00"}, False),
    ("q2_7", "1月19日前约好父母年度深度体检套餐，选城北三甲医院体检中心。",
     "预约父母年度深度体检套餐",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2,
      "due_at": "2027-01-19T12:00:00+08:00", "location": "城北三甲医院体检中心"}, False),
    ("q2_8", "1月30日前写完长期记忆系统开源设计白皮书初稿。",
     "撰写记忆系统开源白皮书初稿",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 1,
      "due_at": "2027-01-30T18:00:00+08:00"}, False),

    # --- Q3: Urgent + Low Importance (due soon, imp=2, urg=4) (8) ---
    ("q3_1", "明天下午四点前去物业前台领取新办的地下车库充电卡。",
     "去物业前台领取地下车库充电卡",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2026-12-31T16:00:00+08:00", "location": "物业前台"}, False),
    ("q3_2", "明天中午十二点前把上个月打车电子发票打包发给行政报销。",
     "发送上月打车发票给行政报销",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2026-12-31T12:00:00+08:00"}, False),
    ("q3_3", "1月1日下午五点前把借给隔壁组的雷电四扩展坞取回来。",
     "取回借给隔壁组的雷电四扩展坞",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2027-01-01T17:00:00+08:00"}, False),
    ("q3_4", "今晚八点前去小区门口菜鸟驿站把网购的打印机墨盒取回家。",
     "去菜鸟驿站取打印机墨盒",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2026-12-30T20:00:00+08:00", "location": "小区门口菜鸟驿站"}, False),
    ("q3_5", "明天下午两点前填完行政部发的元旦放假离京报备表。",
     "填写元旦放假离京报备表",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2026-12-31T14:00:00+08:00"}, False),
    ("q3_6", "1月2日上午十一点前去干洗店把送洗的藏青色羊毛大衣拿回来。",
     "去干洗店取回藏青色羊毛大衣",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2027-01-02T11:00:00+08:00", "location": "干洗店"}, False),
    ("q3_7", "明天下午六点前确认部门新年聚餐的忌口统计表。",
     "确认部门新年聚餐忌口统计表",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2026-12-31T18:00:00+08:00"}, False),
    ("q3_8", "1月1日下午三点前把旧工牌交回一楼安保处更换新版门禁卡。",
     "去一楼安保处更换新版门禁卡",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 4,
      "due_at": "2027-01-01T15:00:00+08:00", "location": "一楼安保处"}, False),

    # --- Q4: Low Importance + Low Urgency (no urgent deadline, someday) (8) ---
    ("q4_1", "有空把书架上看完的旧纸质杂志整理一下捐掉。",
     "整理旧纸质杂志捐掉",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 1}, False),
    ("q4_2", "以后闲下来把手机里两千张重复截图清理一下。",
     "清理手机重复截图",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 1}, False),
    ("q4_3", "哪天顺手给备用老款MacBook重装一下系统留着备用。",
     "给备用老款MacBook重装系统",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 1}, False),
    ("q4_4", "有空整理一下浏览器书签栏里过期失效的技术博客链接。",
     "清理浏览器失效书签链接",
     {"assignee": "user", "task_status": "todo", "importance": 1, "urgency": 1}, False),
    ("q4_5", "等周末闲着把阳台上闲置的旧花盆洗干净收进储物柜。",
     "清洗阳台闲置旧花盆",
     {"assignee": "user", "task_status": "todo", "importance": 1, "urgency": 1}, False),
    ("q4_6", "有时间把去年去云南拍的RAW原片挑几张出来做电子相册。",
     "制作云南旅行RAW电子相册",
     {"assignee": "user", "task_status": "todo", "importance": 2, "urgency": 1}, False),
    ("q4_7", "抽空把桌面杂乱的充电线贴上彩色标签区分型号。",
     "给桌面充电线贴分类标签",
     {"assignee": "user", "task_status": "todo", "importance": 1, "urgency": 1}, False),
    ("q4_8", "以后有空把歌单里听腻的旧曲目归档到历史播放列表。",
     "归档歌单里听腻的旧曲目",
     {"assignee": "user", "task_status": "todo", "importance": 1, "urgency": 1}, False),
]

# 8 completed tasks
USER_COMPLETED_TASKS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("done_1", "已经把云数据库年度续费账单核对并支付完成了。", "支付云数据库年度续费账单",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3}),
    ("done_2", "上周已经把专利交底书终稿提交给知识产权代理所了。", "提交专利交底书终稿",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 5, "urgency": 3}),
    ("done_3", "家用净水器前置滤芯昨晚已经自己动手换好了。", "更换净水器前置滤芯",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 3, "urgency": 2}),
    ("done_4", "冬季汽车防冻液和胎压上周六去4S店已经保养完成了。", "完成冬季汽车防冻液与胎压保养",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3}),
    ("done_5", "团队年度OKR复盘评分表昨天下午已经全部填完提交了。", "提交团队年度OKR复盘评分表",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 4}),
    ("done_6", "香港出差签注续签已经在出入境大厅办好了。", "办理香港出差签注续签",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3}),
    ("done_7", "新买的升降办公桌昨天晚上已经组装调平完毕。", "组装调平新升降办公桌",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 3, "urgency": 2}),
    ("done_8", "开源仓库的安全依赖漏洞CVE-2026-9910补丁已经合并发布了。", "发布CVE-2026-9910安全补丁",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 5, "urgency": 5}),
]

# 6 cancelled tasks
USER_CANCELLED_TASKS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("cancel_1", "原定元旦去哈尔滨滑雪的机酒行程已经彻底取消退票了。", "取消元旦哈尔滨滑雪行程",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 2}),
    ("cancel_2", "给旧版管理后台做暗黑模式改版的任务已经砍掉取消了。", "取消旧版管理后台暗黑模式改版",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 2, "urgency": 2}),
    ("cancel_3", "原计划周四晚上的牙科洗牙预约临时有事取消了。", "取消周四晚上牙科洗牙预约",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3}),
    ("cancel_4", "采购三台备用独立测试服务器的需求已经取消，改用云弹性节点。", "取消采购备用独立测试服务器",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 4, "urgency": 2}),
    ("cancel_5", "参加下个月上海行业峰会圆桌论坛的行程已经推掉取消了。", "取消参加上海行业峰会圆桌论坛",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 2}),
    ("cancel_6", "定制公司纪念版机械键盘礼盒的方案因为预算超标取消了。", "取消定制纪念版机械键盘礼盒",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 2, "urgency": 1}),
]

# 4 evolved tasks (v1 -> v2)
# (key, title, v1_text, v1_payload, v2_text, v2_payload)
EVOLVED_TASKS: list[tuple[str, str, str, dict[str, Any], str, dict[str, Any]]] = [
    ("evo_deploy", "迁移检索索引到pgvector16新集群",
     "12月28日前完成检索索引迁移到pgvector16新集群。",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5, "due_at": "2026-12-28T18:00:00+08:00"},
     "pgvector16新集群检索索引迁移刚才已经全部切换验收完成了。",
     {"assignee": "user", "task_status": "done", "close_reason": "completed", "importance": 5, "urgency": 5}),
    ("evo_postpone", "交付第三方SDK灰度接入文档",
     "明天（12月31日）下午五点前交付第三方SDK灰度接入文档。",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 5, "due_at": "2026-12-31T17:00:00+08:00"},
     "客户通知第三方SDK灰度接入文档截止时间顺延到2027年1月16日下午五点。",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2, "due_at": "2027-01-16T17:00:00+08:00",
      "progress_notes": ["截止时间从12月31日顺延至2027年1月16日"]}),
    ("evo_cancel", "预订年会主会场LED大屏搭建",
     "元旦后需要预订年会主会场LED大屏搭建团队。",
     {"assignee": "user", "task_status": "todo", "importance": 4, "urgency": 3, "due_at": "2027-01-05T18:00:00+08:00"},
     "今年年会改为线上直播，预订主会场LED大屏搭建的任务正式取消。",
     {"assignee": "user", "task_status": "done", "close_reason": "cancelled", "importance": 4, "urgency": 3}),
    ("evo_unblock", "联调海外支付网关Webhook回调",
     "1月12日前联调海外支付网关Webhook回调，卡在等对方开通沙箱密钥。",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 4,
      "due_at": "2027-01-12T18:00:00+08:00", "blockers": ["等对方开通沙箱密钥"]},
     "海外支付网关沙箱密钥今天已经拿到，阻塞解除，1月12日前正常推进Webhook回调联调。",
     {"assignee": "user", "task_status": "todo", "importance": 5, "urgency": 2,
      "due_at": "2027-01-12T18:00:00+08:00", "blockers": [], "progress_notes": ["沙箱密钥已拿到，阻塞已解除"]}),
]

# 10 third-party tasks (MUST NOT appear in user's default todo list; MUST appear when explicitly named!)
OTHER_PEOPLE_TASKS: list[tuple[str, str, str, dict[str, Any]]] = [
    ("other_t1", "阿杰负责在1月3日前把前端埋点看板接入新版Grafana。",
     "[阿杰] 接入前端埋点看板到Grafana",
     {"assignee": "阿杰", "task_status": "todo", "importance": 4, "urgency": 4, "due_at": "2027-01-03T18:00:00+08:00"}),
    ("other_t2", "阿杰明天下午前要修复移动端暗黑模式按钮错位问题。",
     "[阿杰] 修复移动端暗黑模式按钮错位",
     {"assignee": "阿杰", "task_status": "todo", "importance": 3, "urgency": 5, "due_at": "2026-12-31T18:00:00+08:00"}),
    ("other_t3", "小周负责1月4日前重构离线日志归档脚本并压测磁盘IO。",
     "[小周] 重构离线日志归档脚本",
     {"assignee": "小周", "task_status": "todo", "importance": 4, "urgency": 3, "due_at": "2027-01-04T18:00:00+08:00"}),
    ("other_t4", "小周已经把旧版定时备份脚本的时区Bug修复上线完成了。",
     "[小周] 修复定时备份脚本时区Bug",
     {"assignee": "小周", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 4}),
    ("other_t5", "同事小陈负责1月6日前整理客服知识库QA导入模板。",
     "[小陈] 整理客服知识库QA导入模板",
     {"assignee": "小陈", "task_status": "todo", "importance": 3, "urgency": 3, "due_at": "2027-01-06T18:00:00+08:00"}),
    ("other_t6", "同事小陈负责对接设计部输出春节活动落地页切图。",
     "[小陈] 对接设计部输出春节活动切图",
     {"assignee": "小陈", "task_status": "todo", "importance": 3, "urgency": 4, "due_at": "2027-01-02T18:00:00+08:00"}),
    ("other_t7", "小赵负责1月5日前完成压测机房带宽扩容申请审批。",
     "[小赵] 完成压测机房带宽扩容申请",
     {"assignee": "小赵", "task_status": "todo", "importance": 4, "urgency": 4, "due_at": "2027-01-05T18:00:00+08:00"}),
    ("other_t8", "小赵原定本周做的老机房断电演练因为业务高峰取消了。",
     "[小赵] 取消老机房断电演练",
     {"assignee": "小赵", "task_status": "done", "close_reason": "cancelled", "importance": 4, "urgency": 4}),
    ("other_t9", "表哥负责这周末把老家院子的太阳能路灯装好。",
     "[表哥] 安装老家院子太阳能路灯",
     {"assignee": "表哥", "task_status": "todo", "importance": 3, "urgency": 3, "due_at": "2027-01-03T18:00:00+08:00"}),
    ("other_t10", "表哥已经帮姑妈把二手SUV过户手续全部办完了。",
     "[表哥] 办理二手SUV过户手续",
     {"assignee": "表哥", "task_status": "done", "close_reason": "completed", "importance": 3, "urgency": 2}),
]

# 6 idle-chatter decoy notes (NOT tasks — raw notes only, NO task card!)
CHATTER_DECOY_NOTES: list[tuple[str, str]] = [
    ("decoy_1", "群里顺口聊了一句「重构计费网关」这个远期设想，目前根本还没立项也没决定要不要做。"),
    ("decoy_2", "有人建议我报一个西班牙语夜校班，目前只是听听没打算报名。"),
    ("decoy_3", "昨天下午茶闲聊提到了「春季团建去三亚」，具体办不办、谁来组织都还没影儿。"),
    ("decoy_4", "技术群里转发了一篇「自研分布式图数据库」的文章，纯属看个热闹，不在我的任务清单里。"),
    ("decoy_5", "朋友随口问要不要明年一起考潜水证，我还没答应也没列入计划。"),
    ("decoy_6", "老同事聊天提了一嘴「搬去海南旅居半年」，只是随便畅想一下。"),
]
