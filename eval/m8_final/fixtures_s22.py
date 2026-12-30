"""Final holdout space m8_sp_22 (heritage restoration, mirror Song Ning, lookalike Cheng Feng / Cheng Fengyun)."""

from __future__ import annotations

from typing import Any

from eval.m8_final.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_22"


def build_space_22() -> dict[str, Any]:
    raw_notes = [
        note("m8_s22_n001", "2024年6月起我常住在太原迎泽区，走路去院里只要十分钟。", "2024-06-12T09:00:00+08:00"),
        note("m8_s22_n002", "2021年7月我在郑州古建营造社担任测绘助理。", "2021-07-08T10:00:00+08:00"),
        note("m8_s22_n003", "2025年2月我转入晋韵古建院担任木构修缮师。", "2025-02-18T10:30:00+08:00"),
        note("m8_s22_n004", "2021年11月时我业余痴迷手工皮具缝制，常做植鞣革卡包。", "2021-11-05T19:00:00+08:00"),
        note("m8_s22_n005", "2024年9月起我业余改学机械古董钟表修复，但眼睛干涩疲劳时暂停装拆游丝改听历史评书。", "2024-09-22T20:15:00+08:00"),
        note("m8_s22_n006", "壁画颜料修复师宋宁常住洛阳涧西区，专研矿物颜料加固。", "2025-10-14T11:00:00+08:00"),
        note("m8_s22_n007", "宋宁午休习惯在静室闭目打坐二十分钟，但不喝任何含咖啡因饮品。", "2025-10-15T13:20:00+08:00"),
        note("m8_s22_n008", "石刻保护师程风常住大同平城区，负责砂岩风化治理。", "2026-01-19T10:00:00+08:00"),
        note("m8_s22_n009", "程风做现场碑刻拓片偏好宣纸配松烟墨，但遇四级以上大风改用三维光学扫描。", "2026-01-20T15:30:00+08:00"),
        note("m8_s22_n010", "展陈灯光师程风云常住石家庄长安区，负责博物馆展柜配光。", "2026-02-07T14:00:00+08:00"),
        note("m8_s22_n011", "程风云展柜布光坚持用低紫外暖白光，但书画特展照度必须压在五十勒克斯以下。", "2026-02-08T16:10:00+08:00"),
        note("m8_s22_n012", "12月30日下午五点前我必须递交悬空寺东廊斗拱测绘复核报告，目前卡在激光点云配准误差表未签字。", "2026-12-27T09:20:00+08:00"),
        note("m8_s22_n013", "邱衡负责更换的展厅恒湿机过滤棉芯已经在12月18日换完验收了。", "2026-12-18T17:40:00+08:00"),
        note("m8_s22_n014", "邱衡原定采购户外彩绘临时遮雨棚，因改搭钢构大棚已经彻底放弃不买了。", "2026-12-15T11:30:00+08:00"),
        note("m8_s22_n015", "邱衡需在2027年1月8日下午六点前清点明清榫卯教具木模库存，现在等木工坊补刻两件燕尾榫样块。", "2026-12-28T13:50:00+08:00"),
        note("m8_s22_n016", "2026年6月15日我在大同云冈石窟研究院参加彩绘风化研讨会并作了木构防潮报告。", "2026-06-15T18:00:00+08:00"),
        note("m8_s22_n017", "工作台左侧玻璃柜放着一台瑞士老式摆钟机芯，没查到出厂年份和估值。", "2026-04-28T16:00:00+08:00"),
        note("m8_s22_n018", "旧版古建测绘收费标准每平米八十元已经废止停用。", "2025-07-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e2 = ev_exact(nm, "m8_s22_n002", "2021年7月我在郑州古建营造社担任测绘助理")
    e3 = ev_exact(nm, "m8_s22_n003", "2025年2月我转入晋韵古建院担任木构修缮师")
    e4 = ev_exact(nm, "m8_s22_n004", "2021年11月时我业余痴迷手工皮具缝制")
    e5 = ev_exact(nm, "m8_s22_n005", "2024年9月起我业余改学机械古董钟表修复，但眼睛干涩疲劳时暂停装拆游丝改听历史评书")

    memories = [
        mem("m8_s22_m001", "semantic", "当前居住地：太原迎泽区", "我目前常住在太原迎泽区",
            {"subject": "user", "predicate": "residence", "value": "太原迎泽区"},
            [ev_exact(nm, "m8_s22_n001", "2024年6月起我常住在太原迎泽区")], "2024-06-12T09:00:00+08:00", key="user:residence"),
        mem("m8_s22_m002", "semantic", "当前工作单位：晋韵古建院", "我目前在晋韵古建院担任木构修缮师",
            {"subject": "user", "predicate": "workplace", "value": "晋韵古建院", "role": "木构修缮师"}, [e2, e3],
            "2025-02-18T10:30:00+08:00", created_at="2021-07-08T10:00:00+08:00", key="user:workplace", version=2),
        mem("m8_s22_m003", "preference", "当前业余爱好：机械古董钟表修复", "业余学机械古董钟表修复，眼睛干涩疲劳时暂停装拆游丝改听历史评书",
            {"subject": "user", "target": "机械古董钟表修复", "polarity": "positive", "attitude": "喜欢学",
             "conditions": ["业余时间"], "exceptions": ["眼睛干涩疲劳时暂停装拆游丝改听历史评书"]}, [e4, e5],
            "2024-09-22T20:15:00+08:00", created_at="2021-11-05T19:00:00+08:00", key="user:pref:hobby", version=2),
        mem("m8_s22_m004", "semantic", "宋宁居住地与职务", "宋宁常住洛阳涧西区，是专研矿物颜料加固的壁画颜料修复师",
            {"subject": "宋宁", "predicate": "residence", "value": "洛阳涧西区", "role": "壁画颜料修复师"},
            [ev_exact(nm, "m8_s22_n006", "壁画颜料修复师宋宁常住洛阳涧西区，专研矿物颜料加固")], "2025-10-14T11:00:00+08:00", key="songning:profile"),
        mem("m8_s22_m005", "preference", "宋宁午休习惯与饮品禁忌", "宋宁午休习惯在静室闭目打坐二十分钟，不喝含咖啡因饮品",
            {"subject": "宋宁", "target": "静室闭目打坐二十分钟", "polarity": "positive", "attitude": "习惯",
             "conditions": ["午休时"], "exceptions": ["不喝任何含咖啡因饮品"]},
            [ev_exact(nm, "m8_s22_n007", "宋宁午休习惯在静室闭目打坐二十分钟，但不喝任何含咖啡因饮品")], "2025-10-15T13:20:00+08:00", key="songning:pref:rest"),
        mem("m8_s22_m006", "semantic", "程风居住地与职务", "程风常住大同平城区，是负责砂岩风化治理的石刻保护师",
            {"subject": "程风", "predicate": "residence", "value": "大同平城区", "role": "石刻保护师（砂岩风化治理）"},
            [ev_exact(nm, "m8_s22_n008", "石刻保护师程风常住大同平城区，负责砂岩风化治理")], "2026-01-19T10:00:00+08:00", key="chengfeng:profile"),
        mem("m8_s22_m007", "preference", "程风现场拓片偏好", "程风做现场碑刻拓片偏好宣纸配松烟墨，遇四级以上大风改用三维光学扫描",
            {"subject": "程风", "target": "宣纸配松烟墨拓片", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["现场碑刻拓片时"], "exceptions": ["遇四级以上大风改用三维光学扫描"]},
            [ev_exact(nm, "m8_s22_n009", "程风做现场碑刻拓片偏好宣纸配松烟墨，但遇四级以上大风改用三维光学扫描")], "2026-01-20T15:30:00+08:00", key="chengfeng:pref:rubbing"),
        mem("m8_s22_m008", "semantic", "程风云居住地与职务", "程风云常住石家庄长安区，是负责博物馆展柜配光的展陈灯光师",
            {"subject": "程风云", "predicate": "residence", "value": "石家庄长安区", "role": "展陈灯光师（博物馆展柜配光）"},
            [ev_exact(nm, "m8_s22_n010", "展陈灯光师程风云常住石家庄长安区，负责博物馆展柜配光")], "2026-02-07T14:00:00+08:00", key="chengfengyun:profile"),
        mem("m8_s22_m009", "preference", "程风云展柜布光标准", "程风云展柜布光坚持用低紫外暖白光，书画特展照度压在五十勒克斯以下",
            {"subject": "程风云", "target": "低紫外暖白光", "polarity": "positive", "attitude": "坚持用",
             "conditions": ["展柜布光时"], "exceptions": ["书画特展照度必须压在五十勒克斯以下"]},
            [ev_exact(nm, "m8_s22_n011", "程风云展柜布光坚持用低紫外暖白光，但书画特展照度必须压在五十勒克斯以下")], "2026-02-08T16:10:00+08:00", key="chengfengyun:pref:light"),
        mem("m8_s22_m010", "task", "递交东廊斗拱测绘复核报告", "12月30日17:00前递交悬空寺东廊斗拱测绘复核报告，阻塞项为激光点云配准误差表未签字",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T17:00:00+08:00", "due_expression": "12月30日下午五点",
             "blockers": ["激光点云配准误差表未签字"]},
            [ev_exact(nm, "m8_s22_n012", "12月30日下午五点前我必须递交悬空寺东廊斗拱测绘复核报告，目前卡在激光点云配准误差表未签字")],
            "2026-12-27T09:20:00+08:00", key="task:bracket_report"),
        mem("m8_s22_m011", "task", "更换展厅恒湿机过滤棉芯", "邱衡负责更换展厅恒湿机过滤棉芯已完成验收",
            {"assignee": "邱衡", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s22_n013", "邱衡负责更换的展厅恒湿机过滤棉芯已经在12月18日换完验收了")], "2026-12-18T17:40:00+08:00", key="task:filter_pad"),
        mem("m8_s22_m012", "task", "采购户外彩绘临时遮雨棚", "邱衡原定采购户外彩绘临时遮雨棚因改搭钢构大棚已放弃",
            {"assignee": "邱衡", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s22_n014", "邱衡原定采购户外彩绘临时遮雨棚，因改搭钢构大棚已经彻底放弃不买了")], "2026-12-15T11:30:00+08:00", key="task:rain_canopy"),
        mem("m8_s22_m013", "task", "清点明清榫卯教具木模库存", "邱衡需在2027-01-08 18:00前清点明清榫卯教具木模库存，等木工坊补刻两件燕尾榫样块",
            {"assignee": "邱衡", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-08T18:00:00+08:00", "due_expression": "2027年1月8日下午六点",
             "blockers": ["等木工坊补刻两件燕尾榫样块"]},
            [ev_exact(nm, "m8_s22_n015", "邱衡需在2027年1月8日下午六点前清点明清榫卯教具木模库存，现在等木工坊补刻两件燕尾榫样块")],
            "2026-12-28T13:50:00+08:00", key="task:mortise_inventory"),
        mem("m8_s22_m014", "episodic", "云冈石窟研究院彩绘风化研讨会", "2026-06-15在大同云冈石窟研究院参加彩绘风化研讨会并作木构防潮报告",
            {"subject": "user", "event_summary": "彩绘风化研讨会并作木构防潮报告", "location": "大同云冈石窟研究院", "outcome": "完成木构防潮报告"},
            [ev_exact(nm, "m8_s22_n016", "2026年6月15日我在大同云冈石窟研究院参加彩绘风化研讨会并作了木构防潮报告")],
            "2026-06-15T18:00:00+08:00", key="ep:yungang_symposium"),
        mem("m8_s22_m015", "semantic", "摆钟机芯存放位置", "瑞士老式摆钟机芯放在工作台左侧玻璃柜",
            {"subject": "user", "predicate": "clock_location", "value": "工作台左侧玻璃柜"},
            [ev_exact(nm, "m8_s22_n017", "工作台左侧玻璃柜放着一台瑞士老式摆钟机芯")], "2026-04-28T16:00:00+08:00", key="user:clock_loc"),
        mem("m8_s22_m016", "semantic", "废止旧版测绘收费标准", "旧版古建测绘收费标准每平米八十元（已废止）",
            {"subject": "user", "predicate": "fee_standard", "value": "每平米八十元"},
            [ev_exact(nm, "m8_s22_n018", "旧版古建测绘收费标准每平米八十元已经废止停用")], "2025-07-01T09:00:00+08:00",
            key="user:old_fee", status="invalidated"),
    ]

    versions = [
        ver("m8_s22_m002", 1, "当前工作单位：郑州古建营造社", "2021年在郑州古建营造社担任测绘助理",
            {"subject": "user", "predicate": "workplace", "value": "郑州古建营造社", "role": "测绘助理"}, [e2], "2021-07-08T10:00:00+08:00", "created"),
        ver("m8_s22_m002", 2, "当前工作单位：晋韵古建院", "目前在晋韵古建院担任木构修缮师",
            {"subject": "user", "predicate": "workplace", "value": "晋韵古建院", "role": "木构修缮师"}, [e2, e3], "2025-02-18T10:30:00+08:00", "job_change"),
        ver("m8_s22_m003", 1, "业余爱好：手工皮具缝制", "2021年业余痴迷手工皮具缝制",
            {"subject": "user", "target": "手工皮具缝制", "polarity": "positive", "attitude": "痴迷"}, [e4], "2021-11-05T19:00:00+08:00", "created"),
        ver("m8_s22_m003", 2, "当前业余爱好：机械古董钟表修复", "业余学机械古董钟表修复，眼睛干涩疲劳时暂停装拆游丝改听历史评书",
            {"subject": "user", "target": "机械古董钟表修复", "polarity": "positive", "attitude": "喜欢学",
             "conditions": ["业余时间"], "exceptions": ["眼睛干涩疲劳时暂停装拆游丝改听历史评书"]}, [e4, e5], "2024-09-22T20:15:00+08:00", "hobby_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
