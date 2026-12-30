"""Consistency space m8_sp_43 (mountain weather radar & bamboo craft, mirror Xu Mo, Fan Qing / Fan Qingsong)."""

from __future__ import annotations

from typing import Any

from eval.m8_consistency.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_43"


def build_space_43() -> dict[str, Any]:
    raw_notes = [
        note("m8_s43_n001", "2020年6月我在遵义红花岗区常住，负责山地雨量站巡检。", "2020-06-10T09:00:00+08:00"),
        note("m8_s43_n002", "2024年5月我调到宜昌西陵区定居，在峡江气象观测台担任雷达维护工程师。", "2024-05-14T10:00:00+08:00"),
        note("m8_s43_n003", "2020年8月我入职黔北水文气象站担任观测值班员。", "2020-08-03T09:30:00+08:00"),
        note("m8_s43_n004", "2021年7月时我业余热衷手工模型舰船拼装。", "2021-07-19T20:00:00+08:00"),
        note("m8_s43_n005", "2025年3月起我业余改练传统太极推手与八段锦，不过膝盖受凉发紧时停做低架弓步改练坐姿吐纳。", "2025-03-16T07:30:00+08:00"),
        note("m8_s43_n006", "家里养了一只小刺猬，取名叫栗壳，喜欢钻棉窝。", "2025-09-21T19:00:00+08:00"),
        note("m8_s43_n007", "我对猕猴桃绒毛过敏，削皮切果必须戴一次性薄膜手套。", "2025-10-11T12:15:00+08:00"),
        note("m8_s43_n008", "2026年8月6日我短期出差赴恩施高山雷达站抢修馈线四天，恢复双偏振回波信号。", "2026-08-06T18:30:00+08:00"),
        note("m8_s43_n009", "竹编非遗传承人许墨常住乐山峨眉山市，专做细篾竹器。", "2025-11-05T10:30:00+08:00"),
        note("m8_s43_n010", "许墨劈篾只选三年以上老慈竹，但编细丝茶漏改用薄壁水竹。", "2025-11-06T15:00:00+08:00"),
        note("m8_s43_n011", "雷达技师范青常住襄阳襄城区，负责多普勒天线伺服检修。", "2026-01-14T09:40:00+08:00"),
        note("m8_s43_n012", "范青登塔检修多普勒天线必系双钩防坠安全带，雷暴临近一律撤回机房严禁登塔。", "2026-01-15T14:10:00+08:00"),
        note("m8_s43_n013", "高山植物学者范青松常住十堰茅箭区，主攻神农架苔藓群落调查。", "2026-02-12T13:20:00+08:00"),
        note("m8_s43_n014", "范青松采集苔藓标本习惯用牛皮纸标本袋常温风干，高湿雾天改入硅胶干燥箱。", "2026-02-13T16:30:00+08:00"),
        note("m8_s43_n015", "崔明必须在12月31日下午四点前提交多普勒雷达冬季防冰巡检表，目前卡在天线罩除冰加热丝阻值待复测。", "2026-12-28T09:15:00+08:00"),
        note("m8_s43_n016", "我自己需在2027年1月7日前寄出气象站旧式气压计校准证书复印件给省档案局。", "2026-12-27T16:00:00+08:00"),
        note("m8_s43_n017", "雷达机房柴油备用发电机带载试车已经在12月17日通过验收。", "2026-12-17T17:30:00+08:00"),
        note("m8_s43_n018", "崔明原定组织的跨省高山探空气球夜间比对因强寒流大风已正式取消不办了。", "2026-12-21T11:20:00+08:00"),
        note("m8_s43_n019", "雷达机房防静电柜放着一台是德频谱分析仪，租赁单价和校准到期日由装备科保管。", "2026-06-18T11:00:00+08:00"),
        note("m8_s43_n020", "2025年度高空雷达塔登高作业临时证已于2025年12月5日到期失效。", "2025-01-12T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}
    e1 = ev_exact(nm, "m8_s43_n001", "2020年6月我在遵义红花岗区常住")
    e2 = ev_exact(nm, "m8_s43_n002", "2024年5月我调到宜昌西陵区定居")
    e3 = ev_exact(nm, "m8_s43_n003", "2020年8月我入职黔北水文气象站担任观测值班员")
    e4 = ev_exact(nm, "m8_s43_n002", "在峡江气象观测台担任雷达维护工程师")
    e5 = ev_exact(nm, "m8_s43_n004", "2021年7月时我业余热衷手工模型舰船拼装")
    e6 = ev_exact(nm, "m8_s43_n005", "2025年3月起我业余改练传统太极推手与八段锦，不过膝盖受凉发紧时停做低架弓步改练坐姿吐纳")

    memories = [
        mem("m8_s43_m001", "semantic", "当前居住地：宜昌西陵区", "我目前常住在宜昌西陵区",
            {"subject": "user", "predicate": "residence", "value": "宜昌西陵区"}, [e1, e2],
            "2024-05-14T10:00:00+08:00", created_at="2020-06-10T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s43_m002", "semantic", "当前工作单位：峡江气象观测台", "我目前在峡江气象观测台担任雷达维护工程师",
            {"subject": "user", "predicate": "workplace", "value": "峡江气象观测台", "role": "雷达维护工程师"}, [e3, e4],
            "2024-05-14T10:00:00+08:00", created_at="2020-08-03T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s43_m003", "preference", "当前业余爱好：传统太极推手与八段锦", "业余练传统太极推手与八段锦，膝盖受凉发紧时停做低架弓步改练坐姿吐纳",
            {"subject": "user", "target": "传统太极推手与八段锦", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["业余时间"], "exceptions": ["膝盖受凉发紧时停做低架弓步改练坐姿吐纳"]}, [e5, e6],
            "2025-03-16T07:30:00+08:00", created_at="2021-07-19T20:00:00+08:00", key="user:pref:hobby", version=2),
        mem("m8_s43_m004", "semantic", "宠物刺猬栗壳", "家里养了一只叫栗壳的小刺猬",
            {"subject": "user", "predicate": "pet", "value": "刺猬栗壳"},
            [ev_exact(nm, "m8_s43_n006", "家里养了一只小刺猬，取名叫栗壳")], "2025-09-21T19:00:00+08:00", key="user:pet"),
        mem("m8_s43_m005", "semantic", "猕猴桃绒毛过敏防护", "我对猕猴桃绒毛过敏，削皮切果必须戴一次性薄膜手套",
            {"subject": "user", "predicate": "allergy", "value": "猕猴桃绒毛过敏（切果戴一次性薄膜手套）"},
            [ev_exact(nm, "m8_s43_n007", "对猕猴桃绒毛过敏，削皮切果必须戴一次性薄膜手套")], "2025-10-11T12:15:00+08:00", key="user:allergy"),
        mem("m8_s43_m006", "episodic", "恩施高山雷达站抢修馈线四天", "2026-08-06出差恩施高山雷达站抢修馈线四天，恢复双偏振回波信号",
            {"subject": "user", "event_summary": "恩施高山雷达站抢修馈线", "location": "恩施高山雷达站", "outcome": "恢复双偏振回波信号"},
            [ev_exact(nm, "m8_s43_n008", "2026年8月6日我短期出差赴恩施高山雷达站抢修馈线四天，恢复双偏振回波信号")],
            "2026-08-06T18:30:00+08:00", key="ep:enshi_radar"),
        mem("m8_s43_m007", "semantic", "许墨居住地与职务", "许墨常住乐山峨眉山市，是专做细篾竹器的竹编非遗传承人",
            {"subject": "许墨", "predicate": "residence", "value": "乐山峨眉山市", "role": "竹编非遗传承人"},
            [ev_exact(nm, "m8_s43_n009", "竹编非遗传承人许墨常住乐山峨眉山市，专做细篾竹器")], "2025-11-05T10:30:00+08:00", key="xumo:profile"),
        mem("m8_s43_m008", "preference", "许墨竹编选材偏好", "许墨劈篾只选三年以上老慈竹，编细丝茶漏改用薄壁水竹",
            {"subject": "许墨", "target": "三年以上老慈竹", "polarity": "positive", "attitude": "只选",
             "conditions": ["劈篾时"], "exceptions": ["编细丝茶漏改用薄壁水竹"]},
            [ev_exact(nm, "m8_s43_n010", "许墨劈篾只选三年以上老慈竹，但编细丝茶漏改用薄壁水竹")], "2025-11-06T15:00:00+08:00", key="xumo:pref:bamboo"),
        mem("m8_s43_m009", "semantic", "范青居住地与职务", "范青常住襄阳襄城区，是负责多普勒天线伺服检修的雷达技师",
            {"subject": "范青", "predicate": "residence", "value": "襄阳襄城区", "role": "雷达技师（天线伺服检修）"},
            [ev_exact(nm, "m8_s43_n011", "雷达技师范青常住襄阳襄城区，负责多普勒天线伺服检修")], "2026-01-14T09:40:00+08:00", key="fanqing:profile"),
        mem("m8_s43_m010", "preference", "范青登塔检修安全规范", "范青登塔检修多普勒天线必系双钩防坠安全带，雷暴临近一律撤回机房严禁登塔",
            {"subject": "范青", "target": "双钩防坠安全带", "polarity": "positive", "attitude": "必系",
             "conditions": ["登塔检修多普勒天线时"], "exceptions": ["雷暴临近一律撤回机房严禁登塔"]},
            [ev_exact(nm, "m8_s43_n012", "范青登塔检修多普勒天线必系双钩防坠安全带，雷暴临近一律撤回机房严禁登塔")], "2026-01-15T14:10:00+08:00", key="fanqing:pref:safety"),
        mem("m8_s43_m011", "semantic", "范青松居住地与职务", "范青松常住十堰茅箭区，是主攻神农架苔藓群落调查的高山植物学者",
            {"subject": "范青松", "predicate": "residence", "value": "十堰茅箭区", "role": "高山植物学者（苔藓调查）"},
            [ev_exact(nm, "m8_s43_n013", "高山植物学者范青松常住十堰茅箭区，主攻神农架苔藓群落调查")], "2026-02-12T13:20:00+08:00", key="fanqingsong:profile"),
        mem("m8_s43_m012", "preference", "范青松苔藓标本干燥偏好", "范青松采苔藓习惯用牛皮纸标本袋常温风干，高湿雾天改入硅胶干燥箱",
            {"subject": "范青松", "target": "牛皮纸标本袋常温风干", "polarity": "positive", "attitude": "习惯用",
             "conditions": ["采集苔藓标本时"], "exceptions": ["高湿雾天改入硅胶干燥箱"]},
            [ev_exact(nm, "m8_s43_n014", "范青松采集苔藓标本习惯用牛皮纸标本袋常温风干，高湿雾天改入硅胶干燥箱")], "2026-02-13T16:30:00+08:00", key="fanqingsong:pref:moss"),
        mem("m8_s43_m013", "task", "提交雷达冬季防冰巡检表", "崔明负责12月31日16:00前提交多普勒雷达冬季防冰巡检表，阻塞项为天线罩除冰加热丝阻值待复测",
            {"assignee": "崔明", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T16:00:00+08:00", "due_expression": "12月31日下午四点",
             "blockers": ["天线罩除冰加热丝阻值待复测"]},
            [ev_exact(nm, "m8_s43_n015", "崔明必须在12月31日下午四点前提交多普勒雷达冬季防冰巡检表，目前卡在天线罩除冰加热丝阻值待复测")],
            "2026-12-28T09:15:00+08:00", key="task:radar_deice"),
        mem("m8_s43_m014", "task", "寄出气压计校准证书复印件", "2027年1月7日前寄出气象站旧式气压计校准证书复印件给省档案局",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-07T18:00:00+08:00", "due_expression": "2027年1月7日"},
            [ev_exact(nm, "m8_s43_n016", "我自己需在2027年1月7日前寄出气象站旧式气压计校准证书复印件给省档案局")],
            "2026-12-27T16:00:00+08:00", key="task:barometer_cert"),
        mem("m8_s43_m015", "task", "备用发电机带载试车", "雷达机房柴油备用发电机带载试车已通过验收",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s43_n017", "雷达机房柴油备用发电机带载试车已经在12月17日通过验收")], "2026-12-17T17:30:00+08:00", key="task:gen_load_test"),
        mem("m8_s43_m016", "task", "高山探空气球夜间比对", "崔明原定组织的跨省高山探空气球夜间比对因强寒流大风已取消",
            {"assignee": "崔明", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s43_n018", "崔明原定组织的跨省高山探空气球夜间比对因强寒流大风已正式取消不办了")], "2026-12-21T11:20:00+08:00", key="task:balloon_compare"),
        mem("m8_s43_m017", "semantic", "是德频谱分析仪存放位置", "是德频谱分析仪存放在雷达机房防静电柜",
            {"subject": "user", "predicate": "spec_analyzer_loc", "value": "雷达机房防静电柜"},
            [ev_exact(nm, "m8_s43_n019", "雷达机房防静电柜放着一台是德频谱分析仪")], "2026-06-18T11:00:00+08:00", key="user:keysight_loc"),
        mem("m8_s43_m018", "semantic", "2025年雷达塔登高临时证", "2025年度高空雷达塔登高作业临时证",
            {"subject": "user", "predicate": "tower_pass", "value": "2025雷达塔登高临时证",
             "valid_from": "2025-01-12T00:00:00+08:00", "valid_until": "2025-12-05T23:59:59+08:00"},
            [ev_exact(nm, "m8_s43_n020", "2025年度高空雷达塔登高作业临时证已于2025年12月5日到期失效")], "2025-01-12T09:00:00+08:00", key="user:tower_2025"),
    ]

    versions = [
        ver("m8_s43_m001", 1, "当前居住地：遵义红花岗区", "2020年在遵义红花岗区常住", {"subject": "user", "predicate": "residence", "value": "遵义红花岗区"}, [e1], "2020-06-10T09:00:00+08:00", "created"),
        ver("m8_s43_m001", 2, "当前居住地：宜昌西陵区", "目前常住在宜昌西陵区", {"subject": "user", "predicate": "residence", "value": "宜昌西陵区"}, [e1, e2], "2024-05-14T10:00:00+08:00", "moved"),
        ver("m8_s43_m002", 1, "当前工作单位：黔北水文气象站", "2020年在黔北水文气象站担任观测值班员", {"subject": "user", "predicate": "workplace", "value": "黔北水文气象站", "role": "观测值班员"}, [e3], "2020-08-03T09:30:00+08:00", "created"),
        ver("m8_s43_m002", 2, "当前工作单位：峡江气象观测台", "目前在峡江气象观测台担任雷达维护工程师", {"subject": "user", "predicate": "workplace", "value": "峡江气象观测台", "role": "雷达维护工程师"}, [e3, e4], "2024-05-14T10:00:00+08:00", "job_change"),
        ver("m8_s43_m003", 1, "业余爱好：手工模型舰船拼装", "2021年业余热衷手工模型舰船拼装", {"subject": "user", "target": "手工模型舰船拼装", "polarity": "positive", "attitude": "热衷"}, [e5], "2021-07-19T20:00:00+08:00", "created"),
        ver("m8_s43_m003", 2, "当前业余爱好：传统太极推手与八段锦", "业余练传统太极推手与八段锦，膝盖受凉发紧时停做低架弓步改练坐姿吐纳",
            {"subject": "user", "target": "传统太极推手与八段锦", "polarity": "positive", "attitude": "喜欢练", "conditions": ["业余时间"], "exceptions": ["膝盖受凉发紧时停做低架弓步改练坐姿吐纳"]}, [e5, e6], "2025-03-16T07:30:00+08:00", "hobby_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
