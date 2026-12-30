"""Holdout space m8_sp_12 (theater/sound studio, mirror Han Jiang, lookalike Tang An / Tang Anqi)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import ev, mem, note, ver

SID = "m8_sp_12"


def build_space_12() -> dict[str, Any]:
    raw_notes = [
        note("m8_s12_n001", "我常住在昆明盘龙区，通勤步行十五分钟到剧场。", "2024-01-18T09:00:00+08:00"),
        note("m8_s12_n002", "2023年我在星桥话剧社担任舞台监督。", "2023-03-10T10:00:00+08:00"),
        note("m8_s12_n003", "2026年1月起我正式入职南风剧场负责演出制作。", "2026-01-15T10:30:00+08:00"),
        note("m8_s12_n004", "2022年我业余最热衷山地越野骑行，几乎每周末都进山。", "2022-10-08T15:00:00+08:00"),
        note("m8_s12_n005", "从2025年6月开始我改练室内抱石攀爬，但手腕拉伤恢复期会改做拉伸瑜伽。", "2025-06-20T19:30:00+08:00"),
        note("m8_s12_n006", "灯光舞美指导韩江常住珠海香洲区，负责剧场光影设计。", "2025-09-12T14:00:00+08:00"),
        note("m8_s12_n007", "韩江排练期间只喝温姜枣茶，绝对不喝任何冰饮。", "2025-09-14T16:40:00+08:00"),
        note("m8_s12_n008", "编剧唐安常住桂林七星区，专写现代室内剧。", "2026-01-22T11:00:00+08:00"),
        note("m8_s12_n009", "唐安定稿偏好用机械键盘配纯白草稿纸，但初稿构思必须在静音自习室手写。", "2026-01-23T15:10:00+08:00"),
        note("m8_s12_n010", "混音师唐安琪常住贵阳云岩区，负责多声道剧场母带。", "2026-02-11T13:00:00+08:00"),
        note("m8_s12_n011", "唐安琪混音监听偏好近场有源音箱，夜间十一点以后改用封闭式监听头戴。", "2026-02-12T22:15:00+08:00"),
        note("m8_s12_n012", "12月30日下午三点前我必须签署春季巡演场馆消防备案表，目前卡在物业工程部尚未盖章。", "2026-12-27T10:10:00+08:00"),
        note("m8_s12_n013", "陆沉负责的主舞台十二路调光硅箱校准已于12月19日完成验收。", "2026-12-19T18:00:00+08:00"),
        note("m8_s12_n014", "陆沉原定采购露天草坪演出帐篷，因为剧目改为室内小剧场已经彻底放弃不买了。", "2026-12-16T11:40:00+08:00"),
        note("m8_s12_n015", "陆沉需在2027年1月11日晚上八点前剪辑完话剧《潮汐》三十秒预告片，目前缺配乐终混音轨。", "2026-12-28T14:20:00+08:00"),
        note("m8_s12_n016", "2026年7月4日我们在昆明滇池大剧院首演原创剧目《灯塔守夜人》，连演三场座无虚席。", "2026-07-04T22:30:00+08:00"),
        note("m8_s12_n017", "后台道具间三号柜存着一把雅马哈民谣吉他，没有登记购入年份或序列号。", "2026-05-19T13:00:00+08:00"),
        note("m8_s12_n018", "旧版演出早鸟票一律七折方案已经作废停用。", "2025-08-01T09:00:00+08:00"),
    ]

    e2, e3 = ev("m8_s12_n002", "2023年我在星桥话剧社担任舞台监督"), ev("m8_s12_n003", "2026年1月起我正式入职南风剧场负责演出制作")
    e4, e5 = ev("m8_s12_n004", "2022年我业余最热衷山地越野骑行"), ev("m8_s12_n005", "从2025年6月开始我改练室内抱石攀爬，但手腕拉伤恢复期会改做拉伸瑜伽")

    memories = [
        mem("m8_s12_m001", "semantic", "当前居住地：昆明盘龙区", "我目前常住在昆明盘龙区",
            {"subject": "user", "predicate": "residence", "value": "昆明盘龙区"},
            [ev("m8_s12_n001", "我常住在昆明盘龙区")], "2024-01-18T09:00:00+08:00", key="user:residence"),
        mem("m8_s12_m002", "semantic", "当前工作单位：南风剧场", "我目前在南风剧场负责演出制作",
            {"subject": "user", "predicate": "workplace", "value": "南风剧场", "role": "演出制作"}, [e2, e3],
            "2026-01-15T10:30:00+08:00", created_at="2023-03-10T10:00:00+08:00", key="user:workplace", version=2),
        mem("m8_s12_m003", "preference", "当前运动偏好：室内抱石攀爬", "改练室内抱石攀爬，手腕拉伤恢复期改做拉伸瑜伽",
            {"subject": "user", "target": "室内抱石攀爬", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["日常运动"], "exceptions": ["手腕拉伤恢复期改做拉伸瑜伽"]}, [e4, e5],
            "2025-06-20T19:30:00+08:00", created_at="2022-10-08T15:00:00+08:00", key="user:pref:sport", version=2),
        mem("m8_s12_m004", "semantic", "韩江居住地与职务", "韩江常住珠海香洲区，是剧场灯光舞美指导",
            {"subject": "韩江", "predicate": "residence", "value": "珠海香洲区", "role": "灯光舞美指导"},
            [ev("m8_s12_n006", "灯光舞美指导韩江常住珠海香洲区，负责剧场光影设计")], "2025-09-12T14:00:00+08:00", key="hanjiang:profile"),
        mem("m8_s12_m005", "preference", "韩江排练饮品偏好", "韩江排练期间只喝温姜枣茶，绝不喝冰饮",
            {"subject": "韩江", "target": "温姜枣茶", "polarity": "positive", "attitude": "只喝",
             "conditions": ["排练期间"], "exceptions": ["绝不喝冰饮"]},
            [ev("m8_s12_n007", "韩江排练期间只喝温姜枣茶，绝对不喝任何冰饮")], "2025-09-14T16:40:00+08:00", key="hanjiang:pref:drink"),
        mem("m8_s12_m006", "semantic", "唐安居住地与职业", "唐安常住桂林七星区，是专写现代室内剧的编剧",
            {"subject": "唐安", "predicate": "residence", "value": "桂林七星区", "role": "编剧（现代室内剧）"},
            [ev("m8_s12_n008", "编剧唐安常住桂林七星区，专写现代室内剧")], "2026-01-22T11:00:00+08:00", key="tangan:profile"),
        mem("m8_s12_m007", "preference", "唐安写作工具偏好", "唐安定稿偏好用机械键盘配纯白草稿纸，初稿构思必须在静音自习室手写",
            {"subject": "唐安", "target": "机械键盘配纯白草稿纸", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["定稿时"], "exceptions": ["初稿构思必须在静音自习室手写"]},
            [ev("m8_s12_n009", "唐安定稿偏好用机械键盘配纯白草稿纸，但初稿构思必须在静音自习室手写")], "2026-01-23T15:10:00+08:00", key="tangan:pref:writing"),
        mem("m8_s12_m008", "semantic", "唐安琪居住地与职业", "唐安琪常住贵阳云岩区，是负责多声道剧场母带的混音师",
            {"subject": "唐安琪", "predicate": "residence", "value": "贵阳云岩区", "role": "混音师（多声道母带）"},
            [ev("m8_s12_n010", "混音师唐安琪常住贵阳云岩区，负责多声道剧场母带")], "2026-02-11T13:00:00+08:00", key="tanganqi:profile"),
        mem("m8_s12_m009", "preference", "唐安琪监听设备偏好", "唐安琪混音监听偏好近场有源音箱，夜间十一点后改用封闭式监听头戴",
            {"subject": "唐安琪", "target": "近场有源音箱", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["混音监听"], "exceptions": ["夜间十一点后改用封闭式监听头戴"]},
            [ev("m8_s12_n011", "唐安琪混音监听偏好近场有源音箱，夜间十一点以后改用封闭式监听头戴")], "2026-02-12T22:15:00+08:00", key="tanganqi:pref:monitor"),
        mem("m8_s12_m010", "task", "签署巡演场馆消防备案表", "12月30日15:00前签署春季巡演场馆消防备案表，阻塞项为物业工程部尚未盖章",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T15:00:00+08:00", "due_expression": "12月30日下午三点",
             "blockers": ["物业工程部尚未盖章"]},
            [ev("m8_s12_n012", "12月30日下午三点前我必须签署春季巡演场馆消防备案表，目前卡在物业工程部尚未盖章")],
            "2026-12-27T10:10:00+08:00", key="task:fire_filing"),
        mem("m8_s12_m011", "task", "校准主舞台调光硅箱", "陆沉负责的主舞台十二路调光硅箱校准已完成验收",
            {"assignee": "陆沉", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev("m8_s12_n013", "陆沉负责的主舞台十二路调光硅箱校准已于12月19日完成验收")], "2026-12-19T18:00:00+08:00", key="task:dimmer_calib"),
        mem("m8_s12_m012", "task", "采购露天草坪演出帐篷", "陆沉原定采购露天草坪演出帐篷因改室内剧场已放弃",
            {"assignee": "陆沉", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2, "quadrant": "Q4_eliminate"},
            [ev("m8_s12_n014", "陆沉原定采购露天草坪演出帐篷，因为剧目改为室内小剧场已经彻底放弃不买了")], "2026-12-16T11:40:00+08:00", key="task:lawn_tent"),
        mem("m8_s12_m013", "task", "剪辑话剧潮汐预告片", "陆沉负责在2027-01-11 20:00前剪辑话剧《潮汐》三十秒预告片，缺配乐终混音轨",
            {"assignee": "陆沉", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-11T20:00:00+08:00", "due_expression": "2027年1月11日晚上八点",
             "blockers": ["缺配乐终混音轨"]},
            [ev("m8_s12_n015", "陆沉需在2027年1月11日晚上八点前剪辑完话剧《潮汐》三十秒预告片，目前缺配乐终混音轨")],
            "2026-12-28T14:20:00+08:00", key="task:trailer_edit"),
        mem("m8_s12_m014", "episodic", "滇池大剧院首演灯塔守夜人", "2026-07-04在昆明滇池大剧院首演原创剧目《灯塔守夜人》，连演三场座无虚席",
            {"subject": "user", "event_summary": "原创剧目《灯塔守夜人》首演", "location": "昆明滇池大剧院", "outcome": "连演三场座无虚席"},
            [ev("m8_s12_n016", "2026年7月4日我们在昆明滇池大剧院首演原创剧目《灯塔守夜人》，连演三场座无虚席")],
            "2026-07-04T22:30:00+08:00", key="ep:lighthouse_premiere"),
        mem("m8_s12_m015", "semantic", "后台吉他存放位置", "雅马哈民谣吉他存放在后台道具间三号柜",
            {"subject": "user", "predicate": "prop_location", "value": "后台道具间三号柜"},
            [ev("m8_s12_n017", "后台道具间三号柜存着一把雅马哈民谣吉他")], "2026-05-19T13:00:00+08:00", key="user:prop_guitar"),
        mem("m8_s12_m016", "semantic", "废弃旧早鸟票折扣方案", "旧版演出早鸟票一律七折方案（已作废）",
            {"subject": "user", "predicate": "discount_policy", "value": "一律七折"},
            [ev("m8_s12_n018", "旧版演出早鸟票一律七折方案已经作废停用")], "2025-08-01T09:00:00+08:00",
            key="user:old_discount", status="invalidated"),
    ]

    versions = [
        ver("m8_s12_m002", 1, "当前工作单位：星桥话剧社", "2023年在星桥话剧社担任舞台监督",
            {"subject": "user", "predicate": "workplace", "value": "星桥话剧社", "role": "舞台监督"}, [e2], "2023-03-10T10:00:00+08:00", "created"),
        ver("m8_s12_m002", 2, "当前工作单位：南风剧场", "目前在南风剧场负责演出制作",
            {"subject": "user", "predicate": "workplace", "value": "南风剧场", "role": "演出制作"}, [e2, e3], "2026-01-15T10:30:00+08:00", "job_change"),
        ver("m8_s12_m003", 1, "运动偏好：山地越野骑行", "业余最热衷山地越野骑行",
            {"subject": "user", "target": "山地越野骑行", "polarity": "positive", "attitude": "喜欢"}, [e4], "2022-10-08T15:00:00+08:00", "created"),
        ver("m8_s12_m003", 2, "当前运动偏好：室内抱石攀爬", "改练室内抱石攀爬，手腕拉伤恢复期改做拉伸瑜伽",
            {"subject": "user", "target": "室内抱石攀爬", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["日常运动"], "exceptions": ["手腕拉伤恢复期改做拉伸瑜伽"]}, [e4, e5], "2025-06-20T19:30:00+08:00", "habit_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
