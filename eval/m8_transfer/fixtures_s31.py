"""Transfer space m8_sp_31 (fermentation/bakery lab, explicit fact vs trip/plan, Ye Zhou / Ye Zhouhang)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import mem, note, ver
from eval.m8_transfer.helpers import ev_exact

SID = "m8_sp_31"


def build_space_31() -> dict[str, Any]:
    raw_notes = [
        note("m8_s31_n001", "2022年6月我在台州椒江区常住，负责天然酵种培植。", "2022-06-14T09:00:00+08:00"),
        note("m8_s31_n002", "2025年8月我搬到金华婺城区定居，现在长住金华。", "2025-08-19T10:15:00+08:00"),
        note("m8_s31_n003", "补记旧住处：2020年3月我在温州鹿城区住过一整年。", "2020-03-11T10:00:00+08:00", created_at="2026-04-12T09:30:00+08:00"),
        note("m8_s31_n004", "2021年11月我加入瓯江发酵工坊担任酵种技术员。", "2021-11-06T09:00:00+08:00"),
        note("m8_s31_n005", "2025年9月起我加入婺州麦田烘焙实验室担任酸面团研发主厨。", "2025-09-04T14:00:00+08:00"),
        note("m8_s31_n006", "2026年6月10日我短期出差去丽水考察山茶油古法榨坊三天，带回两桶冷榨油样。", "2026-06-10T18:00:00+08:00"),
        note("m8_s31_n007", "烘烤欧包我习惯采用十二小时低温冷藏发酵，但赶午市加单时会改用恒温醒发箱快发。", "2026-01-16T08:30:00+08:00"),
        note("m8_s31_n008", "研磨全麦粉偏好石磨慢速低热研磨，若订单超过五十公斤则改用风冷钢磨机。", "2026-02-11T11:00:00+08:00"),
        note("m8_s31_n009", "面包师叶舟常住义乌稠城街道，主攻法式脆皮长棍。", "2026-01-18T10:20:00+08:00"),
        note("m8_s31_n010", "叶舟烤法棍习惯用石板蒸汽烤箱，但遇梅雨闷热天会把面团含水量减少两成。", "2026-01-19T16:40:00+08:00"),
        note("m8_s31_n011", "精酿麦芽师叶舟航常住湖州吴兴区，专注大麦烘焙发芽。", "2026-02-14T13:00:00+08:00"),
        note("m8_s31_n012", "叶舟航糖化控温偏爱阶梯式浸出法，但酿拉格底发酵温度必须压在十度以内。", "2026-02-15T17:10:00+08:00"),
        note("m8_s31_n013", "12月31日下午五点前我必须交出冬季黑麦酸面团菌群检测表，目前卡在第三方菌落测序报告尚未回传。", "2026-12-27T10:00:00+08:00"),
        note("m8_s31_n014", "发酵间紫外杀菌灯管更换已经在12月15日完工验收。", "2026-12-15T17:20:00+08:00"),
        note("m8_s31_n015", "邓启原定承办的跨年手工面包市集快闪摊位因场地消防整修已取消不办了。", "2026-12-21T11:10:00+08:00"),
        note("m8_s31_n016", "邓启需在2027年1月11日下午四点前核算有机小麦年度采购合同，现在等面粉厂补发农残复检单。", "2026-12-28T13:40:00+08:00"),
        note("m8_s31_n017", "或许明年春天去衢州参加非遗谷物发酵市集，目前行程还没拍板定案。", "2026-12-19T15:00:00+08:00"),
        note("m8_s31_n018", "旧面粉冷库机械门闩编号5183，已经废弃停用。", "2025-03-02T10:00:00+08:00", forgotten=True),
        note("m8_s31_n019", "烘培间那台瑞士螺旋和面机安放在北墙操作台下，购置发票和电机额定功率另存财务室。", "2026-05-08T14:20:00+08:00"),
        note("m8_s31_n020", "新购配送冷藏箱停在东侧装卸区，旧配送车牌浙G719已过户注销。", "2026-07-04T09:50:00+08:00", spans=["旧配送车牌浙G719"]),
        note("m8_s31_n021", "2025年度烘焙工坊食品小作坊临时展销证已于2025年11月15日到期失效。", "2025-04-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e1 = ev_exact(nm, "m8_s31_n001", "2022年6月我在台州椒江区常住")
    e2 = ev_exact(nm, "m8_s31_n002", "2025年8月我搬到金华婺城区定居")
    e3 = ev_exact(nm, "m8_s31_n003", "2020年3月我在温州鹿城区住过一整年")
    e4 = ev_exact(nm, "m8_s31_n004", "2021年11月我加入瓯江发酵工坊担任酵种技术员")
    e5 = ev_exact(nm, "m8_s31_n005", "2025年9月起我加入婺州麦田烘焙实验室担任酸面团研发主厨")

    memories = [
        mem("m8_s31_m001", "semantic", "当前居住地：金华婺城区", "我目前常住在金华婺城区",
            {"subject": "user", "predicate": "residence", "value": "金华婺城区"}, [e3, e1, e2],
            "2025-08-19T10:15:00+08:00", created_at="2022-06-14T09:00:00+08:00", key="user:residence", version=3),
        mem("m8_s31_m002", "semantic", "当前工作单位：婺州麦田烘焙实验室", "我目前在婺州麦田烘焙实验室担任酸面团研发主厨",
            {"subject": "user", "predicate": "workplace", "value": "婺州麦田烘焙实验室", "role": "酸面团研发主厨"}, [e4, e5],
            "2025-09-04T14:00:00+08:00", created_at="2021-11-06T09:00:00+08:00", key="user:workplace", version=2),
        mem("m8_s31_m003", "episodic", "丽水考察山茶油古法榨坊三天", "2026-06-10短期出差去丽水考察山茶油古法榨坊三天，带回两桶冷榨油样",
            {"subject": "user", "event_summary": "短期出差考察山茶油古法榨坊", "location": "丽水", "outcome": "带回两桶冷榨油样"},
            [ev_exact(nm, "m8_s31_n006", "2026年6月10日我短期出差去丽水考察山茶油古法榨坊三天，带回两桶冷榨油样")],
            "2026-06-10T18:00:00+08:00", key="ep:lishui_oil_trip"),
        mem("m8_s31_m004", "preference", "欧包发酵工艺偏好", "烘烤欧包习惯十二小时低温冷藏发酵，赶午市加单改用恒温醒发箱快发",
            {"subject": "user", "target": "十二小时低温冷藏发酵", "polarity": "positive", "attitude": "习惯采用",
             "conditions": ["烘烤欧包时"], "exceptions": ["赶午市加单时改用恒温醒发箱快发"]},
            [ev_exact(nm, "m8_s31_n007", "烘烤欧包我习惯采用十二小时低温冷藏发酵，但赶午市加单时会改用恒温醒发箱快发")],
            "2026-01-16T08:30:00+08:00", key="user:pref:ferment"),
        mem("m8_s31_m005", "preference", "全麦粉研磨方式偏好", "研磨全麦粉偏好石磨慢速低热研磨，订单超五十公斤改用风冷钢磨机",
            {"subject": "user", "target": "石磨慢速低热研磨", "polarity": "positive", "attitude": "偏好",
             "conditions": ["研磨全麦粉时"], "exceptions": ["订单超过五十公斤改用风冷钢磨机"]},
            [ev_exact(nm, "m8_s31_n008", "研磨全麦粉偏好石磨慢速低热研磨，若订单超过五十公斤则改用风冷钢磨机")],
            "2026-02-11T11:00:00+08:00", key="user:pref:milling"),
        mem("m8_s31_m006", "semantic", "叶舟居住地与职务", "叶舟常住义乌稠城街道，是主攻法式脆皮长棍的面包师",
            {"subject": "叶舟", "predicate": "residence", "value": "义乌稠城街道", "role": "面包师（法式脆皮长棍）"},
            [ev_exact(nm, "m8_s31_n009", "面包师叶舟常住义乌稠城街道，主攻法式脆皮长棍")], "2026-01-18T10:20:00+08:00", key="yezhou:profile"),
        mem("m8_s31_m007", "preference", "叶舟法棍烘烤习惯", "叶舟烤法棍习惯用石板蒸汽烤箱，梅雨闷热天减两成含水量",
            {"subject": "叶舟", "target": "石板蒸汽烤箱", "polarity": "positive", "attitude": "习惯用",
             "conditions": ["烤法棍时"], "exceptions": ["遇梅雨闷热天把面团含水量减少两成"]},
            [ev_exact(nm, "m8_s31_n010", "叶舟烤法棍习惯用石板蒸汽烤箱，但遇梅雨闷热天会把面团含水量减少两成")],
            "2026-01-19T16:40:00+08:00", key="yezhou:pref:baguette"),
        mem("m8_s31_m008", "semantic", "叶舟航居住地与职务", "叶舟航常住湖州吴兴区，是专注大麦烘焙发芽的精酿麦芽师",
            {"subject": "叶舟航", "predicate": "residence", "value": "湖州吴兴区", "role": "精酿麦芽师（大麦烘焙发芽）"},
            [ev_exact(nm, "m8_s31_n011", "精酿麦芽师叶舟航常住湖州吴兴区，专注大麦烘焙发芽")], "2026-02-14T13:00:00+08:00", key="yezhouhang:profile"),
        mem("m8_s31_m009", "preference", "叶舟航糖化与发酵控温偏好", "叶舟航糖化控温偏爱阶梯式浸出法，酿拉格底发酵压在十度以内",
            {"subject": "叶舟航", "target": "阶梯式浸出法糖化控温", "polarity": "positive", "attitude": "偏爱",
             "conditions": ["糖化控温时"], "exceptions": ["酿拉格底发酵温度必须压在十度以内"]},
            [ev_exact(nm, "m8_s31_n012", "叶舟航糖化控温偏爱阶梯式浸出法，但酿拉格底发酵温度必须压在十度以内")],
            "2026-02-15T17:10:00+08:00", key="yezhouhang:pref:mash"),
        mem("m8_s31_m010", "task", "提交黑麦酸面团菌群检测表", "12月31日17:00前交出冬季黑麦酸面团菌群检测表，阻塞项为第三方菌落测序报告尚未回传",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T17:00:00+08:00", "due_expression": "12月31日下午五点",
             "blockers": ["第三方菌落测序报告尚未回传"]},
            [ev_exact(nm, "m8_s31_n013", "12月31日下午五点前我必须交出冬季黑麦酸面团菌群检测表，目前卡在第三方菌落测序报告尚未回传")],
            "2026-12-27T10:00:00+08:00", key="task:rye_microbe"),
        mem("m8_s31_m011", "task", "更换发酵间紫外杀菌灯管", "发酵间紫外杀菌灯管更换已完工验收",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s31_n014", "发酵间紫外杀菌灯管更换已经在12月15日完工验收")], "2026-12-15T17:20:00+08:00", key="task:uv_lamp"),
        mem("m8_s31_m012", "task", "承办跨年手工面包市集快闪摊位", "邓启原定承办的跨年手工面包市集快闪摊位因场地消防整修已取消",
            {"assignee": "邓启", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s31_n015", "邓启原定承办的跨年手工面包市集快闪摊位因场地消防整修已取消不办了")], "2026-12-21T11:10:00+08:00", key="task:popup_stall"),
        mem("m8_s31_m013", "task", "核算有机小麦年度采购合同", "邓启需在2027-01-11 16:00前核算有机小麦年度采购合同，等面粉厂补发农残复检单",
            {"assignee": "邓启", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-11T16:00:00+08:00", "due_expression": "2027年1月11日下午四点",
             "blockers": ["等面粉厂补发农残复检单"]},
            [ev_exact(nm, "m8_s31_n016", "邓启需在2027年1月11日下午四点前核算有机小麦年度采购合同，现在等面粉厂补发农残复检单")],
            "2026-12-28T13:40:00+08:00", key="task:wheat_contract"),
        mem("m8_s31_m014", "semantic", "待定衢州非遗市集行程", "或许明年春天去衢州参加非遗谷物发酵市集（未拍板）",
            {"subject": "user", "predicate": "travel_plan", "value": "衢州非遗谷物发酵市集"},
            [ev_exact(nm, "m8_s31_n017", "或许明年春天去衢州参加非遗谷物发酵市集，目前行程还没拍板定案")],
            "2026-12-19T15:00:00+08:00", key="user:quzhou_plan", akind="uncertain"),
        mem("m8_s31_m015", "semantic", "旧面粉冷库机械门闩编号", "旧面粉冷库机械门闩编号5183",
            {"subject": "user", "predicate": "latch_code", "value": "5183"},
            [ev_exact(nm, "m8_s31_n018", "旧面粉冷库机械门闩编号5183")], "2025-03-02T10:00:00+08:00", key="user:old_latch"),
        mem("m8_s31_m016", "semantic", "瑞士螺旋和面机安放位置", "瑞士螺旋和面机安放在北墙操作台下",
            {"subject": "user", "predicate": "mixer_location", "value": "北墙操作台下"},
            [ev_exact(nm, "m8_s31_n019", "瑞士螺旋和面机安放在北墙操作台下")], "2026-05-08T14:20:00+08:00", key="user:mixer_loc"),
        mem("m8_s31_m017", "semantic", "新配送冷藏箱停放位置", "新购配送冷藏箱停在东侧装卸区",
            {"subject": "user", "predicate": "coldbox_location", "value": "东侧装卸区"},
            [ev_exact(nm, "m8_s31_n020", "新购配送冷藏箱停在东侧装卸区")], "2026-07-04T09:50:00+08:00", key="user:coldbox_loc"),
        mem("m8_s31_m018", "semantic", "2025年临时展销证", "2025年度烘焙工坊食品小作坊临时展销证",
            {"subject": "user", "predicate": "fair_permit", "value": "2025临时展销证",
             "valid_from": "2025-04-01T00:00:00+08:00", "valid_until": "2025-11-15T23:59:59+08:00"},
            [ev_exact(nm, "m8_s31_n021", "2025年度烘焙工坊食品小作坊临时展销证已于2025年11月15日到期失效")],
            "2025-04-01T09:00:00+08:00", key="user:fair_2025"),
    ]

    versions = [
        ver("m8_s31_m001", 1, "当前居住地：台州椒江区", "2022年在台州椒江区常住",
            {"subject": "user", "predicate": "residence", "value": "台州椒江区"}, [e1], "2022-06-14T09:00:00+08:00", "created"),
        ver("m8_s31_m001", 2, "当前居住地：金华婺城区", "目前常住在金华婺城区",
            {"subject": "user", "predicate": "residence", "value": "金华婺城区"}, [e1, e2], "2025-08-19T10:15:00+08:00", "moved"),
        ver("m8_s31_m001", 3, "当前居住地：金华婺城区", "目前常住在金华婺城区",
            {"subject": "user", "predicate": "residence", "value": "金华婺城区"}, [e1, e2, e3], "2026-04-12T09:30:00+08:00", "Historical backfill (2020)"),
        ver("m8_s31_m002", 1, "当前工作单位：瓯江发酵工坊", "2021年在瓯江发酵工坊担任酵种技术员",
            {"subject": "user", "predicate": "workplace", "value": "瓯江发酵工坊", "role": "酵种技术员"}, [e4], "2021-11-06T09:00:00+08:00", "created"),
        ver("m8_s31_m002", 2, "当前工作单位：婺州麦田烘焙实验室", "目前在婺州麦田烘焙实验室担任酸面团研发主厨",
            {"subject": "user", "predicate": "workplace", "value": "婺州麦田烘焙实验室", "role": "酸面团研发主厨"}, [e4, e5], "2025-09-04T14:00:00+08:00", "job_change"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
