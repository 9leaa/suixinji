"""Consistency space m8_sp_42 (rail acoustics & distillation, mirror Jiang Fan, Xu Mo / Xu Mobai)."""

from __future__ import annotations

from typing import Any

from eval.m8_consistency.helpers import ev_exact
from eval.m8_system.fixtures_helpers import mem, note, ver

SID = "m8_sp_42"


def build_space_42() -> dict[str, Any]:
    raw_notes = [
        note("m8_s42_n001", "2020年9月我在佛山禅城区常住，负责地铁隧道噪声采集。", "2020-09-12T09:00:00+08:00"),
        note("m8_s42_n002", "2024年7月我搬到中山石岐区定居，现在常住中山。", "2024-07-16T10:15:00+08:00"),
        note("m8_s42_n003", "2021年4月我入职岭南轨交声学所担任测试助理。", "2021-04-08T09:30:00+08:00"),
        note("m8_s42_n004", "2024年9月起我加入香山噪声控制研究院担任轨交降噪工程师。", "2024-09-03T14:00:00+08:00"),
        note("m8_s42_n005", "2021年11月时我业余热衷室内乒乓球直拍快攻。", "2021-11-18T19:30:00+08:00"),
        note("m8_s42_n006", "2025年1月起我改练公路轮滑耐力滑行，不过路面湿滑有积水时会改在室内踩动感单车。", "2025-01-19T18:00:00+08:00"),
        note("m8_s42_n007", "2026年5月14日我出差去江门进行高架桥声屏障实测两天，测得降噪量七分贝。", "2026-05-14T19:00:00+08:00"),
        note("m8_s42_n008", "植物精油蒸馏师江帆常住东莞松山湖，专做芳香植物提纯。", "2025-08-12T11:00:00+08:00"),
        note("m8_s42_n009", "江帆萃取柑橘类精油偏好冷压法，但木质香料必须改用水蒸气蒸馏。", "2025-08-13T15:20:00+08:00"),
        note("m8_s42_n010", "振动分析员许墨常住清远清城区，负责轮轨波磨频谱诊断。", "2026-01-11T10:00:00+08:00"),
        note("m8_s42_n011", "许墨轨旁采噪坚持用自由场电容话筒配防风罩，遇到阵雨天气改用防水声强探头。", "2026-01-12T14:30:00+08:00"),
        note("m8_s42_n012", "木刻版画师许墨白常住梅州梅江区，专做传统梨木套色版画。", "2026-02-09T13:10:00+08:00"),
        note("m8_s42_n013", "许墨白刻梨木版画偏好斜口平刀配油烟墨，但印宣纸套色改用水性矿物颜料。", "2026-02-10T16:40:00+08:00"),
        note("m8_s42_n014", "12月30日下午六点前我必须递交轻轨高架段声屏障评估报告，目前卡在夜间列车通过频谱数据尚未补录。", "2026-12-27T09:10:00+08:00"),
        note("m8_s42_n015", "尹涛负责校准的消声室参考声源已经在12月16日完成计量认证。", "2026-12-16T17:10:00+08:00"),
        note("m8_s42_n016", "尹涛原定采购移动式临时隔音围挡，因业主改建永久声屏障已放弃不买了。", "2026-12-13T11:20:00+08:00"),
        note("m8_s42_n017", "尹涛需在2027年1月9日下午五点前汇总地铁浮置板道床减振台账，现在等工务段补传弹簧刚度复测表。", "2026-12-28T15:10:00+08:00"),
        note("m8_s42_n018", "打算明年秋天赴肇庆踏勘新线声环境敏感点，目前项目立项尚未获批。", "2026-12-20T14:20:00+08:00"),
        note("m8_s42_n019", "声学实验室防潮铁柜存着一台布鲁尔声级校准器，出厂序列号和年检费用另由设备科登记。", "2026-04-22T10:30:00+08:00"),
        note("m8_s42_n020", "旧版2024消声室对外租用费率每小时六百元已废止停用。", "2025-05-01T09:00:00+08:00"),
    ]
    nm = {n["note_id"]: n for n in raw_notes}
    e1 = ev_exact(nm, "m8_s42_n001", "2020年9月我在佛山禅城区常住")
    e2 = ev_exact(nm, "m8_s42_n002", "2024年7月我搬到中山石岐区定居")
    e3 = ev_exact(nm, "m8_s42_n003", "2021年4月我入职岭南轨交声学所担任测试助理")
    e4 = ev_exact(nm, "m8_s42_n004", "2024年9月起我加入香山噪声控制研究院担任轨交降噪工程师")
    e5 = ev_exact(nm, "m8_s42_n005", "2021年11月时我业余热衷室内乒乓球直拍快攻")
    e6 = ev_exact(nm, "m8_s42_n006", "2025年1月起我改练公路轮滑耐力滑行，不过路面湿滑有积水时会改在室内踩动感单车")

    memories = [
        mem("m8_s42_m001", "semantic", "当前居住地：中山石岐区", "我目前常住在中山石岐区",
            {"subject": "user", "predicate": "residence", "value": "中山石岐区"}, [e1, e2],
            "2024-07-16T10:15:00+08:00", created_at="2020-09-12T09:00:00+08:00", key="user:residence", version=2),
        mem("m8_s42_m002", "semantic", "当前工作单位：香山噪声控制研究院", "我目前在香山噪声控制研究院担任轨交降噪工程师",
            {"subject": "user", "predicate": "workplace", "value": "香山噪声控制研究院", "role": "轨交降噪工程师"}, [e3, e4],
            "2024-09-03T14:00:00+08:00", created_at="2021-04-08T09:30:00+08:00", key="user:workplace", version=2),
        mem("m8_s42_m003", "preference", "当前运动习惯：公路轮滑耐力滑行", "改练公路轮滑耐力滑行，路面湿滑有积水时改在室内踩动感单车",
            {"subject": "user", "target": "公路轮滑耐力滑行", "polarity": "positive", "attitude": "喜欢练",
             "conditions": ["日常运动"], "exceptions": ["路面湿滑有积水时改在室内踩动感单车"]}, [e5, e6],
            "2025-01-19T18:00:00+08:00", created_at="2021-11-18T19:30:00+08:00", key="user:pref:sport", version=2),
        mem("m8_s42_m004", "episodic", "江门高架桥声屏障实测两天", "2026-05-14出差江门进行高架桥声屏障实测两天，测得降噪量七分贝",
            {"subject": "user", "event_summary": "高架桥声屏障实测", "location": "江门", "outcome": "测得降噪量七分贝"},
            [ev_exact(nm, "m8_s42_n007", "2026年5月14日我出差去江门进行高架桥声屏障实测两天，测得降噪量七分贝")],
            "2026-05-14T19:00:00+08:00", key="ep:jiangmen_barrier"),
        mem("m8_s42_m005", "semantic", "江帆居住地与职务", "江帆常住东莞松山湖，是专做芳香植物提纯的植物精油蒸馏师",
            {"subject": "江帆", "predicate": "residence", "value": "东莞松山湖", "role": "植物精油蒸馏师"},
            [ev_exact(nm, "m8_s42_n008", "植物精油蒸馏师江帆常住东莞松山湖，专做芳香植物提纯")], "2025-08-12T11:00:00+08:00", key="jiangfan:profile"),
        mem("m8_s42_m006", "preference", "江帆精油萃取工艺偏好", "江帆萃取柑橘类精油偏好冷压法，木质香料改用水蒸气蒸馏",
            {"subject": "江帆", "target": "冷压法萃取柑橘类精油", "polarity": "positive", "attitude": "偏好",
             "conditions": ["萃取柑橘类精油时"], "exceptions": ["木质香料必须改用水蒸气蒸馏"]},
            [ev_exact(nm, "m8_s42_n009", "江帆萃取柑橘类精油偏好冷压法，但木质香料必须改用水蒸气蒸馏")], "2025-08-13T15:20:00+08:00", key="jiangfan:pref:extract"),
        mem("m8_s42_m007", "semantic", "许墨居住地与职务", "许墨常住清远清城区，是负责轮轨波磨频谱诊断的振动分析员",
            {"subject": "许墨", "predicate": "residence", "value": "清远清城区", "role": "振动分析员（轮轨波磨诊断）"},
            [ev_exact(nm, "m8_s42_n010", "振动分析员许墨常住清远清城区，负责轮轨波磨频谱诊断")], "2026-01-11T10:00:00+08:00", key="xumo:profile"),
        mem("m8_s42_m008", "preference", "许墨轨旁采噪传声器习惯", "许墨轨旁采噪坚持用自由场电容话筒配防风罩，阵雨天改用防水声强探头",
            {"subject": "许墨", "target": "自由场电容话筒配防风罩", "polarity": "positive", "attitude": "坚持用",
             "conditions": ["轨旁采噪时"], "exceptions": ["遇到阵雨天气改用防水声强探头"]},
            [ev_exact(nm, "m8_s42_n011", "许墨轨旁采噪坚持用自由场电容话筒配防风罩，遇到阵雨天气改用防水声强探头")], "2026-01-12T14:30:00+08:00", key="xumo:pref:mic"),
        mem("m8_s42_m009", "semantic", "许墨白居住地与职务", "许墨白常住梅州梅江区，是专做传统梨木套色版画的木刻版画师",
            {"subject": "许墨白", "predicate": "residence", "value": "梅州梅江区", "role": "木刻版画师（梨木套色）"},
            [ev_exact(nm, "m8_s42_n012", "木刻版画师许墨白常住梅州梅江区，专做传统梨木套色版画")], "2026-02-09T13:10:00+08:00", key="xumobai:profile"),
        mem("m8_s42_m010", "preference", "许墨白版画雕刻与颜料习惯", "许墨白刻梨木版画偏好斜口平刀配油烟墨，印宣纸套色改用水性矿物颜料",
            {"subject": "许墨白", "target": "斜口平刀配油烟墨", "polarity": "positive", "attitude": "偏好",
             "conditions": ["刻梨木版画时"], "exceptions": ["印宣纸套色改用水性矿物颜料"]},
            [ev_exact(nm, "m8_s42_n013", "许墨白刻梨木版画偏好斜口平刀配油烟墨，但印宣纸套色改用水性矿物颜料")], "2026-02-10T16:40:00+08:00", key="xumobai:pref:print"),
        mem("m8_s42_m011", "task", "递交轻轨声屏障评估报告", "12月30日18:00前递交轻轨高架段声屏障评估报告，阻塞项为夜间列车通过频谱数据尚未补录",
            {"assignee": "self", "task_status": "todo", "close_reason": "", "importance": 5, "urgency": 5,
             "quadrant": "Q1_do_first", "due_at": "2026-12-30T18:00:00+08:00", "due_expression": "12月30日下午六点",
             "blockers": ["夜间列车通过频谱数据尚未补录"]},
            [ev_exact(nm, "m8_s42_n014", "12月30日下午六点前我必须递交轻轨高架段声屏障评估报告，目前卡在夜间列车通过频谱数据尚未补录")],
            "2026-12-27T09:10:00+08:00", key="task:barrier_report"),
        mem("m8_s42_m012", "task", "校准消声室参考声源", "尹涛负责校准的消声室参考声源已完成计量认证",
            {"assignee": "尹涛", "task_status": "done", "close_reason": "completed", "importance": 4, "urgency": 3, "quadrant": "Q2_schedule"},
            [ev_exact(nm, "m8_s42_n015", "尹涛负责校准的消声室参考声源已经在12月16日完成计量认证")], "2026-12-16T17:10:00+08:00", key="task:ref_source"),
        mem("m8_s42_m013", "task", "采购移动式临时隔音围挡", "尹涛原定采购移动式临时隔音围挡因改建永久声屏障已放弃",
            {"assignee": "尹涛", "task_status": "done", "close_reason": "dropped", "importance": 2, "urgency": 2, "quadrant": "Q4_eliminate"},
            [ev_exact(nm, "m8_s42_n016", "尹涛原定采购移动式临时隔音围挡，因业主改建永久声屏障已放弃不买了")], "2026-12-13T11:20:00+08:00", key="task:temp_fence"),
        mem("m8_s42_m014", "task", "汇总浮置板道床减振台账", "尹涛需在2027-01-09 17:00前汇总地铁浮置板道床减振台账，等工务段补传弹簧刚度复测表",
            {"assignee": "尹涛", "task_status": "todo", "close_reason": "", "importance": 4, "urgency": 2,
             "quadrant": "Q2_schedule", "due_at": "2027-01-09T17:00:00+08:00", "due_expression": "2027年1月9日下午五点",
             "blockers": ["等工务段补传弹簧刚度复测表"]},
            [ev_exact(nm, "m8_s42_n017", "尹涛需在2027年1月9日下午五点前汇总地铁浮置板道床减振台账，现在等工务段补传弹簧刚度复测表")],
            "2026-12-28T15:10:00+08:00", key="task:slab_track"),
        mem("m8_s42_m015", "semantic", "待定肇庆声环境踏勘立项", "打算明年秋天赴肇庆踏勘新线声环境敏感点（未获批）",
            {"subject": "user", "predicate": "survey_plan", "value": "肇庆新线声环境踏勘"},
            [ev_exact(nm, "m8_s42_n018", "打算明年秋天赴肇庆踏勘新线声环境敏感点，目前项目立项尚未获批")], "2026-12-20T14:20:00+08:00", key="user:zhaoqing_plan", akind="uncertain"),
        mem("m8_s42_m016", "semantic", "布鲁尔声级校准器存放位置", "布鲁尔声级校准器存放在声学实验室防潮铁柜",
            {"subject": "user", "predicate": "calibrator_location", "value": "声学实验室防潮铁柜"},
            [ev_exact(nm, "m8_s42_n019", "声学实验室防潮铁柜存着一台布鲁尔声级校准器")], "2026-04-22T10:30:00+08:00", key="user:calibrator_loc"),
        mem("m8_s42_m017", "semantic", "废止旧版消声室租用费率", "旧版2024消声室对外租用费率每小时六百元（已废止）",
            {"subject": "user", "predicate": "chamber_rate", "value": "每小时六百元"},
            [ev_exact(nm, "m8_s42_n020", "旧版2024消声室对外租用费率每小时六百元已废止停用")], "2025-05-01T09:00:00+08:00",
            key="user:old_chamber_rate", status="invalidated"),
    ]

    versions = [
        ver("m8_s42_m001", 1, "当前居住地：佛山禅城区", "2020年在佛山禅城区常住", {"subject": "user", "predicate": "residence", "value": "佛山禅城区"}, [e1], "2020-09-12T09:00:00+08:00", "created"),
        ver("m8_s42_m001", 2, "当前居住地：中山石岐区", "目前常住在中山石岐区", {"subject": "user", "predicate": "residence", "value": "中山石岐区"}, [e1, e2], "2024-07-16T10:15:00+08:00", "moved"),
        ver("m8_s42_m002", 1, "当前工作单位：岭南轨交声学所", "2021年在岭南轨交声学所担任测试助理", {"subject": "user", "predicate": "workplace", "value": "岭南轨交声学所", "role": "测试助理"}, [e3], "2021-04-08T09:30:00+08:00", "created"),
        ver("m8_s42_m002", 2, "当前工作单位：香山噪声控制研究院", "目前在香山噪声控制研究院担任轨交降噪工程师", {"subject": "user", "predicate": "workplace", "value": "香山噪声控制研究院", "role": "轨交降噪工程师"}, [e3, e4], "2024-09-03T14:00:00+08:00", "job_change"),
        ver("m8_s42_m003", 1, "运动习惯：室内乒乓球直拍快攻", "2021年业余热衷室内乒乓球直拍快攻", {"subject": "user", "target": "室内乒乓球直拍快攻", "polarity": "positive", "attitude": "热衷"}, [e5], "2021-11-18T19:30:00+08:00", "created"),
        ver("m8_s42_m003", 2, "当前运动习惯：公路轮滑耐力滑行", "改练公路轮滑耐力滑行，路面湿滑有积水时改在室内踩动感单车",
            {"subject": "user", "target": "公路轮滑耐力滑行", "polarity": "positive", "attitude": "喜欢练", "conditions": ["日常运动"], "exceptions": ["路面湿滑有积水时改在室内踩动感单车"]}, [e5, e6], "2025-01-19T18:00:00+08:00", "sport_changed"),
    ]
    return {"space_id": SID, "raw_notes": raw_notes, "memories": memories, "memory_versions": versions}
