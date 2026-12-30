"""Consistency space m8_sp_41 (precision optics & mulberry paper, Jiang Fan / Jiang Fanyuan)."""

from __future__ import annotations

from typing import Any

from eval.m8_consistency.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_41"


def build_space_41() -> dict[str, Any]:
    raw_notes = [
        note("m8_s41_n001", "2022年5月我在南通崇川区常住，负责镜坯粗磨工艺。", "2022-05-11T09:00:00+08:00"),
        note("m8_s41_n002", "2025年7月我搬到镇江润州区定居，现在长住镇江。", "2025-07-14T10:00:00+08:00"),
        note("m8_s41_n003", "补录旧住址：2019年7月我在徐州泉山区住过一整年。", "2019-07-08T10:00:00+08:00", created_at="2026-03-10T09:00:00+08:00"),
        note("m8_s41_n004", "2021年10月我加入江海光学仪器厂担任光学冷加工技师。", "2021-10-09T09:30:00+08:00"),
        note("m8_s41_n005", "2025年8月起我入职润州精密光学实验室担任反射镜抛光主管。", "2025-08-05T14:00:00+08:00"),
        note("m8_s41_n006", "2026年6月8日我短期出差赴连云港考察高纯石英矿三天，带回四块熔融石英样坯。", "2026-06-08T18:00:00+08:00"),
        note("m8_s41_n007", "家里养了一只小仓鼠，取名叫粟米，晚上爱跑滚轮。", "2025-10-15T20:00:00+08:00"),
        note("m8_s41_n008", "我对松香焊剂烟气过敏，焊接控制板电路必须开强排风并佩戴活性炭面罩。", "2025-11-22T11:30:00+08:00"),
        note("m8_s41_n009", "抛光非球面主镜我习惯用氧化铈抛光液配沥青抛光盘，但口径小于十厘米的目镜改用聚氨酯垫片。", "2026-01-12T15:00:00+08:00"),
        note("m8_s41_n010", "镀膜工程师江帆常住盐城亭湖区，专攻天文镜面真空铝镀膜。", "2026-01-18T10:15:00+08:00"),
        note("m8_s41_n011", "江帆镀膜前清洗偏好去离子水超声波三段洗，但车间湿度高于百分之六十会暂停蒸镀改做基片检验。", "2026-01-19T16:20:00+08:00"),
        note("m8_s41_n012", "桑皮纸匠人江帆远常住泰州海陵区，专做古法手工桑皮纸。", "2026-02-05T13:30:00+08:00"),
        note("m8_s41_n013", "江帆远抄纸捞帘坚持用细竹帘配冷泉水，严冬池面结冰时改在室内温池抄制。", "2026-02-06T17:00:00+08:00"),
        note("m8_s41_n014", "12月31日下午五点前我必须递交主镜面形干涉检测报告，目前卡在激光干涉仪参考平晶尚未复校。", "2026-12-27T09:40:00+08:00"),
        note("m8_s41_n015", "抛光间超净台高效滤网更换已经在12月14日验收完工。", "2026-12-14T16:50:00+08:00"),
        note("m8_s41_n016", "卢健原定安排的元旦天文台镜面巡检交流因雨雪封路已正式取消不办了。", "2026-12-22T11:10:00+08:00"),
        note("m8_s41_n017", "卢健需在2027年1月10日下午四点前复核光学玻璃退火曲线台账，现在等窑炉厂补发应力双折射报告。", "2026-12-28T14:20:00+08:00"),
        note("m8_s41_n018", "或许明年春天去宿迁考察水晶原矿基地，目前行程尚未敲定。", "2026-12-19T15:30:00+08:00"),
        note("m8_s41_n019", "旧暗室机械门锁编号6248，已经拆除停用。", "2025-02-10T10:00:00+08:00", forgotten=True),
        note("m8_s41_n020", "新防震镜坯运输箱存放在西侧洁净库，旧送检箱编号OPT-39已报废注销。", "2026-07-06T10:20:00+08:00", spans=["旧送检箱编号OPT-39"]),
        note("m8_s41_n021", "检测室光学平台中央架着一台菲索激光干涉仪，采购价和校准证书编号由计量处保管。", "2026-05-12T13:40:00+08:00"),
        note("m8_s41_n022", "2025年度百级洁净间临时进出证已于2025年11月20日到期失效。", "2025-03-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}
    e1 = ev_exact(nm, "m8_s41_n001", "2022年5月我在南通崇川区常住")
    e2 = ev_exact(nm, "m8_s41_n002", "2025年7月我搬到镇江润州区定居")
    e3 = ev_exact(nm, "m8_s41_n003", "2019年7月我在徐州泉山区住过一整年")
    e4 = ev_exact(nm, "m8_s41_n004", "2021年10月我加入江海光学仪器厂担任光学冷加工技师")
    e5 = ev_exact(nm, "m8_s41_n005", "2025年8月起我入职润州精密光学实验室担任反射镜抛光主管")

    memories = [
        mem("m8_s41_m001", "semantic", "当前居住地：镇江润州区", "我目前常住在镇江润州区",
            {"subject": "user", "predicate": "residence", "value": "镇江润州区"}, [e3, e1, e2],
            "2025-07-14T10:00:00+08:00", created_at="2022-05-11T09:00:00+08:00", key="user:residence", version=3),
        mem("m8_s41_m002", "semantic", "当前工作单位：润州精密光学实验室", "我目前在润州精密光学实验室担任反射镜抛光主管",
            {"subject": "user", "predicate": "workplace", "value": "润州精密光学实验室", "role": "反射镜抛光主管"}, [e4, e5],
            "2025-08-05T14:00:00+08:00", created_at="2021-10-09T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s41_m003", "episodic", "连云港考察高纯石英矿三天", "2026-06-08短期出差赴连云港考察高纯石英矿三天，带回四块熔融石英样坯",
            {"subject": "user", "event_summary": "短期出差考察高纯石英矿", "location": "连云港", "outcome": "带回四块熔融石英样坯"},
            [ev_exact(nm, "m8_s41_n006", "2026年6月8日我短期出差赴连云港考察高纯石英矿三天，带回四块熔融石英样坯")],
            "2026-06-08T18:00:00+08:00", key="ep:lianyungang_quartz"),
        mem("m8_s41_m004", "semantic", "宠物仓鼠粟米", "家里养了一只叫粟米的小仓鼠",
            {"subject": "user", "predicate": "pet", "value": "仓鼠粟米"},
            [ev_exact(nm, "m8_s41_n007", "家里养了一只小仓鼠，取名叫粟米")], "2025-10-15T20:00:00+08:00", key="user:pet"),
        mem("m8_s41_m005", "semantic", "松香焊剂烟气过敏防护", "我对松香焊剂烟气过敏，焊电路必开强排风并戴活性炭面罩",
            {"subject": "user", "predicate": "allergy", "value": "松香焊剂烟气过敏（开强排风戴活性炭面罩）"},
            [ev_exact(nm, "m8_s41_n008", "对松香焊剂烟气过敏，焊接控制板电路必须开强排风并佩戴活性炭面罩")],
            "2025-11-22T11:30:00+08:00", key="user:allergy"),
        mem("m8_s41_m006", "preference", "非球面主镜抛光耗材偏好", "抛光非球面主镜习惯用氧化铈抛光液配沥青抛光盘，口径小于十厘米目镜改用聚氨酯垫片",
            {"subject": "user", "target": "氧化铈抛光液配沥青抛光盘", "polarity": "positive", "attitude": "习惯用",
             "conditions": ["抛光非球面主镜时"], "exceptions": ["口径小于十厘米的目镜改用聚氨酯垫片"]},
            [ev_exact(nm, "m8_s41_n009", "抛光非球面主镜我习惯用氧化铈抛光液配沥青抛光盘，但口径小于十厘米的目镜改用聚氨酯垫片")],
            "2026-01-12T15:00:00+08:00", key="user:pref:polish"),
        mem("m8_s41_m007", "semantic", "江帆居住地与职务", "江帆常住盐城亭湖区，是专攻天文镜面真空铝镀膜的镀膜工程师",
            {"subject": "江帆", "predicate": "residence", "value": "盐城亭湖区", "role": "镀膜工程师（真空铝镀膜）"},
            [ev_exact(nm, "m8_s41_n010", "镀膜工程师江帆常住盐城亭湖区，专攻天文镜面真空铝镀膜")], "2026-01-18T10:15:00+08:00", key="jiangfan:profile"),
        mem("m8_s41_m008", "preference", "江帆镀膜清洗与湿度规范", "江帆镀膜前清洗偏好去离子水超声波三段洗，湿度高于百分之六十暂停蒸镀改做基片检验",
            {"subject": "江帆", "target": "去离子水超声波三段洗", "polarity": "positive", "attitude": "偏好",
             "conditions": ["镀膜前清洗时"], "exceptions": ["车间湿度高于百分之六十暂停蒸镀改做基片检验"]},
            [ev_exact(nm, "m8_s41_n011", "江帆镀膜前清洗偏好去离子水超声波三段洗，但车间湿度高于百分之六十会暂停蒸镀改做基片检验")],
            "2026-01-19T16:20:00+08:00", key="jiangfan:pref:coat"),
        mem("m8_s41_m009", "semantic", "江帆远居住地与职务", "江帆远常住泰州海陵区，是专做古法手工桑皮纸的桑皮纸匠人",
            {"subject": "江帆远", "predicate": "residence", "value": "泰州海陵区", "role": "桑皮纸匠人"},
            [ev_exact(nm, "m8_s41_n012", "桑皮纸匠人江帆远常住泰州海陵区，专做古法手工桑皮纸")], "2026-02-05T13:30:00+08:00", key="jiangfanyuan:profile"),
        mem("m8_s41_m010", "preference", "江帆远抄纸捞帘偏好", "江帆远抄纸捞帘坚持用细竹帘配冷泉水，严冬池面结冰改在室内温池抄制",
            {"subject": "江帆远", "target": "细竹帘配冷泉水", "polarity": "positive", "attitude": "坚持用",
             "conditions": ["抄纸捞帘时"], "exceptions": ["严冬池面结冰时改在室内温池抄制"]},
            [ev_exact(nm, "m8_s41_n013", "江帆远抄纸捞帘坚持用细竹帘配冷泉水，严冬池面结冰时改在室内温池抄制")],
            "2026-02-06T17:00:00+08:00", key="jiangfanyuan:pref:paper"),
        mem("m8_s41_m011", "task", "递交主镜面形干涉检测报告", "12月31日17:00前递交主镜面形干涉检测报告，阻塞项为激光干涉仪参考平晶尚未复校",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-31T17:00:00+08:00", "due_expression": "12月31日下午五点",
             "blockers": ["激光干涉仪参考平晶尚未复校"]},
            [ev_exact(nm, "m8_s41_n014", "12月31日下午五点前我必须递交主镜面形干涉检测报告，目前卡在激光干涉仪参考平晶尚未复校")],
            "2026-12-27T09:40:00+08:00", key="task:mirror_interfero"),
        mem("m8_s41_m012", "task", "更换超净台高效滤网", "抛光间超净台高效滤网更换已验收完工",
            {"assignee": "self", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s41_n015", "抛光间超净台高效滤网更换已经在12月14日验收完工")], "2026-12-14T16:50:00+08:00", key="task:hepa_filter"),
        mem("m8_s41_m013", "task", "元旦天文台镜面巡检交流", "卢健原定安排的元旦天文台镜面巡检交流因雨雪封路已取消",
            {"assignee": "卢健", "task_status": "done", "close_reason": "cancelled", "importance": 3, "urgency": 3, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s41_n016", "卢健原定安排的元旦天文台镜面巡检交流因雨雪封路已正式取消不办了")], "2026-12-22T11:10:00+08:00", key="task:obs_exchange"),
        mem("m8_s41_m014", "task", "复核光学玻璃退火曲线台账", "卢健需在2027-01-10 16:00前复核光学玻璃退火曲线台账，等窑炉厂补发应力双折射报告",
            {"assignee": "卢健", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-10T16:00:00+08:00", "due_expression": "2027年1月10日下午四点",
             "blockers": ["等窑炉厂补发应力双折射报告"]},
            [ev_exact(nm, "m8_s41_n017", "卢健需在2027年1月10日下午四点前复核光学玻璃退火曲线台账，现在等窑炉厂补发应力双折射报告")],
            "2026-12-28T14:20:00+08:00", key="task:anneal_curve"),
        mem("m8_s41_m015", "semantic", "待定宿迁水晶原矿考察", "或许明年春天去宿迁考察水晶原矿基地（未敲定）",
            {"subject": "user", "predicate": "travel_plan", "value": "宿迁水晶原矿基地"},
            [ev_exact(nm, "m8_s41_n018", "或许明年春天去宿迁考察水晶原矿基地，目前行程尚未敲定")], "2026-12-19T15:30:00+08:00", key="user:suqian_plan", akind="uncertain"),
        mem("m8_s41_m016", "semantic", "旧暗室机械门锁编号", "旧暗室机械门锁编号6248",
            {"subject": "user", "predicate": "door_lock", "value": "6248"},
            [ev_exact(nm, "m8_s41_n019", "旧暗室机械门锁编号6248")], "2025-02-10T10:00:00+08:00", key="user:old_darkroom"),
        mem("m8_s41_m017", "semantic", "新防震镜坯运输箱存放位置", "新防震镜坯运输箱存放在西侧洁净库",
            {"subject": "user", "predicate": "case_location", "value": "西侧洁净库"},
            [ev_exact(nm, "m8_s41_n020", "新防震镜坯运输箱存放在西侧洁净库")], "2026-07-06T10:20:00+08:00", key="user:case_loc"),
        mem("m8_s41_m018", "semantic", "菲索激光干涉仪架设位置", "菲索激光干涉仪架设在检测室光学平台中央",
            {"subject": "user", "predicate": "interferometer_location", "value": "检测室光学平台中央"},
            [ev_exact(nm, "m8_s41_n021", "检测室光学平台中央架着一台菲索激光干涉仪")], "2026-05-12T13:40:00+08:00", key="user:interfero_loc"),
        mem("m8_s41_m019", "semantic", "2025年百级洁净间临时证", "2025年度百级洁净间临时进出证",
            {"subject": "user", "predicate": "cleanroom_pass", "value": "2025百级洁净间临时证",
             "valid_from": "2025-03-01T00:00:00+08:00", "valid_until": "2025-11-20T23:59:59+08:00"},
            [ev_exact(nm, "m8_s41_n022", "2025年度百级洁净间临时进出证已于2025年11月20日到期失效")], "2025-03-01T09:00:00+08:00", key="user:clean_2025"),
    ]

    versions = [
        ver("m8_s41_m001", 1, "当前居住地：南通崇川区", "2022年在南通崇川区常住", {"subject": "user", "predicate": "residence", "value": "南通崇川区"}, [e1], "2022-05-11T09:00:00+08:00", "created"),
        ver("m8_s41_m001", 2, "当前居住地：镇江润州区", "目前常住在镇江润州区", {"subject": "user", "predicate": "residence", "value": "镇江润州区"}, [e1, e2], "2025-07-14T10:00:00+08:00", "moved"),
        ver("m8_s41_m001", 3, "当前居住地：镇江润州区", "目前常住在镇江润州区", {"subject": "user", "predicate": "residence", "value": "镇江润州区"}, [e1, e2, e3], "2026-03-10T09:00:00+08:00", "Historical backfill (2019)"),
        ver("m8_s41_m002", 1, "当前工作单位：江海光学仪器厂", "2021年在江海光学仪器厂担任光学冷加工技师", {"subject": "user", "predicate": "workplace", "value": "江海光学仪器厂", "role": "光学冷加工技师"}, [e4], "2021-10-09T09:30:00+08:00", "created"),
        ver("m8_s41_m002", 2, "当前工作单位：润州精密光学实验室", "目前在润州精密光学实验室担任反射镜抛光主管", {"subject": "user", "predicate": "workplace", "value": "润州精密光学实验室", "role": "反射镜抛光主管"}, [e4, e5], "2025-08-05T14:00:00+08:00", "job_change"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
