"""Space m8_sp_02 synthetic Chinese fixture (cross-space isolation mirror, lookalike people, span redaction)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import ev, mem, note, ver

SID = "m8_sp_02"


def build_space_02() -> dict[str, Any]:
    raw_notes = [
        note("m8_s02_n001", "我常住在青岛崂山区，平时走海滨步道散步。", "2024-02-14T09:00:00+08:00"),
        note("m8_s02_n002", "2024年我在远景医疗做算法开发。", "2024-03-01T10:00:00+08:00"),
        note("m8_s02_n003", "2026年1月起我转去海风生物负责临床数据平台。", "2026-01-20T09:30:00+08:00"),
        note("m8_s02_n004", "家里养了一只边牧，名叫松果。", "2025-06-12T18:00:00+08:00"),
        note("m8_s02_n005", "以前我只喝加奶拿铁，从2026年5月开始我改喝浅烘手冲耶加雪菲，但下午四点以后不喝咖啡。", "2026-05-08T15:00:00+08:00"),
        note("m8_s02_n006", "早期记录：2024年喝咖啡只点热燕麦拿铁。", "2024-05-10T10:00:00+08:00"),
        note("m8_s02_n007", "表姐林晓常住重庆渝北区，是眼科医生。", "2025-10-08T13:00:00+08:00"),
        note("m8_s02_n008", "林晓看电影喜欢选IMAX杜比厅，但不看恐怖片。", "2025-11-19T20:30:00+08:00"),
        note("m8_s02_n009", "同事陈浩常住济南历下区，负责后端存储研发。", "2026-02-04T11:00:00+08:00"),
        note("m8_s02_n010", "陈浩出差选酒店偏好带泳池的商务酒店，但预算不超每晚六百元。", "2026-02-05T14:20:00+08:00"),
        note("m8_s02_n011", "顾问陈浩宇常住大连沙河口区，专攻生物统计。", "2026-03-14T16:00:00+08:00"),
        note("m8_s02_n012", "陈浩宇习惯用深色主题阅读论文，但打印评审稿时必须用白底黑字。", "2026-03-15T10:40:00+08:00"),
        note("m8_s02_n013", "我必须在12月31日中午十二点前提交伦理审查补充材料，目前在等合作医院盖章。", "2026-12-28T09:10:00+08:00"),
        note("m8_s02_n014", "许宁负责的样本冷链巡检脚本已于12月20日验收通过并完成。", "2026-12-20T17:00:00+08:00"),
        note("m8_s02_n015", "许宁需在2027年1月12日前完成基因测序流水线压测报告。", "2026-12-26T15:30:00+08:00"),
        note("m8_s02_n016", "2026年9月22日我在青岛国际会展中心参加了智慧医疗峰会，并做了数据脱敏主题分享。", "2026-09-22T18:00:00+08:00"),
        note("m8_s02_n017", "办公区迁到了研发楼C座，旧工位B409已清空退回。", "2026-07-02T10:00:00+08:00", spans=["旧工位B409"]),
        note("m8_s02_n018", "我买过一本《临床试验统计方法》，放在书房上层书架，没记购书价格。", "2026-08-11T21:00:00+08:00"),
    ]

    e_n2 = ev("m8_s02_n002", "2024年我在远景医疗做算法开发")
    e_n3 = ev("m8_s02_n003", "2026年1月起我转去海风生物负责临床数据平台")
    e_n6 = ev("m8_s02_n006", "2024年喝咖啡只点热燕麦拿铁")
    e_n5 = ev("m8_s02_n005", "从2026年5月开始我改喝浅烘手冲耶加雪菲，但下午四点以后不喝咖啡")

    memories = [
        mem("m8_s02_m001", "semantic", "当前居住地：青岛崂山区", "我常住在青岛崂山区",
            {"subject": "user", "predicate": "residence", "value": "青岛崂山区"},
            [ev("m8_s02_n001", "我常住在青岛崂山区")], "2024-02-14T09:00:00+08:00", key="user:residence"),
        mem("m8_s02_m002", "semantic", "当前工作单位：海风生物", "我目前在海风生物负责临床数据平台",
            {"subject": "user", "predicate": "workplace", "value": "海风生物"},
            [e_n2, e_n3], "2026-01-20T09:30:00+08:00", created_at="2024-03-01T10:00:00+08:00",
            key="user:workplace", version=2),
        mem("m8_s02_m003", "semantic", "宠物边牧松果", "我养了一只名叫松果的边牧",
            {"subject": "user", "predicate": "pet", "value": "边牧松果"},
            [ev("m8_s02_n004", "养了一只边牧，名叫松果")], "2025-06-12T18:00:00+08:00", key="user:pet"),
        mem("m8_s02_m004", "preference", "咖啡偏好：浅烘手冲耶加雪菲", "喜欢喝浅烘手冲耶加雪菲，下午四点后不喝咖啡",
            {"subject": "user", "target": "浅烘手冲耶加雪菲", "polarity": "positive", "attitude": "喜欢喝",
             "conditions": ["白天喝咖啡"], "exceptions": ["下午四点后不喝咖啡"]},
            [e_n6, e_n5], "2026-05-08T15:00:00+08:00", created_at="2024-05-10T10:00:00+08:00",
            key="user:pref:coffee", version=2),
        mem("m8_s02_m005", "semantic", "林晓居住地与职业", "林晓常住重庆渝北区，职业是眼科医生",
            {"subject": "林晓", "predicate": "residence", "value": "重庆渝北区", "role": "眼科医生"},
            [ev("m8_s02_n007", "表姐林晓常住重庆渝北区，是眼科医生")], "2025-10-08T13:00:00+08:00", key="linxiao:profile"),
        mem("m8_s02_m006", "preference", "林晓观影偏好", "林晓看电影喜欢选IMAX杜比厅，不看恐怖片",
            {"subject": "林晓", "target": "IMAX杜比厅", "polarity": "positive", "attitude": "喜欢选",
             "conditions": ["看电影时"], "exceptions": ["不看恐怖片"]},
            [ev("m8_s02_n008", "林晓看电影喜欢选IMAX杜比厅，但不看恐怖片")], "2025-11-19T20:30:00+08:00", key="linxiao:pref:movie"),
        mem("m8_s02_m007", "semantic", "陈浩居住地与岗位", "陈浩常住济南历下区，负责后端存储研发",
            {"subject": "陈浩", "predicate": "residence", "value": "济南历下区", "role": "后端存储研发"},
            [ev("m8_s02_n009", "同事陈浩常住济南历下区，负责后端存储研发")], "2026-02-04T11:00:00+08:00", key="chenhao:profile"),
        mem("m8_s02_m008", "preference", "陈浩出差住宿偏好", "陈浩出差偏好带泳池的商务酒店，预算不超每晚六百元",
            {"subject": "陈浩", "target": "带泳池的商务酒店", "polarity": "positive", "attitude": "偏好",
             "conditions": ["出差选酒店"], "exceptions": ["预算不超每晚六百元"]},
            [ev("m8_s02_n010", "陈浩出差选酒店偏好带泳池的商务酒店，但预算不超每晚六百元")], "2026-02-05T14:20:00+08:00", key="chenhao:pref:hotel"),
        mem("m8_s02_m009", "semantic", "陈浩宇居住地与专长", "陈浩宇常住大连沙河口区，专攻生物统计",
            {"subject": "陈浩宇", "predicate": "residence", "value": "大连沙河口区", "role": "生物统计顾问"},
            [ev("m8_s02_n011", "顾问陈浩宇常住大连沙河口区，专攻生物统计")], "2026-03-14T16:00:00+08:00", key="chenhaoyu:profile"),
        mem("m8_s02_m010", "preference", "陈浩宇阅读排版偏好", "陈浩宇阅读论文喜欢深色主题，打印评审稿须白底黑字",
            {"subject": "陈浩宇", "target": "深色主题阅读论文", "polarity": "positive", "attitude": "习惯用",
             "conditions": ["电子阅读论文"], "exceptions": ["打印评审稿时必须用白底黑字"]},
            [ev("m8_s02_n012", "陈浩宇习惯用深色主题阅读论文，但打印评审稿时必须用白底黑字")], "2026-03-15T10:40:00+08:00", key="chenhaoyu:pref:reading"),
        mem("m8_s02_m011", "task", "提交伦理审查补充材料", "12月31日12:00前提交伦理审查补充材料，阻塞项为等待合作医院盖章",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T12:00:00+08:00", "due_expression": "12月31日中午十二点",
             "blockers": ["等待合作医院盖章"]},
            [ev("m8_s02_n013", "12月31日中午十二点前提交伦理审查补充材料，目前在等合作医院盖章")],
            "2026-12-28T09:10:00+08:00", key="task:ethics_doc"),
        mem("m8_s02_m012", "task", "样本冷链巡检脚本", "许宁负责的样本冷链巡检脚本已验收完成",
            {"assignee": "许宁", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3,
             "quadrant": "Q2_schedule"},
            [ev("m8_s02_n014", "许宁负责的样本冷链巡检脚本已于12月20日验收通过并完成")],
            "2026-12-20T17:00:00+08:00", key="task:cold_chain"),
        mem("m8_s02_m013", "task", "基因测序流水线压测报告", "许宁负责在2027-01-12前完成基因测序流水线压测报告",
            {"assignee": "许宁", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-12T18:00:00+08:00", "due_expression": "2027年1月12日"},
            [ev("m8_s02_n015", "许宁需在2027年1月12日前完成基因测序流水线压测报告")],
            "2026-12-26T15:30:00+08:00", key="task:seq_bench"),
        mem("m8_s02_m014", "episodic", "青岛智慧医疗峰会主题分享", "2026-09-22在青岛国际会展中心参加智慧医疗峰会并做数据脱敏分享",
            {"subject": "user", "event_summary": "智慧医疗峰会数据脱敏主题分享", "location": "青岛国际会展中心", "outcome": "完成主题分享"},
            [ev("m8_s02_n016", "2026年9月22日我在青岛国际会展中心参加了智慧医疗峰会，并做了数据脱敏主题分享")],
            "2026-09-22T18:00:00+08:00", key="ep:medical_summit"),
        mem("m8_s02_m015", "semantic", "办公区迁至研发楼C座", "办公区目前位于研发楼C座",
            {"subject": "user", "predicate": "office_building", "value": "研发楼C座"},
            [ev("m8_s02_n017", "办公区迁到了研发楼C座")], "2026-07-02T10:00:00+08:00", key="user:office"),
        mem("m8_s02_m016", "semantic", "书房藏书：临床试验统计方法", "书房上层书架放着《临床试验统计方法》",
            {"subject": "user", "predicate": "book_location", "value": "书房上层书架"},
            [ev("m8_s02_n018", "买过一本《临床试验统计方法》，放在书房上层书架")], "2026-08-11T21:00:00+08:00", key="user:book_stat"),
    ]

    versions = [
        ver("m8_s02_m002", 1, "当前工作单位：远景医疗", "2024年在远景医疗做算法开发",
            {"subject": "user", "predicate": "workplace", "value": "远景医疗"}, [e_n2], "2024-03-01T10:00:00+08:00", "created"),
        ver("m8_s02_m002", 2, "当前工作单位：海风生物", "目前在海风生物负责临床数据平台",
            {"subject": "user", "predicate": "workplace", "value": "海风生物"}, [e_n2, e_n3], "2026-01-20T09:30:00+08:00", "job_change"),
        ver("m8_s02_m004", 1, "咖啡偏好：热燕麦拿铁", "喝咖啡只点热燕麦拿铁",
            {"subject": "user", "target": "热燕麦拿铁", "polarity": "positive", "attitude": "喜欢喝"},
            [e_n6], "2024-05-10T10:00:00+08:00", "created"),
        ver("m8_s02_m004", 2, "咖啡偏好：浅烘手冲耶加雪菲", "喜欢喝浅烘手冲耶加雪菲，下午四点后不喝咖啡",
            {"subject": "user", "target": "浅烘手冲耶加雪菲", "polarity": "positive", "attitude": "喜欢喝",
             "conditions": ["白天喝咖啡"], "exceptions": ["下午四点后不喝咖啡"]},
            [e_n6, e_n5], "2026-05-08T15:00:00+08:00", "preference_updated"),
    ]

    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
