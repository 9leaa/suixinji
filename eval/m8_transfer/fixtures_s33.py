"""Transfer space m8_sp_33 (underwater archaeology, woodwind tuning, Qiao Mu / Qiao Musen)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import mem, note, ver
from eval.m8_transfer.helpers import ev_exact

SID = "m8_sp_33"


def build_space_33() -> dict[str, Any]:
    raw_notes = [
        note("m8_s33_n001", "2020年2月我在海口美兰区常住，跟进近海测绘项目。", "2020-02-12T09:00:00+08:00"),
        note("m8_s33_n002", "2024年3月我搬到三亚天涯区定居，在南海沉船保护中心担任水下声呐测绘师。", "2024-03-18T10:00:00+08:00"),
        note("m8_s33_n003", "2021年6月时我业余热衷古籍线装修复，常练习浆糊托裱。", "2021-06-11T19:00:00+08:00"),
        note("m8_s33_n004", "2025年4月起我业余改做木管乐器单簧管调修，不过湿度超过百分之七十五时停调木管改换金属按键垫片。", "2025-04-15T20:10:00+08:00"),
        note("m8_s33_n005", "家里鱼缸养了两只斗鱼，蓝尾的叫靛青，红鳍的叫赤焰。", "2025-10-09T18:00:00+08:00"),
        note("m8_s33_n006", "皮肤检测确认我对乳胶手套接触性过敏，出海检修必须改戴丁腈手套。", "2025-11-18T11:30:00+08:00"),
        note("m8_s33_n007", "2026年5月22日我乘科考船赴北海涠洲岛潜测珊瑚礁五天，完成三处海床基线布设。", "2026-05-22T17:40:00+08:00"),
        note("m8_s33_n008", "海洋生态师乔木常住汕头龙湖区，负责礁盘幼鱼群落监测。", "2025-12-08T10:00:00+08:00"),
        note("m8_s33_n009", "乔木潜水巡礁偏爱穿五毫米湿式防寒服，但浅滩高温水域改穿三毫米短袖水母衣。", "2025-12-09T14:20:00+08:00"),
        note("m8_s33_n010", "水声工程师乔木森常住惠州惠城区，主攻多波束换能器标定。", "2026-01-21T15:00:00+08:00"),
        note("m8_s33_n011", "乔木森测声呐频响坚持在消声水池校准，但出海临检只用便携式标准水听器。", "2026-01-22T16:30:00+08:00"),
        note("m8_s33_n012", "魏平必须在12月31日下午四点前提交古沉船木质构件含水率检测表，目前卡在真空冷冻干燥箱温控模块待换。", "2026-12-28T09:20:00+08:00"),
        note("m8_s33_n013", "我自己要在2027年1月8日前寄出乌木单簧管音孔校准样管给乐器工坊。", "2026-12-27T16:10:00+08:00"),
        note("m8_s33_n014", "侧扫声呐缆绳防水接头耐压测试已经在12月18日全部验收通过。", "2026-12-18T17:50:00+08:00"),
        note("m8_s33_n015", "魏平原定组织的西沙深潜打捞模拟演练因季风大浪已正式取消不办了。", "2026-12-22T11:30:00+08:00"),
        note("m8_s33_n016", "2026年10月16日我和乔木森在惠州大亚湾水声靶场完成新型低频换能器海试并顺利达标。", "2026-10-16T18:20:00+08:00"),
        note("m8_s33_n017", "库房防潮柜存着一套水下微距光学镜头组，购买单价和保修卡号由装备室存档。", "2026-06-14T10:30:00+08:00"),
        note("m8_s33_n018", "2025年度海域水下考古临时作业证已于2025年12月10日到期失效。", "2025-01-15T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e1 = ev_exact(nm, "m8_s33_n001", "2020年2月我在海口美兰区常住")
    e2 = ev_exact(nm, "m8_s33_n002", "2024年3月我搬到三亚天涯区定居")
    e3 = ev_exact(nm, "m8_s33_n003", "2021年6月时我业余热衷古籍线装修复")
    e4 = ev_exact(nm, "m8_s33_n004", "2025年4月起我业余改做木管乐器单簧管调修，不过湿度超过百分之七十五时停调木管改换金属按键垫片")

    memories = [
        mem("m8_s33_m001", "semantic", "当前居住地：三亚天涯区", "我目前常住在三亚天涯区",
            {"subject": "user", "predicate": "residence", "value": "三亚天涯区"}, [e1, e2],
            "2024-03-18T10:00:00+08:00", created_at="2020-02-12T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s33_m002", "semantic", "当前工作单位：南海沉船保护中心", "我目前在南海沉船保护中心担任水下声呐测绘师",
            {"subject": "user", "predicate": "workplace", "value": "南海沉船保护中心", "role": "水下声呐测绘师"},
            [ev_exact(nm, "m8_s33_n002", "在南海沉船保护中心担任水下声呐测绘师")], "2024-03-18T10:00:00+08:00", key="user:workplace"),
        mem("m8_s33_m003", "preference", "当前业余爱好：单簧管调修", "业余做木管乐器单簧管调修，湿度超百分之七十五停调木管改换金属按键垫片",
            {"subject": "user", "target": "木管乐器单簧管调修", "polarity": "positive", "attitude": "喜欢做",
             "conditions": ["业余时间"], "exceptions": ["湿度超过百分之七十五时停调木管改换金属按键垫片"]}, [e3, e4],
            "2025-04-15T20:10:00+08:00", created_at="2021-06-11T19:00:00+08:00", key="user:pref:hobby", version=2),
        mem("m8_s33_m004", "semantic", "观赏斗鱼靛青与赤焰", "家里鱼缸养了两只斗鱼，蓝尾叫靛青，红鳍叫赤焰",
            {"subject": "user", "predicate": "pet", "value": "斗鱼靛青和赤焰"},
            [ev_exact(nm, "m8_s33_n005", "家里鱼缸养了两只斗鱼，蓝尾的叫靛青，红鳍的叫赤焰")], "2025-10-09T18:00:00+08:00", key="user:pet"),
        mem("m8_s33_m005", "semantic", "乳胶手套过敏与防护", "我对乳胶手套接触性过敏，出海检修必须改戴丁腈手套",
            {"subject": "user", "predicate": "allergy", "value": "乳胶手套接触性过敏（改戴丁腈手套）"},
            [ev_exact(nm, "m8_s33_n006", "对乳胶手套接触性过敏，出海检修必须改戴丁腈手套")], "2025-11-18T11:30:00+08:00", key="user:allergy"),
        mem("m8_s33_m006", "episodic", "北海涠洲岛珊瑚礁潜测五天", "2026-05-22乘科考船赴北海涠洲岛潜测珊瑚礁五天，完成三处海床基线布设",
            {"subject": "user", "event_summary": "北海涠洲岛珊瑚礁潜测", "location": "北海涠洲岛", "outcome": "完成三处海床基线布设"},
            [ev_exact(nm, "m8_s33_n007", "2026年5月22日我乘科考船赴北海涠洲岛潜测珊瑚礁五天，完成三处海床基线布设")],
            "2026-05-22T17:40:00+08:00", key="ep:weizhou_reef"),
        mem("m8_s33_m007", "semantic", "乔木居住地与职务", "乔木常住汕头龙湖区，是负责礁盘幼鱼群落监测的海洋生态师",
            {"subject": "乔木", "predicate": "residence", "value": "汕头龙湖区", "role": "海洋生态师（礁盘幼鱼群落监测）"},
            [ev_exact(nm, "m8_s33_n008", "海洋生态师乔木常住汕头龙湖区，负责礁盘幼鱼群落监测")], "2025-12-08T10:00:00+08:00", key="qiaomu:profile"),
        mem("m8_s33_m008", "preference", "乔木潜水服选择习惯", "乔木潜水巡礁偏爱穿五毫米湿式防寒服，浅滩高温水域改穿三毫米短袖水母衣",
            {"subject": "乔木", "target": "五毫米湿式防寒服", "polarity": "positive", "attitude": "偏爱穿",
             "conditions": ["潜水巡礁时"], "exceptions": ["浅滩高温水域改穿三毫米短袖水母衣"]},
            [ev_exact(nm, "m8_s33_n009", "乔木潜水巡礁偏爱穿五毫米湿式防寒服，但浅滩高温水域改穿三毫米短袖水母衣")], "2025-12-09T14:20:00+08:00", key="qiaomu:pref:suit"),
        mem("m8_s33_m009", "semantic", "乔木森居住地与职务", "乔木森常住惠州惠城区，是主攻多波束换能器标定的水声工程师",
            {"subject": "乔木森", "predicate": "residence", "value": "惠州惠城区", "role": "水声工程师（多波束换能器标定）"},
            [ev_exact(nm, "m8_s33_n010", "水声工程师乔木森常住惠州惠城区，主攻多波束换能器标定")], "2026-01-21T15:00:00+08:00", key="qiaomusen:profile"),
        mem("m8_s33_m010", "preference", "乔木森声呐校准习惯", "乔木森测声呐频响坚持在消声水池校准，出海临检只用便携式标准水听器",
            {"subject": "乔木森", "target": "消声水池校准声呐频响", "polarity": "positive", "attitude": "坚持在",
             "conditions": ["测声呐频响时"], "exceptions": ["出海临检只用便携式标准水听器"]},
            [ev_exact(nm, "m8_s33_n011", "乔木森测声呐频响坚持在消声水池校准，但出海临检只用便携式标准水听器")], "2026-01-22T16:30:00+08:00", key="qiaomusen:pref:sonar"),
        mem("m8_s33_m011", "task", "提交沉船木质构件含水率检测表", "魏平负责12月31日16:00前提交古沉船木质构件含水率检测表，阻塞项为真空冷冻干燥箱温控模块待换",
            {"assignee": "魏平", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T16:00:00+08:00", "due_expression": "12月31日下午四点",
             "blockers": ["真空冷冻干燥箱温控模块待换"]},
            [ev_exact(nm, "m8_s33_n012", "魏平必须在12月31日下午四点前提交古沉船木质构件含水率检测表，目前卡在真空冷冻干燥箱温控模块待换")],
            "2026-12-28T09:20:00+08:00", key="task:wreck_moisture"),
        mem("m8_s33_m012", "task", "寄出乌木单簧管校准样管", "2027年1月8日前寄出乌木单簧管音孔校准样管给乐器工坊",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-08T18:00:00+08:00", "due_expression": "2027年1月8日"},
            [ev_exact(nm, "m8_s33_n013", "我自己要在2027年1月8日前寄出乌木单簧管音孔校准样管给乐器工坊")],
            "2026-12-27T16:10:00+08:00", key="task:clarinet_sample"),
        mem("m8_s33_m013", "task", "声呐缆绳防水接头耐压测试", "侧扫声呐缆绳防水接头耐压测试已验收通过",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s33_n014", "侧扫声呐缆绳防水接头耐压测试已经在12月18日全部验收通过")], "2026-12-18T17:50:00+08:00", key="task:cable_pressure"),
        mem("m8_s33_m014", "task", "西沙深潜打捞模拟演练", "魏平原定组织的西沙深潜打捞模拟演练因季风大浪已取消",
            {"assignee": "魏平", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s33_n015", "魏平原定组织的西沙深潜打捞模拟演练因季风大浪已正式取消不办了")], "2026-12-22T11:30:00+08:00", key="task:xisha_drill"),
        mem("m8_s33_m015", "episodic", "大亚湾低频换能器海试达标", "2026-10-16与乔木森在惠州大亚湾水声靶场完成新型低频换能器海试达标",
            {"subject": "user", "event_summary": "大亚湾水声靶场新型低频换能器海试", "location": "惠州大亚湾水声靶场", "outcome": "顺利达标"},
            [ev_exact(nm, "m8_s33_n016", "2026年10月16日我和乔木森在惠州大亚湾水声靶场完成新型低频换能器海试并顺利达标")],
            "2026-10-16T18:20:00+08:00", key="ep:dayawan_trial"),
        mem("m8_s33_m016", "semantic", "水下微距光学镜头组存放位置", "水下微距光学镜头组存放在库房防潮柜",
            {"subject": "user", "predicate": "lens_location", "value": "库房防潮柜"},
            [ev_exact(nm, "m8_s33_n017", "库房防潮柜存着一套水下微距光学镜头组")], "2026-06-14T10:30:00+08:00", key="user:macro_lens"),
        mem("m8_s33_m017", "semantic", "2025年水下考古临时作业证", "2025年度海域水下考古临时作业证",
            {"subject": "user", "predicate": "dive_permit", "value": "2025水下考古临时作业证",
             "valid_from": "2025-01-15T00:00:00+08:00", "valid_until": "2025-12-10T23:59:59+08:00"},
            [ev_exact(nm, "m8_s33_n018", "2025年度海域水下考古临时作业证已于2025年12月10日到期失效")],
            "2025-01-15T09:00:00+08:00", key="user:dive_permit_2025"),
    ]

    versions = [
        ver("m8_s33_m001", 1, "当前居住地：海口美兰区", "2020年在海口美兰区常住",
            {"subject": "user", "predicate": "residence", "value": "海口美兰区"}, [e1], "2020-02-12T09:00:00+08:00", "created"),
        ver("m8_s33_m001", 2, "当前居住地：三亚天涯区", "目前常住在三亚天涯区",
            {"subject": "user", "predicate": "residence", "value": "三亚天涯区"}, [e1, e2], "2024-03-18T10:00:00+08:00", "moved"),
        ver("m8_s33_m003", 1, "业余爱好：古籍线装修复", "2021年业余热衷古籍线装修复",
            {"subject": "user", "target": "古籍线装修复", "polarity": "positive", "attitude": "热衷"}, [e3], "2021-06-11T19:00:00+08:00", "created"),
        ver("m8_s33_m003", 2, "当前业余爱好：单簧管调修", "业余做木管乐器单簧管调修，湿度超百分之七十五停调木管改换金属按键垫片",
            {"subject": "user", "target": "木管乐器单簧管调修", "polarity": "positive", "attitude": "喜欢做",
             "conditions": ["业余时间"], "exceptions": ["湿度超过百分之七十五时停调木管改换金属按键垫片"]}, [e3, e4], "2025-04-15T20:10:00+08:00", "hobby_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
