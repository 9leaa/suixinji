"""Transfer space m8_sp_32 (geothermal hydrology, mirror Ye Zhou, lookalike Lu Yao / Lu Yaoxing)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import mem, note, ver
from eval.m8_transfer.helpers import ev_exact

SID = "m8_sp_32"


def build_space_32() -> dict[str, Any]:
    raw_notes = [
        note("m8_s32_n001", "2021年4月我在银川金凤区常住，跟进盆地含水层监测。", "2021-04-12T09:00:00+08:00"),
        note("m8_s32_n002", "2024年10月我搬到西宁城西区定居，现在常住西宁。", "2024-10-15T10:30:00+08:00"),
        note("m8_s32_n003", "2021年5月我入职贺兰矿研院担任岩芯分析员。", "2021-05-09T09:30:00+08:00"),
        note("m8_s32_n004", "2024年11月起我调入青藏地热勘测站担任水文地质工程师。", "2024-11-04T14:00:00+08:00"),
        note("m8_s32_n005", "2021年8月时我业余沉迷硬笔书法临帖，每天临摹半小时。", "2021-08-17T20:00:00+08:00"),
        note("m8_s32_n006", "2025年2月起我改成业余练传统弓箭反曲射艺，不过肩袖酸痛时会停拉重磅弓改练空手推弓稳态。", "2025-02-20T18:30:00+08:00"),
        note("m8_s32_n007", "2026年7月18日我出差赴张掖参加丹霞水文论坛四天并作了热储回灌汇报。", "2026-07-18T19:00:00+08:00"),
        note("m8_s32_n008", "洞穴测绘员叶舟常住绵阳涪城区，专做喀斯特暗河三维建图。", "2025-09-10T11:00:00+08:00"),
        note("m8_s32_n009", "叶舟下洞探测坚持戴双光源头灯，但涉水暗河段必须改用防水防爆手电。", "2025-09-11T15:20:00+08:00"),
        note("m8_s32_n010", "水化学师陆遥常住宝鸡金台区，主攻温泉同位素测定。", "2026-01-12T10:00:00+08:00"),
        note("m8_s32_n011", "陆遥采集温泉水样必用聚四氟乙烯采样瓶，高温沸泉采样须戴隔热芳纶手套。", "2026-01-13T14:15:00+08:00"),
        note("m8_s32_n012", "搜救犬训导员陆遥星常住天水秦州区，负责山地搜救犬培育。", "2026-02-06T13:30:00+08:00"),
        note("m8_s32_n013", "陆遥星训犬偏好用橡胶响片配合风干牛肉粒，雷雨天气暂停野外废墟演练改做室内服从训练。", "2026-02-07T16:45:00+08:00"),
        note("m8_s32_n014", "12月30日下午六点前我必须递交共和盆地深井测温年报，目前卡在三号观测井光纤探头尚未标定。", "2026-12-27T09:15:00+08:00"),
        note("m8_s32_n015", "彭毅负责校准的便携式电导率仪已经在12月17日完成计量复检。", "2026-12-17T16:30:00+08:00"),
        note("m8_s32_n016", "彭毅原定添置高寒移动钻井保温棚，因冬季钻孔延期至明年已放弃不买了。", "2026-12-14T11:00:00+08:00"),
        note("m8_s32_n017", "彭毅需在2027年1月9日下午五点前整理完青海湖周边泉眼水化学台账，现在等化验室补发硼锂离子数据。", "2026-12-28T15:00:00+08:00"),
        note("m8_s32_n018", "打算明年秋季去敦煌踏勘干热岩靶区，目前项目经费尚未落地。", "2026-12-20T14:00:00+08:00"),
        note("m8_s32_n019", "器材室铁柜存着一台天宝GNSS接收机，机身序列号和固件版本号由资产科登记。", "2026-05-25T10:40:00+08:00"),
        note("m8_s32_n020", "旧版2024地热钻井每米包干费率一千二百元已废止作废。", "2025-06-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}

    e1 = ev_exact(nm, "m8_s32_n001", "2021年4月我在银川金凤区常住")
    e2 = ev_exact(nm, "m8_s32_n002", "2024年10月我搬到西宁城西区定居")
    e3 = ev_exact(nm, "m8_s32_n003", "2021年5月我入职贺兰矿研院担任岩芯分析员")
    e4 = ev_exact(nm, "m8_s32_n004", "2024年11月起我调入青藏地热勘测站担任水文地质工程师")
    e5 = ev_exact(nm, "m8_s32_n005", "2021年8月时我业余沉迷硬笔书法临帖")
    e6 = ev_exact(nm, "m8_s32_n006", "2025年2月起我改成业余练传统弓箭反曲射艺，不过肩袖酸痛时会停拉重磅弓改练空手推弓稳态")

    memories = [
        mem("m8_s32_m001", "semantic", "当前居住地：西宁城西区", "我目前常住在西宁城西区",
            {"subject": "user", "predicate": "residence", "value": "西宁城西区"}, [e1, e2],
            "2024-10-15T10:30:00+08:00", created_at="2021-04-12T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s32_m002", "semantic", "当前工作单位：青藏地热勘测站", "我目前在青藏地热勘测站担任水文地质工程师",
            {"subject": "user", "predicate": "workplace", "value": "青藏地热勘测站", "role": "水文地质工程师"}, [e3, e4],
            "2024-11-04T14:00:00+08:00", created_at="2021-05-09T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s32_m003", "preference", "当前业余爱好：传统弓箭反曲射艺", "业余练传统弓箭反曲射艺，肩袖酸痛时停拉重磅弓改练空手推弓稳态",
            {"subject": "user", "target": "传统弓箭反曲射艺", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["业余时间"], "exceptions": ["肩袖酸痛时停拉重磅弓改练空手推弓稳态"]}, [e5, e6],
            "2025-02-20T18:30:00+08:00", created_at="2021-08-17T20:00:00+08:00", key="user:pref:hobby", version=2),
        mem("m8_s32_m004", "episodic", "张掖丹霞水文论坛四天出差汇报", "2026-07-18出差赴张掖参加丹霞水文论坛四天并作热储回灌汇报",
            {"subject": "user", "event_summary": "参加丹霞水文论坛并作热储回灌汇报", "location": "张掖", "outcome": "完成热储回灌汇报"},
            [ev_exact(nm, "m8_s32_n007", "2026年7月18日我出差赴张掖参加丹霞水文论坛四天并作了热储回灌汇报")],
            "2026-07-18T19:00:00+08:00", key="ep:zhangye_forum"),
        mem("m8_s32_m005", "semantic", "叶舟居住地与职务", "叶舟常住绵阳涪城区，是专做喀斯特暗河三维建图的洞穴测绘员",
            {"subject": "叶舟", "predicate": "residence", "value": "绵阳涪城区", "role": "洞穴测绘员（喀斯特暗河三维建图）"},
            [ev_exact(nm, "m8_s32_n008", "洞穴测绘员叶舟常住绵阳涪城区，专做喀斯特暗河三维建图")], "2025-09-10T11:00:00+08:00", key="yezhou:profile"),
        mem("m8_s32_m006", "preference", "叶舟下洞照明装备习惯", "叶舟下洞探测坚持戴双光源头灯，涉水暗河段改用防水防爆手电",
            {"subject": "叶舟", "target": "双光源头灯", "polarity": "positive", "attitude": "坚持戴",
             "conditions": ["下洞探测时"], "exceptions": ["涉水暗河段必须改用防水防爆手电"]},
            [ev_exact(nm, "m8_s32_n009", "叶舟下洞探测坚持戴双光源头灯，但涉水暗河段必须改用防水防爆手电")], "2025-09-11T15:20:00+08:00", key="yezhou:pref:lamp"),
        mem("m8_s32_m007", "semantic", "陆遥居住地与职务", "陆遥常住宝鸡金台区，是主攻温泉同位素测定的水化学师",
            {"subject": "陆遥", "predicate": "residence", "value": "宝鸡金台区", "role": "水化学师（温泉同位素测定）"},
            [ev_exact(nm, "m8_s32_n010", "水化学师陆遥常住宝鸡金台区，主攻温泉同位素测定")], "2026-01-12T10:00:00+08:00", key="luyao:profile"),
        mem("m8_s32_m008", "preference", "陆遥温泉采样器皿与防护习惯", "陆遥采集温泉水样必用聚四氟乙烯采样瓶，高温沸泉采样须戴隔热芳纶手套",
            {"subject": "陆遥", "target": "聚四氟乙烯采样瓶", "polarity": "positive", "attitude": "必用",
             "conditions": ["采集温泉水样时"], "exceptions": ["高温沸泉采样须戴隔热芳纶手套"]},
            [ev_exact(nm, "m8_s32_n011", "陆遥采集温泉水样必用聚四氟乙烯采样瓶，高温沸泉采样须戴隔热芳纶手套")], "2026-01-13T14:15:00+08:00", key="luyao:pref:sample"),
        mem("m8_s32_m009", "semantic", "陆遥星居住地与职务", "陆遥星常住天水秦州区，是负责山地搜救犬培育的搜救犬训导员",
            {"subject": "陆遥星", "predicate": "residence", "value": "天水秦州区", "role": "搜救犬训导员（山地搜救犬培育）"},
            [ev_exact(nm, "m8_s32_n012", "搜救犬训导员陆遥星常住天水秦州区，负责山地搜救犬培育")], "2026-02-06T13:30:00+08:00", key="luyaoxing:profile"),
        mem("m8_s32_m010", "preference", "陆遥星训犬方式偏好", "陆遥星训犬偏好橡胶响片配风干牛肉粒，雷雨天气改做室内服从训练",
            {"subject": "陆遥星", "target": "橡胶响片配合风干牛肉粒", "polarity": "positive", "attitude": "偏好用",
             "conditions": ["训犬时"], "exceptions": ["雷雨天气暂停野外废墟演练改做室内服从训练"]},
            [ev_exact(nm, "m8_s32_n013", "陆遥星训犬偏好用橡胶响片配合风干牛肉粒，雷雨天气暂停野外废墟演练改做室内服从训练")], "2026-02-07T16:45:00+08:00", key="luyaoxing:pref:dog"),
        mem("m8_s32_m011", "task", "递交共和盆地深井测温年报", "12月30日18:00前递交共和盆地深井测温年报，阻塞项为三号观测井光纤探头尚未标定",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T18:00:00+08:00", "due_expression": "12月30日下午六点",
             "blockers": ["三号观测井光纤探头尚未标定"]},
            [ev_exact(nm, "m8_s32_n014", "12月30日下午六点前我必须递交共和盆地深井测温年报，目前卡在三号观测井光纤探头尚未标定")],
            "2026-12-27T09:15:00+08:00", key="task:deep_well_temp"),
        mem("m8_s32_m012", "task", "校准便携式电导率仪", "彭毅负责校准的便携式电导率仪已完成计量复检",
            {"assignee": "彭毅", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s32_n015", "彭毅负责校准的便携式电导率仪已经在12月17日完成计量复检")], "2026-12-17T16:30:00+08:00", key="task:cond_meter"),
        mem("m8_s32_m013", "task", "添置高寒移动钻井保温棚", "彭毅原定添置高寒移动钻井保温棚因钻孔延期已放弃",
            {"assignee": "彭毅", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s32_n016", "彭毅原定添置高寒移动钻井保温棚，因冬季钻孔延期至明年已放弃不买了")], "2026-12-14T11:00:00+08:00", key="task:drill_tent"),
        mem("m8_s32_m014", "task", "整理青海湖泉眼水化学台账", "彭毅需在2027-01-09 17:00前整理完青海湖周边泉眼水化学台账，等化验室补发硼锂离子数据",
            {"assignee": "彭毅", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-09T17:00:00+08:00", "due_expression": "2027年1月9日下午五点",
             "blockers": ["等化验室补发硼锂离子数据"]},
            [ev_exact(nm, "m8_s32_n017", "彭毅需在2027年1月9日下午五点前整理完青海湖周边泉眼水化学台账，现在等化验室补发硼锂离子数据")],
            "2026-12-28T15:00:00+08:00", key="task:spring_ledger"),
        mem("m8_s32_m015", "semantic", "待定敦煌干热岩踏勘计划", "打算明年秋季去敦煌踏勘干热岩靶区（经费未落）",
            {"subject": "user", "predicate": "survey_plan", "value": "敦煌干热岩靶区"},
            [ev_exact(nm, "m8_s32_n018", "打算明年秋季去敦煌踏勘干热岩靶区，目前项目经费尚未落地")],
            "2026-12-20T14:00:00+08:00", key="user:dunhuang_plan", akind="uncertain"),
        mem("m8_s32_m016", "semantic", "天宝GNSS接收机存放位置", "天宝GNSS接收机存放在器材室铁柜",
            {"subject": "user", "predicate": "gnss_location", "value": "器材室铁柜"},
            [ev_exact(nm, "m8_s32_n019", "器材室铁柜存着一台天宝GNSS接收机")], "2026-05-25T10:40:00+08:00", key="user:gnss_loc"),
        mem("m8_s32_m017", "semantic", "废止旧版地热钻井费率", "旧版2024地热钻井每米包干费率一千二百元（已废止）",
            {"subject": "user", "predicate": "drilling_rate", "value": "每米一千二百元"},
            [ev_exact(nm, "m8_s32_n020", "旧版2024地热钻井每米包干费率一千二百元已废止作废")], "2025-06-01T09:00:00+08:00",
            key="user:old_drill_rate", status="invalidated"),
    ]

    versions = [
        ver("m8_s32_m001", 1, "当前居住地：银川金凤区", "2021年在银川金凤区常住",
            {"subject": "user", "predicate": "residence", "value": "银川金凤区"}, [e1], "2021-04-12T09:00:00+08:00", "created"),
        ver("m8_s32_m001", 2, "当前居住地：西宁城西区", "目前常住在西宁城西区",
            {"subject": "user", "predicate": "residence", "value": "西宁城西区"}, [e1, e2], "2024-10-15T10:30:00+08:00", "moved"),
        ver("m8_s32_m002", 1, "当前工作单位：贺兰矿研院", "2021年在贺兰矿研院担任岩芯分析员",
            {"subject": "user", "predicate": "workplace", "value": "贺兰矿研院", "role": "岩芯分析员"}, [e3], "2021-05-09T09:30:00+08:00", "created"),
        ver("m8_s32_m002", 2, "当前工作单位：青藏地热勘测站", "目前在青藏地热勘测站担任水文地质工程师",
            {"subject": "user", "predicate": "workplace", "value": "青藏地热勘测站", "role": "水文地质工程师"}, [e3, e4], "2024-11-04T14:00:00+08:00", "job_change"),
        ver("m8_s32_m003", 1, "业余爱好：硬笔书法临帖", "2021年业余沉迷硬笔书法临帖",
            {"subject": "user", "target": "硬笔书法临帖", "polarity": "positive", "attitude": "沉迷"}, [e5], "2021-08-17T20:00:00+08:00", "created"),
        ver("m8_s32_m003", 2, "当前业余爱好：传统弓箭反曲射艺", "业余练传统弓箭反曲射艺，肩袖酸痛时停拉重磅弓改练空手推弓稳态",
            {"subject": "user", "target": "传统弓箭反曲射艺", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["业余时间"], "exceptions": ["肩袖酸痛时停拉重磅弓改练空手推弓稳态"]}, [e5, e6], "2025-02-20T18:30:00+08:00", "hobby_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
