"""Space m8_sp_01 synthetic Chinese fixture (residence/work history, lookalike people, tasks, prefs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import ev, mem, note, ver

SID = "m8_sp_01"


def build_space_01() -> dict[str, Any]:
    raw_notes = [
        note("m8_s01_n001", "我目前常住在苏州姑苏区，每天骑车去园区上班。", "2023-04-10T09:00:00+08:00"),
        note("m8_s01_n002", "今年九月我正式搬到南京建邺区定居，以后都在南京生活。", "2025-09-12T10:30:00+08:00"),
        note("m8_s01_n003", "我入职星云互联担任数据平台工程师。", "2023-06-05T09:15:00+08:00"),
        note("m8_s01_n004", "补记一下，2021年我在厦门思明区住过一整年。", "2021-05-01T10:00:00+08:00", created_at="2026-08-03T11:00:00+08:00"),
        note("m8_s01_n005", "我已经跳槽到青禾数科做架构师了，离开星云互联了。", "2026-02-18T14:00:00+08:00"),
        note("m8_s01_n006", "家里养了一只橘猫，取名叫核桃，特别贪睡。", "2025-11-04T20:00:00+08:00"),
        note("m8_s01_n007", "体检确认我对芒果轻微过敏，吃水果拼盘要避开芒果。", "2025-12-08T16:00:00+08:00"),
        note("m8_s01_n008", "工作日早上我喜欢喝无糖热豆浆，不过胃不舒服的时候会改喝温小米粥。", "2026-03-11T08:20:00+08:00"),
        note("m8_s01_n009", "周末露营我偏爱选山谷溪边营地，但要是遇上下雨天就改去室内攀岩馆。", "2026-04-19T19:00:00+08:00"),
        note("m8_s01_n010", "好友林晓现在常住杭州余杭区，是一位工业设计师。", "2026-01-15T12:00:00+08:00"),
        note("m8_s01_n011", "林晓吃面条非常喜欢多加陈醋，但绝对不吃香菜。", "2026-02-22T18:30:00+08:00"),
        note("m8_s01_n012", "同事林晓峰常住武汉光谷，是硬件工程师。", "2026-03-05T15:00:00+08:00"),
        note("m8_s01_n013", "林晓峰平时爱喝炭焙大红袍乌龙茶，但是晚上十点以后绝不喝茶。", "2026-03-06T21:10:00+08:00"),
        note("m8_s01_n014", "12月30日傍晚六点前必须交季度预算核对表，现在卡在财务部还没发差旅明细。", "2026-12-27T10:00:00+08:00"),
        note("m8_s01_n015", "阳台净水器滤芯今天已经换好了。", "2026-12-10T17:40:00+08:00"),
        note("m8_s01_n016", "周明原定负责预订海南团建民宿，因台风预警已彻底取消不办了。", "2026-12-15T11:20:00+08:00"),
        note("m8_s01_n017", "周明负责在2027年1月8日下午五点前整理完客户回访纪要。", "2026-12-26T16:15:00+08:00"),
        note("m8_s01_n018", "2026年5月18日我在苏州金鸡湖跑了半程马拉松，用时1小时54分顺利完赛。", "2026-05-18T11:30:00+08:00"),
        note("m8_s01_n019", "也许明年春天会去成都出差三个月，目前还没定下来。", "2026-12-20T09:00:00+08:00"),
        note("m8_s01_n020", "临时仓库旧门禁编号是4829，已废止。", "2025-07-01T10:00:00+08:00", forgotten=True),
        note("m8_s01_n021", "2025年度乐动城南店健身房年卡到2025年底截止。", "2025-01-05T13:00:00+08:00"),
    ]

    e_n1 = ev("m8_s01_n001", "我目前常住在苏州姑苏区")
    e_n2 = ev("m8_s01_n002", "正式搬到南京建邺区定居")
    e_n4 = ev("m8_s01_n004", "2021年我在厦门思明区住过一整年")
    e_n3 = ev("m8_s01_n003", "入职星云互联担任数据平台工程师")
    e_n5 = ev("m8_s01_n005", "跳槽到青禾数科做架构师")

    memories = [
        mem("m8_s01_m001", "semantic", "当前居住地：南京建邺区", "我目前常住在南京建邺区",
            {"subject": "user", "predicate": "residence", "value": "南京建邺区"},
            [e_n4, e_n1, e_n2], "2025-09-12T10:30:00+08:00", created_at="2023-04-10T09:00:00+08:00",
            key="user:residence", version=3),
        mem("m8_s01_m002", "semantic", "当前工作单位：青禾数科", "我目前在青禾数科担任架构师",
            {"subject": "user", "predicate": "workplace", "value": "青禾数科"},
            [e_n3, e_n5], "2026-02-18T14:00:00+08:00", created_at="2023-06-05T09:15:00+08:00",
            key="user:workplace", version=2),
        mem("m8_s01_m003", "semantic", "宠物橘猫核桃", "我养了一只叫核桃的橘猫",
            {"subject": "user", "predicate": "pet", "value": "橘猫核桃"},
            [ev("m8_s01_n006", "养了一只橘猫，取名叫核桃")], "2025-11-04T20:00:00+08:00", key="user:pet"),
        mem("m8_s01_m004", "semantic", "芒果轻微过敏", "我对芒果轻微过敏",
            {"subject": "user", "predicate": "allergy", "value": "芒果轻微过敏"},
            [ev("m8_s01_n007", "对芒果轻微过敏")], "2025-12-08T16:00:00+08:00", key="user:allergy"),
        mem("m8_s01_m005", "preference", "工作日早餐饮品偏好", "工作日早上喜欢喝无糖热豆浆，胃不舒服时改喝温小米粥",
            {"subject": "user", "target": "无糖热豆浆", "polarity": "positive", "attitude": "喜欢喝",
             "conditions": ["工作日早上"], "exceptions": ["胃不舒服时改喝温小米粥"]},
            [ev("m8_s01_n008", "工作日早上我喜欢喝无糖热豆浆，不过胃不舒服的时候会改喝温小米粥")],
            "2026-03-11T08:20:00+08:00", key="user:pref:breakfast_drink"),
        mem("m8_s01_m006", "preference", "周末露营场地偏好", "周末露营喜欢山谷溪边营地，下雨天改去室内攀岩馆",
            {"subject": "user", "target": "山谷溪边营地", "polarity": "positive", "attitude": "喜欢选",
             "conditions": ["周末露营"], "exceptions": ["下雨天改去室内攀岩馆"]},
            [ev("m8_s01_n009", "周末露营我偏爱选山谷溪边营地，但要是遇上下雨天就改去室内攀岩馆")],
            "2026-04-19T19:00:00+08:00", key="user:pref:camping"),
        mem("m8_s01_m007", "semantic", "林晓居住地与职业", "林晓常住杭州余杭区，职业是工业设计师",
            {"subject": "林晓", "predicate": "residence", "value": "杭州余杭区", "role": "工业设计师"},
            [ev("m8_s01_n010", "林晓现在常住杭州余杭区，是一位工业设计师")], "2026-01-15T12:00:00+08:00", key="linxiao:profile"),
        mem("m8_s01_m008", "preference", "林晓吃面口味偏好", "林晓吃面条喜欢加陈醋，不吃香菜",
            {"subject": "林晓", "target": "面条加陈醋", "polarity": "positive", "attitude": "喜欢",
             "conditions": ["吃面条时"], "exceptions": ["不吃香菜"]},
            [ev("m8_s01_n011", "林晓吃面条非常喜欢多加陈醋，但绝对不吃香菜")], "2026-02-22T18:30:00+08:00", key="linxiao:pref:noodle"),
        mem("m8_s01_m009", "semantic", "林晓峰居住地与职业", "林晓峰常住武汉光谷，职业是硬件工程师",
            {"subject": "林晓峰", "predicate": "residence", "value": "武汉光谷", "role": "硬件工程师"},
            [ev("m8_s01_n012", "林晓峰常住武汉光谷，是硬件工程师")], "2026-03-05T15:00:00+08:00", key="linxiaofeng:profile"),
        mem("m8_s01_m010", "preference", "林晓峰乌龙茶偏好", "林晓峰爱喝炭焙大红袍乌龙茶，晚上十点后不喝",
            {"subject": "林晓峰", "target": "炭焙大红袍乌龙茶", "polarity": "positive", "attitude": "爱喝",
             "conditions": ["平时喝茶"], "exceptions": ["晚上十点后不喝"]},
            [ev("m8_s01_n013", "林晓峰平时爱喝炭焙大红袍乌龙茶，但是晚上十点以后绝不喝茶")], "2026-03-06T21:10:00+08:00", key="linxiaofeng:pref:tea"),
        mem("m8_s01_m011", "task", "提交季度预算核对表", "12月30日18:00前提交季度预算核对表，阻塞项为财务部未发差旅明细",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T18:00:00+08:00", "due_expression": "12月30日18:00",
             "blockers": ["财务部尚未发来差旅明细"]},
            [ev("m8_s01_n014", "12月30日傍晚六点前必须交季度预算核对表，现在卡在财务部还没发差旅明细")],
            "2026-12-27T10:00:00+08:00", key="task:budget_sheet"),
        mem("m8_s01_m012", "task", "更换阳台净水器滤芯", "阳台净水器滤芯已完成更换",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 3, "urgency": 2,
             "quadrant": "Q4_eliminate"},
            [ev("m8_s01_n015", "阳台净水器滤芯今天已经换好了")], "2026-12-10T17:40:00+08:00", key="task:water_filter"),
        mem("m8_s01_m013", "task", "预订海南团建民宿", "周明负责的海南团建民宿预订已因台风取消",
            {"assignee": "周明", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3,
             "quadrant": "Q4_eliminate"},
            [ev("m8_s01_n016", "周明原定负责预订海南团建民宿，因台风预警已彻底取消不办了")],
            "2026-12-15T11:20:00+08:00", key="task:hainan_homestay"),
        mem("m8_s01_m014", "task", "整理客户回访纪要", "周明负责整理客户回访纪要，截止2027-01-08 17:00",
            {"assignee": "周明", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-08T17:00:00+08:00", "due_expression": "2027年1月8日下午五点"},
            [ev("m8_s01_n017", "周明负责在2027年1月8日下午五点前整理完客户回访纪要")],
            "2026-12-26T16:15:00+08:00", key="task:client_follow_up"),
        mem("m8_s01_m015", "episodic", "苏州金鸡湖半程马拉松完赛", "2026-05-18在苏州金鸡湖跑半马，成绩1小时54分",
            {"subject": "user", "event_summary": "苏州金鸡湖半程马拉松", "location": "苏州金鸡湖", "outcome": "1小时54分完赛"},
            [ev("m8_s01_n018", "2026年5月18日我在苏州金鸡湖跑了半程马拉松，用时1小时54分顺利完赛")],
            "2026-05-18T11:30:00+08:00", key="ep:marathon_2026"),
        mem("m8_s01_m016", "semantic", "待定成都出差计划", "也许明年春天去成都出差三个月（未确定）",
            {"subject": "user", "predicate": "travel_plan", "value": "成都三个月"},
            [ev("m8_s01_n019", "也许明年春天会去成都出差三个月，目前还没定下来")],
            "2026-12-20T09:00:00+08:00", key="user:tentative_trip", akind="uncertain"),
        mem("m8_s01_m017", "semantic", "废弃仓库门禁编号", "临时仓库旧门禁编号4829",
            {"subject": "user", "predicate": "door_code", "value": "4829"},
            [ev("m8_s01_n020", "临时仓库旧门禁编号是4829")], "2025-07-01T10:00:00+08:00", key="user:old_door"),
        mem("m8_s01_m018", "semantic", "2025年健身房会籍", "2025年乐动城南店健身房年卡",
            {"subject": "user", "predicate": "gym_membership", "value": "乐动城南店",
             "valid_from": "2025-01-05T00:00:00+08:00", "valid_until": "2025-12-31T23:59:59+08:00"},
            [ev("m8_s01_n021", "2025年度乐动城南店健身房年卡到2025年底截止")],
            "2025-01-05T13:00:00+08:00", key="user:gym_2025"),
    ]

    versions = [
        ver("m8_s01_m001", 1, "当前居住地：苏州姑苏区", "我目前常住在苏州姑苏区",
            {"subject": "user", "predicate": "residence", "value": "苏州姑苏区"}, [e_n1], "2023-04-10T09:00:00+08:00", "created"),
        ver("m8_s01_m001", 2, "当前居住地：南京建邺区", "我目前常住在南京建邺区",
            {"subject": "user", "predicate": "residence", "value": "南京建邺区"}, [e_n1, e_n2], "2025-09-12T10:30:00+08:00", "moved"),
        ver("m8_s01_m001", 3, "当前居住地：南京建邺区", "我目前常住在南京建邺区",
            {"subject": "user", "predicate": "residence", "value": "南京建邺区"}, [e_n1, e_n2, e_n4], "2026-08-03T11:00:00+08:00",
            "Historical backfill (2021)"),
        ver("m8_s01_m002", 1, "当前工作单位：星云互联", "我在星云互联担任数据平台工程师",
            {"subject": "user", "predicate": "workplace", "value": "星云互联"}, [e_n3], "2023-06-05T09:15:00+08:00", "created"),
        ver("m8_s01_m002", 2, "当前工作单位：青禾数科", "我目前在青禾数科担任架构师",
            {"subject": "user", "predicate": "workplace", "value": "青禾数科"}, [e_n3, e_n5], "2026-02-18T14:00:00+08:00", "job_change"),
    ]

    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
