"""Final holdout space m8_sp_23 (microgrid & traction engineering, lookalike Meng Qing / Meng Qinghe)."""

from __future__ import annotations

from typing import Any

from eval.m8_final.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_23"


def build_space_23() -> dict[str, Any]:
    raw_notes = [
        note("m8_s23_n001", "2020年8月我在南昌红谷滩区常住，参与城轨供电调试。", "2020-08-14T09:00:00+08:00"),
        note("m8_s23_n002", "2024年4月我搬到嘉兴南湖区定居，入职浙北微电网公司担任储能系统工程师。", "2024-04-10T10:00:00+08:00"),
        note("m8_s23_n003", "2022年3月时我习惯每周打室内壁球锻炼体能。", "2022-03-19T19:30:00+08:00"),
        note("m8_s23_n004", "2025年7月起我改成去运河清晨划皮划艇，不过雷暴或河道涨水期会改在家练划船机。", "2025-07-12T06:40:00+08:00"),
        note("m8_s23_n005", "家里收养了一只柯基犬，取名叫芝麻，特别爱追网球。", "2025-09-25T17:30:00+08:00"),
        note("m8_s23_n006", "病历记录我对青霉素类药物过敏，看诊开药前必须主动说明。", "2025-11-02T11:00:00+08:00"),
        note("m8_s23_n007", "牵引变电工程师孟清常住绍兴越城区，负责接触网继电保护。", "2025-12-03T10:00:00+08:00"),
        note("m8_s23_n008", "孟清跨城通勤优先坐城际铁路二等座，但赶早班测试会改乘拼车直达。", "2025-12-04T08:15:00+08:00"),
        note("m8_s23_n009", "电力电子研究员孟清河常住扬州邗江区，主攻碳化硅变流器。", "2026-01-16T14:30:00+08:00"),
        note("m8_s23_n010", "孟清河阅读技术规范偏好用墨水屏平板批注，但画电路原理图必须用双屏台式机。", "2026-01-17T16:40:00+08:00"),
        note("m8_s23_n011", "钟凯必须在12月31日下午三点前校核分布式光伏并网逆变器谐波日志，目前卡在二号配电房录波仪固件待升级。", "2026-12-28T09:10:00+08:00"),
        note("m8_s23_n012", "我自己要在2027年1月6日前归档南湖储能站冬季热失控演练评估表。", "2026-12-27T15:30:00+08:00"),
        note("m8_s23_n013", "充电桩孤岛保护联调测试已经在12月19日全部通过签收了。", "2026-12-19T18:00:00+08:00"),
        note("m8_s23_n014", "钟凯原定组织的跨省高压变电站夜间倒闸观摩因保电等级上调已取消不办了。", "2026-12-23T11:20:00+08:00"),
        note("m8_s23_n015", "2026年5月9日我和孟清河在扬州瘦西湖畔参加十公里龙舟友谊赛并获得团体亚军。", "2026-05-09T16:00:00+08:00"),
        note("m8_s23_n016", "2026年10月21日我在嘉兴乌镇能源论坛发表了园区微电网削峰填谷实战案例。", "2026-10-21T17:10:00+08:00"),
        note("m8_s23_n017", "配电实验室铁柜存着一台福禄克电能质量分析仪，校准证书编号和采购价另存在设备处。", "2026-06-11T10:30:00+08:00"),
        note("m8_s23_n018", "2025年度变电高压试验临时准入证已于2025年12月15日到期失效。", "2025-01-20T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e1 = ev_exact(nm, "m8_s23_n001", "2020年8月我在南昌红谷滩区常住")
    e2 = ev_exact(nm, "m8_s23_n002", "2024年4月我搬到嘉兴南湖区定居")
    e3 = ev_exact(nm, "m8_s23_n003", "2022年3月时我习惯每周打室内壁球锻炼体能")
    e4 = ev_exact(nm, "m8_s23_n004", "2025年7月起我改成去运河清晨划皮划艇，不过雷暴或河道涨水期会改在家练划船机")

    memories = [
        mem("m8_s23_m001", "semantic", "当前居住地：嘉兴南湖区", "我目前常住在嘉兴南湖区",
            {"subject": "user", "predicate": "residence", "value": "嘉兴南湖区"}, [e1, e2],
            "2024-04-10T10:00:00+08:00", created_at="2020-08-14T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s23_m002", "semantic", "当前工作单位：浙北微电网公司", "我目前在浙北微电网公司担任储能系统工程师",
            {"subject": "user", "predicate": "workplace", "value": "浙北微电网公司", "role": "储能系统工程师"},
            [ev_exact(nm, "m8_s23_n002", "入职浙北微电网公司担任储能系统工程师")], "2024-04-10T10:00:00+08:00", key="user:workplace"),
        mem("m8_s23_m003", "preference", "当前运动习惯：运河清晨皮划艇", "清晨去运河划皮划艇，雷暴或河道涨水期改在家练划船机",
            {"subject": "user", "target": "运河清晨划皮划艇", "polarity": "positive", "attitude": "习惯",
             "conditions": ["清晨运动"], "exceptions": ["雷暴或河道涨水期改在家练划船机"]}, [e3, e4],
            "2025-07-12T06:40:00+08:00", created_at="2022-03-19T19:30:00+08:00", key="user:pref:sport", version=2),
        mem("m8_s23_m004", "semantic", "宠物柯基犬芝麻", "家里收养了一只名叫芝麻的柯基犬",
            {"subject": "user", "predicate": "pet", "value": "柯基犬芝麻"},
            [ev_exact(nm, "m8_s23_n005", "家里收养了一只柯基犬，取名叫芝麻")], "2025-09-25T17:30:00+08:00", key="user:pet"),
        mem("m8_s23_m005", "semantic", "青霉素类药物过敏", "我对青霉素类药物过敏，开药前必须主动说明",
            {"subject": "user", "predicate": "allergy", "value": "青霉素类药物过敏"},
            [ev_exact(nm, "m8_s23_n006", "对青霉素类药物过敏，看诊开药前必须主动说明")], "2025-11-02T11:00:00+08:00", key="user:allergy"),
        mem("m8_s23_m006", "semantic", "孟清居住地与职务", "孟清常住绍兴越城区，是负责接触网继电保护的牵引变电工程师",
            {"subject": "孟清", "predicate": "residence", "value": "绍兴越城区", "role": "牵引变电工程师（接触网继电保护）"},
            [ev_exact(nm, "m8_s23_n007", "牵引变电工程师孟清常住绍兴越城区，负责接触网继电保护")], "2025-12-03T10:00:00+08:00", key="mengqing:profile"),
        mem("m8_s23_m007", "preference", "孟清跨城通勤偏好", "孟清跨城通勤优先坐城际铁路二等座，赶早班测试改乘拼车直达",
            {"subject": "孟清", "target": "城际铁路二等座", "polarity": "positive", "attitude": "优先坐",
             "conditions": ["跨城通勤时"], "exceptions": ["赶早班测试改乘拼车直达"]},
            [ev_exact(nm, "m8_s23_n008", "孟清跨城通勤优先坐城际铁路二等座，但赶早班测试会改乘拼车直达")], "2025-12-04T08:15:00+08:00", key="mengqing:pref:commute"),
        mem("m8_s23_m008", "semantic", "孟清河居住地与职务", "孟清河常住扬州邗江区，是主攻碳化硅变流器的电力电子研究员",
            {"subject": "孟清河", "predicate": "residence", "value": "扬州邗江区", "role": "电力电子研究员（碳化硅变流器）"},
            [ev_exact(nm, "m8_s23_n009", "电力电子研究员孟清河常住扬州邗江区，主攻碳化硅变流器")], "2026-01-16T14:30:00+08:00", key="mengqinghe:profile"),
        mem("m8_s23_m009", "preference", "孟清河阅读与绘图工具偏好", "孟清河读技术规范用墨水屏平板批注，画电路原理图必须用双屏台式机",
            {"subject": "孟清河", "target": "墨水屏平板批注规范", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["阅读技术规范时"], "exceptions": ["画电路原理图必须用双屏台式机"]},
            [ev_exact(nm, "m8_s23_n010", "孟清河阅读技术规范偏好用墨水屏平板批注，但画电路原理图必须用双屏台式机")], "2026-01-17T16:40:00+08:00", key="mengqinghe:pref:tools"),
        mem("m8_s23_m010", "task", "校核光伏并网逆变器谐波日志", "钟凯负责12月31日15:00前校核分布式光伏并网逆变器谐波日志，阻塞项为二号配电房录波仪固件待升级",
            {"assignee": "钟凯", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T15:00:00+08:00", "due_expression": "12月31日下午三点",
             "blockers": ["二号配电房录波仪固件待升级"]},
            [ev_exact(nm, "m8_s23_n011", "钟凯必须在12月31日下午三点前校核分布式光伏并网逆变器谐波日志，目前卡在二号配电房录波仪固件待升级")],
            "2026-12-28T09:10:00+08:00", key="task:inverter_harmonic"),
        mem("m8_s23_m011", "task", "归档南湖储能站热失控评估表", "2027年1月6日前归档南湖储能站冬季热失控演练评估表",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-06T18:00:00+08:00", "due_expression": "2027年1月6日"},
            [ev_exact(nm, "m8_s23_n012", "我自己要在2027年1月6日前归档南湖储能站冬季热失控演练评估表")],
            "2026-12-27T15:30:00+08:00", key="task:thermal_drill"),
        mem("m8_s23_m012", "task", "充电桩孤岛保护联调测试", "充电桩孤岛保护联调测试已通过签收完成",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s23_n013", "充电桩孤岛保护联调测试已经在12月19日全部通过签收了")], "2026-12-19T18:00:00+08:00", key="task:islanding_test"),
        mem("m8_s23_m013", "task", "跨省高压变电站夜间倒闸观摩", "钟凯原定组织的跨省高压变电站夜间倒闸观摩因保电等级上调已取消",
            {"assignee": "钟凯", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s23_n014", "钟凯原定组织的跨省高压变电站夜间倒闸观摩因保电等级上调已取消不办了")], "2026-12-23T11:20:00+08:00", key="task:night_switching"),
        mem("m8_s23_m014", "episodic", "扬州瘦西湖十公里龙舟友谊赛亚军", "2026-05-09与孟清河在扬州瘦西湖畔参加十公里龙舟友谊赛获团体亚军",
            {"subject": "user", "event_summary": "十公里龙舟友谊赛", "location": "扬州瘦西湖畔", "outcome": "团体亚军"},
            [ev_exact(nm, "m8_s23_n015", "2026年5月9日我和孟清河在扬州瘦西湖畔参加十公里龙舟友谊赛并获得团体亚军")],
            "2026-05-09T16:00:00+08:00", key="ep:dragon_boat"),
        mem("m8_s23_m015", "episodic", "乌镇能源论坛发表微电网实战案例", "2026-10-21在嘉兴乌镇能源论坛发表园区微电网削峰填谷实战案例",
            {"subject": "user", "event_summary": "园区微电网削峰填谷实战案例分享", "location": "嘉兴乌镇能源论坛", "outcome": "发表实战案例"},
            [ev_exact(nm, "m8_s23_n016", "2026年10月21日我在嘉兴乌镇能源论坛发表了园区微电网削峰填谷实战案例")],
            "2026-10-21T17:10:00+08:00", key="ep:wuzhen_forum"),
        mem("m8_s23_m016", "semantic", "电能质量分析仪存放位置", "福禄克电能质量分析仪存放在配电实验室铁柜",
            {"subject": "user", "predicate": "meter_location", "value": "配电实验室铁柜"},
            [ev_exact(nm, "m8_s23_n017", "配电实验室铁柜存着一台福禄克电能质量分析仪")], "2026-06-11T10:30:00+08:00", key="user:fluke_loc"),
        mem("m8_s23_m017", "semantic", "2025年高压试验临时准入证", "2025年度变电高压试验临时准入证",
            {"subject": "user", "predicate": "hv_permit", "value": "2025高压试验临时准入证",
             "valid_from": "2025-01-20T00:00:00+08:00", "valid_until": "2025-12-15T23:59:59+08:00"},
            [ev_exact(nm, "m8_s23_n018", "2025年度变电高压试验临时准入证已于2025年12月15日到期失效")],
            "2025-01-20T09:00:00+08:00", key="user:hv_permit_2025"),
    ]

    versions = [
        ver("m8_s23_m001", 1, "当前居住地：南昌红谷滩区", "2020年在南昌红谷滩区常住",
            {"subject": "user", "predicate": "residence", "value": "南昌红谷滩区"}, [e1], "2020-08-14T09:00:00+08:00", "created"),
        ver("m8_s23_m001", 2, "当前居住地：嘉兴南湖区", "目前常住在嘉兴南湖区",
            {"subject": "user", "predicate": "residence", "value": "嘉兴南湖区"}, [e1, e2], "2024-04-10T10:00:00+08:00", "moved"),
        ver("m8_s23_m003", 1, "运动习惯：室内壁球", "2022年习惯每周打室内壁球锻炼体能",
            {"subject": "user", "target": "室内壁球", "polarity": "positive", "attitude": "习惯"}, [e3], "2022-03-19T19:30:00+08:00", "created"),
        ver("m8_s23_m003", 2, "当前运动习惯：运河清晨皮划艇", "清晨去运河划皮划艇，雷暴或河道涨水期改在家练划船机",
            {"subject": "user", "target": "运河清晨划皮划艇", "polarity": "positive", "attitude": "习惯",
             "conditions": ["清晨运动"], "exceptions": ["雷暴或河道涨水期改在家练划船机"]}, [e3, e4], "2025-07-12T06:40:00+08:00", "sport_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
