"""Consistency paired questions batch 1 (Space m8_sp_41, m8_q401..m8_q422, 11 fixed pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S41 = "m8_sp_41"


def build_questions_c1() -> list[dict[str, Any]]:
    return [
        # P01 paraphrase_invariance (explicit residence vs short trip 丽水/连云港 & tentative plan 宿迁)
        q_ans("m8_q401", S41, "time_change_current", "我当前正式定居在江苏哪座城市？",
              [{"memory_ids": ["m8_s41_m001"], "note_ids": ["m8_s41_n002"]}],
              [["镇江"]], forbidden=["南通", "徐州", "连云港", "宿迁", "中山"]),
        q_ans("m8_q402", S41, "time_change_current", "眼下我平时安家落脚的城市在哪里？",
              [{"memory_ids": ["m8_s41_m001"], "note_ids": ["m8_s41_n002"]}],
              [["镇江"]], forbidden=["南通", "徐州", "连云港", "宿迁", "中山"]),
        # P02 temporal_current_vs_history (workplace current vs bounded 2021-2024)
        q_ans("m8_q403", S41, "time_change_current", "我现在供职于哪家光学实验室，担任什么职务？",
              [{"memory_ids": ["m8_s41_m002"], "note_ids": ["m8_s41_n005"]}],
              [["润州精密光学", "润州"], ["反射镜抛光主管", "抛光主管"]], forbidden=["江海光学", "冷加工技师"]),
        q_ans("m8_q404", S41, "time_change_history", "2021年至2024年期间我在哪家仪器厂任职，做什么岗位？",
              [{"memory_ids": ["m8_s41_m002"], "note_ids": ["m8_s41_n004"]}],
              [["江海光学仪器厂", "江海光学"], ["冷加工技师", "技师"]], forbidden=["润州精密光学", "抛光主管"]),
        # P03 temporal_current_vs_history (strict < 2022 backfill vs strict < 2019 unknown)
        q_ans("m8_q405", S41, "time_change_history", "在2022年之前我曾落脚住过哪座苏北城市？",
              [{"memory_ids": ["m8_s41_m001"], "note_ids": ["m8_s41_n003"]}],
              [["徐州"]], forbidden=["南通", "镇江", "连云港", "佛山"]),
        q_neg("m8_q406", S41, "在2019年之前我长居在哪座城市？",
              forbidden=["徐州", "南通", "镇江"], distractor_type="strict_before_year_unknown"),
        # P04 condition_default_vs_exception (polishing default vs <10cm eyepiece exception)
        q_ans("m8_q407", S41, "conditioned_preference", "抛光非球面主镜平时惯用什么抛光耗材与盘面？",
              [{"memory_ids": ["m8_s41_m006"], "note_ids": ["m8_s41_n009"]}],
              [["氧化铈"], ["沥青抛光盘", "沥青"]], forbidden=["冷压法", "竹帘"]),
        q_ans("m8_q408", S41, "conditioned_preference", "当镜片口径小于十厘米需要抛光目镜时，我会改用哪种垫片？",
              [{"memory_ids": ["m8_s41_m006"], "note_ids": ["m8_s41_n009"]}],
              [["聚氨酯垫片", "聚氨酯"]], forbidden=["冷压法", "防风罩"]),
        # P05 counterfactual_subject_swap (江帆 vs 江帆远)
        q_ans("m8_q409", S41, "third_party_person", "江帆常住哪座城，镀膜前清洗与高湿天气分别怎么处理？",
              [{"memory_ids": ["m8_s41_m007"], "note_ids": ["m8_s41_n010"]},
               {"memory_ids": ["m8_s41_m008"], "note_ids": ["m8_s41_n011"]}],
              [["盐城"], ["去离子水", "超声波"], ["基片检验", "暂停蒸镀"]],
              forbidden=["泰州", "东莞", "竹帘", "冷压法", "水蒸气"]),
        q_ans("m8_q410", S41, "third_party_person", "江帆远常住哪座城，抄纸捞帘与严冬水面结冰时各怎么操作？",
              [{"memory_ids": ["m8_s41_m009"], "note_ids": ["m8_s41_n012"]},
               {"memory_ids": ["m8_s41_m010"], "note_ids": ["m8_s41_n013"]}],
              [["泰州"], ["竹帘", "冷泉水"], ["室内温池", "温池"]],
              forbidden=["盐城", "东莞", "超声波", "冷压法"]),
        # P06 known_vs_unknown_granularity (interferometer location vs price/cert)
        q_ans("m8_q411", S41, "current_fact", "菲索激光干涉仪架设在检测室的什么位置？",
              [{"memory_ids": ["m8_s41_m018"], "note_ids": ["m8_s41_n021"]}],
              [["光学平台中央", "光学平台"]], forbidden=["洁净库", "防潮铁柜"]),
        q_neg("m8_q412", S41, "那台菲索激光干涉仪的采购单价和校准证书编号是多少？",
              forbidden=["万元", "证书编号为"], distractor_type="unknown_finer_object_attr"),
        # P07 known_vs_unknown_granularity (new case location vs redacted old crate ID)
        q_ans("m8_q413", S41, "current_fact", "新的防震镜坯运输箱目前存放在哪里？",
              [{"memory_ids": ["m8_s41_m017"], "note_ids": ["m8_s41_n020"]}],
              [["西侧洁净库", "洁净库"]], forbidden=["OPT-39", "光学平台"]),
        q_neg("m8_q414", S41, "报废注销的旧送检箱编号是多少？",
              forbidden=["OPT-39", "opt-39"], distractor_type="redacted_span"),
        # P08 true_vs_false_scalar (completed HEPA filter vs cancelled observatory exchange)
        q_ans("m8_q415", S41, "task_state", "抛光间超净台高效滤网更换这件事办完验收了吗？",
              [{"memory_ids": ["m8_s41_m012"], "note_ids": ["m8_s41_n015"]}],
              [["完工", "验收", "完成"]], forbidden=["已取消", "未完成", "待办"]),
        q_ans("m8_q416", S41, "task_state", "卢健安排的元旦天文台镜面巡检交流目前是不是已经完成？",
              [{"memory_ids": ["m8_s41_m013"], "note_ids": ["m8_s41_n016"]}],
              [["取消", "不办"]], forbidden=["已完成", "已经完成", "完工", "验收"]),
        # P09 mixed_clause_compositional_vs_atomic (atomic Q1 task vs 3-target compositional)
        q_ans("m8_q417", S41, "task_state", "主镜面形干涉检测报告须在何时递交，眼下被什么堵住？",
              [{"memory_ids": ["m8_s41_m011"], "note_ids": ["m8_s41_n014"]}],
              [["12月31", "12-31"], ["参考平晶", "干涉仪"]], forbidden=["已完成", "已取消"]),
        q_ans("m8_q418", S41, "compositional", "江帆和江帆远分别住哪座城，且卢健未完成的退火曲线台账截止何时并卡在哪？",
              [{"memory_ids": ["m8_s41_m007"], "note_ids": ["m8_s41_n010"]},
               {"memory_ids": ["m8_s41_m009"], "note_ids": ["m8_s41_n012"]},
               {"memory_ids": ["m8_s41_m014"], "note_ids": ["m8_s41_n017"]}],
              [["盐城"], ["泰州"], ["1月10", "01-10"], ["应力双折射", "窑炉厂"]],
              forbidden=["东莞", "已取消"]),
        # P10 paraphrase_invariance (hypernym pet vs direct pet)
        q_ans("m8_q419", S41, "current_fact", "家里养的小型啮齿宠物取了什么名字？",
              [{"memory_ids": ["m8_s41_m004"], "note_ids": ["m8_s41_n007"]}],
              [["粟米"]], forbidden=["栗壳", "刺猬"]),
        q_ans("m8_q420", S41, "current_fact", "我养的小仓鼠叫什么名字？",
              [{"memory_ids": ["m8_s41_m004"], "note_ids": ["m8_s41_n007"]}],
              [["粟米"]], forbidden=["栗壳", "刺猬"]),
        # P11 known_vs_unknown_granularity (known quartz trip vs forgotten darkroom lock)
        q_ans("m8_q421", S41, "episodic_recall", "2026年6月我去连云港出差考察了什么，带回了什么样品？",
              [{"memory_ids": ["m8_s41_m003"], "note_ids": ["m8_s41_n006"]}],
              [["高纯石英", "石英矿"], ["熔融石英", "四块"]], forbidden=["声屏障", "馈线"]),
        q_neg("m8_q422", S41, "拆除停用的旧暗室机械门锁编号是多少？",
              forbidden=["6248"], distractor_type="forgotten_note"),
    ]
