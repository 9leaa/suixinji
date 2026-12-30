"""Space m8_sp_03 synthetic Chinese fixture (residence/habit history, studio tasks, invalidated card, distractors)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import ev, mem, note, ver

SID = "m8_sp_03"


def build_space_03() -> dict[str, Any]:
    raw_notes = [
        note("m8_s03_n001", "2022年我在合肥蜀山区租房读研。", "2022-09-10T10:00:00+08:00"),
        note("m8_s03_n002", "2025年7月毕业后我搬到长沙岳麓区常住，开了独立插画工作室。", "2025-07-15T11:00:00+08:00"),
        note("m8_s03_n003", "以前2023年我习惯每天早上六点去操场晨跑。", "2023-05-06T07:00:00+08:00"),
        note("m8_s03_n004", "2026年3月起我改成每周三和周六晚上去恒温泳池夜游，生理期或感冒时暂停。", "2026-03-18T21:00:00+08:00"),
        note("m8_s03_n005", "画商业稿时我习惯用数位屏配合暖光台灯，但外出写生只带水彩本和针管笔。", "2026-04-02T14:30:00+08:00"),
        note("m8_s03_n006", "合伙人苏晴常住长沙开福区，负责商务洽谈和版税结算。", "2025-08-01T10:00:00+08:00"),
        note("m8_s03_n007", "苏晴吃火锅只点菌汤清汤锅底，绝对不吃辣和花椒。", "2025-09-09T19:00:00+08:00"),
        note("m8_s03_n008", "同学高远常住西安雁塔区，在文物研究所做数字化修复。", "2025-11-12T15:00:00+08:00"),
        note("m8_s03_n009", "高远挑耳机只买有线开放式监听耳机，拒绝蓝牙降噪款。", "2025-11-13T16:20:00+08:00"),
        note("m8_s03_n010", "实习生方静负责在12月30日下午四点前导出绘本印刷PDF样稿，目前缺封面烫金工艺参数。", "2026-12-27T11:00:00+08:00"),
        note("m8_s03_n011", "我自己要在2027年1月5日前寄出新年明信片礼盒给十位老客户。", "2026-12-28T10:00:00+08:00"),
        note("m8_s03_n012", "给出版社补寄著作权授权书这件事已经在12月18日办妥寄出了。", "2026-12-18T16:00:00+08:00"),
        note("m8_s03_n013", "原计划申请春季文创市集摊位，因为档期和巡展冲突已经放弃不报了。", "2026-12-12T14:00:00+08:00"),
        note("m8_s03_n014", "2026年10月14日我和苏晴在长沙梅溪湖艺术馆举办了秋季插画联展，首日到场三百二十人。", "2026-10-14T20:00:00+08:00"),
        note("m8_s03_n015", "2026年6月28日去西安博物院找高远参观了唐代壁画数字化复原展。", "2026-06-28T17:30:00+08:00"),
        note("m8_s03_n016", "工作室那台爱普生大幅面打印机放在北侧窗边，保修卡还没整理。", "2026-09-03T13:00:00+08:00"),
        note("m8_s03_n017", "旧版报价单模板已作废停用，不再沿用。", "2025-10-01T09:00:00+08:00"),
    ]

    e_n1 = ev("m8_s03_n001", "2022年我在合肥蜀山区租房读研")
    e_n2 = ev("m8_s03_n002", "2025年7月毕业后我搬到长沙岳麓区常住")
    e_n3 = ev("m8_s03_n003", "2023年我习惯每天早上六点去操场晨跑")
    e_n4 = ev("m8_s03_n004", "2026年3月起我改成每周三和周六晚上去恒温泳池夜游，生理期或感冒时暂停")

    memories = [
        mem("m8_s03_m001", "semantic", "当前居住地：长沙岳麓区", "我目前常住在长沙岳麓区",
            {"subject": "user", "predicate": "residence", "value": "长沙岳麓区"},
            [e_n1, e_n2], "2025-07-15T11:00:00+08:00", created_at="2022-09-10T10:00:00+08:00",
            key="user:residence", version=2),
        mem("m8_s03_m002", "semantic", "当前工作单位：独立插画工作室", "我在长沙经营独立插画工作室",
            {"subject": "user", "predicate": "workplace", "value": "独立插画工作室"},
            [ev("m8_s03_n002", "开了独立插画工作室")], "2025-07-15T11:00:00+08:00", key="user:workplace"),
        mem("m8_s03_m003", "preference", "运动习惯：每周三周六夜游", "每周三和周六晚上去恒温泳池夜游，生理期或感冒时暂停",
            {"subject": "user", "target": "恒温泳池夜游", "polarity": "positive", "attitude": "习惯",
             "conditions": ["每周三和周六晚上"], "exceptions": ["生理期或感冒时暂停"]},
            [e_n3, e_n4], "2026-03-18T21:00:00+08:00", created_at="2023-05-06T07:00:00+08:00",
            key="user:pref:exercise", version=2),
        mem("m8_s03_m004", "preference", "绘画工具偏好", "画商业稿用数位屏配暖光台灯，外出写生只带水彩本和针管笔",
            {"subject": "user", "target": "数位屏配暖光台灯", "polarity": "positive", "attitude": "习惯用",
             "conditions": ["画商业稿时"], "exceptions": ["外出写生只带水彩本和针管笔"]},
            [ev("m8_s03_n005", "画商业稿时我习惯用数位屏配合暖光台灯，但外出写生只带水彩本和针管笔")],
            "2026-04-02T14:30:00+08:00", key="user:pref:drawing"),
        mem("m8_s03_m005", "semantic", "苏晴居住地与职责", "苏晴常住长沙开福区，负责商务洽谈和版税结算",
            {"subject": "苏晴", "predicate": "residence", "value": "长沙开福区", "role": "商务洽谈与版税结算"},
            [ev("m8_s03_n006", "合伙人苏晴常住长沙开福区，负责商务洽谈和版税结算")], "2025-08-01T10:00:00+08:00", key="suqing:profile"),
        mem("m8_s03_m006", "preference", "苏晴火锅口味偏好", "苏晴吃火锅只点菌汤清汤锅底，不吃辣和花椒",
            {"subject": "苏晴", "target": "菌汤清汤锅底", "polarity": "positive", "attitude": "只点",
             "conditions": ["吃火锅时"], "exceptions": ["不吃辣和花椒"]},
            [ev("m8_s03_n007", "苏晴吃火锅只点菌汤清汤锅底，绝对不吃辣和花椒")], "2025-09-09T19:00:00+08:00", key="suqing:pref:hotpot"),
        mem("m8_s03_m007", "semantic", "高远居住地与工作", "高远常住西安雁塔区，在文物研究所做数字化修复",
            {"subject": "高远", "predicate": "residence", "value": "西安雁塔区", "role": "文物数字化修复"},
            [ev("m8_s03_n008", "同学高远常住西安雁塔区，在文物研究所做数字化修复")], "2025-11-12T15:00:00+08:00", key="gaoyuan:profile"),
        mem("m8_s03_m008", "preference", "高远耳机偏好", "高远只买有线开放式监听耳机，拒绝蓝牙降噪款",
            {"subject": "高远", "target": "有线开放式监听耳机", "polarity": "positive", "attitude": "只买",
             "conditions": ["挑耳机时"], "exceptions": ["拒绝蓝牙降噪款"]},
            [ev("m8_s03_n009", "高远挑耳机只买有线开放式监听耳机，拒绝蓝牙降噪款")], "2025-11-13T16:20:00+08:00", key="gaoyuan:pref:headphone"),
        mem("m8_s03_m009", "task", "导出绘本印刷PDF样稿", "方静负责12月30日16:00前导出绘本印刷PDF样稿，缺封面烫金工艺参数",
            {"assignee": "方静", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T16:00:00+08:00", "due_expression": "12月30日下午四点",
             "blockers": ["缺封面烫金工艺参数"]},
            [ev("m8_s03_n010", "实习生方静负责在12月30日下午四点前导出绘本印刷PDF样稿，目前缺封面烫金工艺参数")],
            "2026-12-27T11:00:00+08:00", key="task:pdf_proof"),
        mem("m8_s03_m010", "task", "寄出新年明信片礼盒", "2027年1月5日前寄出新年明信片礼盒给十位老客户",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-05T18:00:00+08:00", "due_expression": "2027年1月5日"},
            [ev("m8_s03_n011", "我自己要在2027年1月5日前寄出新年明信片礼盒给十位老客户")],
            "2026-12-28T10:00:00+08:00", key="task:newyear_cards"),
        mem("m8_s03_m011", "task", "补寄著作权授权书", "给出版社补寄著作权授权书已于12月18日寄出完成",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3,
             "quadrant": "Q2_schedule"},
            [ev("m8_s03_n012", "给出版社补寄著作权授权书这件事已经在12月18日办妥寄出了")],
            "2026-12-18T16:00:00+08:00", key="task:copyright_auth"),
        mem("m8_s03_m012", "task", "申请春季文创市集摊位", "春季文创市集摊位申请因与巡展冲突已放弃",
            {"assignee": "self", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2,
             "quadrant": "Q4_eliminate"},
            [ev("m8_s03_n013", "原计划申请春季文创市集摊位，因为档期和巡展冲突已经放弃不报了")],
            "2026-12-12T14:00:00+08:00", key="task:spring_market"),
        mem("m8_s03_m013", "episodic", "梅溪湖艺术馆秋季插画联展", "2026-10-14与苏晴在长沙梅溪湖艺术馆举办秋季插画联展，首日320人",
            {"subject": "user", "event_summary": "秋季插画联展", "location": "长沙梅溪湖艺术馆", "outcome": "首日到场320人"},
            [ev("m8_s03_n014", "2026年10月14日我和苏晴在长沙梅溪湖艺术馆举办了秋季插画联展，首日到场三百二十人")],
            "2026-10-14T20:00:00+08:00", key="ep:autumn_exhibition"),
        mem("m8_s03_m014", "episodic", "西安博物院唐代壁画复原展", "2026-06-28在西安博物院与高远参观唐代壁画数字化复原展",
            {"subject": "user", "event_summary": "唐代壁画数字化复原展", "location": "西安博物院", "outcome": "完成参观"},
            [ev("m8_s03_n015", "2026年6月28日去西安博物院找高远参观了唐代壁画数字化复原展")],
            "2026-06-28T17:30:00+08:00", key="ep:xian_mural"),
        mem("m8_s03_m015", "semantic", "工作室大幅面打印机位置", "爱普生大幅面打印机放在北侧窗边",
            {"subject": "user", "predicate": "equipment_location", "value": "北侧窗边"},
            [ev("m8_s03_n016", "爱普生大幅面打印机放在北侧窗边")], "2026-09-03T13:00:00+08:00", key="user:printer_loc"),
        mem("m8_s03_m016", "semantic", "废弃旧报价单模板", "旧版报价单模板单价三百元每张（已作废）",
            {"subject": "user", "predicate": "quote_template", "value": "旧版三百元"},
            [ev("m8_s03_n017", "旧版报价单模板已作废停用")], "2025-10-01T09:00:00+08:00",
            key="user:old_quote", status="invalidated"),
    ]

    versions = [
        ver("m8_s03_m001", 1, "当前居住地：合肥蜀山区", "2022年在合肥蜀山区租房读研",
            {"subject": "user", "predicate": "residence", "value": "合肥蜀山区"}, [e_n1], "2022-09-10T10:00:00+08:00", "created"),
        ver("m8_s03_m001", 2, "当前居住地：长沙岳麓区", "目前常住在长沙岳麓区",
            {"subject": "user", "predicate": "residence", "value": "长沙岳麓区"}, [e_n1, e_n2], "2025-07-15T11:00:00+08:00", "moved"),
        ver("m8_s03_m003", 1, "运动习惯：早上六点晨跑", "习惯每天早上六点去操场晨跑",
            {"subject": "user", "target": "操场晨跑", "polarity": "positive", "attitude": "习惯"},
            [e_n3], "2023-05-06T07:00:00+08:00", "created"),
        ver("m8_s03_m003", 2, "运动习惯：每周三周六夜游", "每周三和周六晚上去恒温泳池夜游，生理期或感冒时暂停",
            {"subject": "user", "target": "恒温泳池夜游", "polarity": "positive", "attitude": "习惯",
             "conditions": ["每周三和周六晚上"], "exceptions": ["生理期或感冒时暂停"]},
            [e_n3, e_n4], "2026-03-18T21:00:00+08:00", "habit_changed"),
    ]

    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
