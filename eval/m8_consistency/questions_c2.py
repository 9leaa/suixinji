"""Consistency paired questions batch 2 (Space m8_sp_42, m8_q423..m8_q444, 11 fixed pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S42 = "m8_sp_42"


def build_questions_c2() -> list[dict[str, Any]]:
    return [
        # P12 paraphrase_invariance (explicit residence 中山 vs short trip 江门 & tentative plan 肇庆)
        q_ans("m8_q423", S42, "time_change_current", "我现在实际定居在珠三角哪座城市？",
              [{"memory_ids": ["m8_s42_m001"], "note_ids": ["m8_s42_n002"]}],
              [["中山"]], forbidden=["佛山", "江门", "肇庆", "镇江", "宜昌"]),
        q_ans("m8_q424", S42, "time_change_current", "目前我平时居家落户在哪座城市？",
              [{"memory_ids": ["m8_s42_m001"], "note_ids": ["m8_s42_n002"]}],
              [["中山"]], forbidden=["佛山", "江门", "肇庆", "镇江", "宜昌"]),
        # P13 temporal_current_vs_history (sport current vs strict < 2025)
        q_ans("m8_q425", S42, "time_change_current", "我现在平时日常练哪项户外耐力运动？",
              [{"memory_ids": ["m8_s42_m003"], "note_ids": ["m8_s42_n006"]}],
              [["公路轮滑", "轮滑"]], forbidden=["乒乓球", "直拍", "风筝冲浪"]),
        q_ans("m8_q426", S42, "time_change_history", "在2025年之前我业余热衷什么室内球类运动？",
              [{"memory_ids": ["m8_s42_m003"], "note_ids": ["m8_s42_n005"]}],
              [["乒乓球", "直拍快攻"]], forbidden=["轮滑", "动感单车", "斯诺克"]),
        # P14 temporal_current_vs_history (strict < 2024 residence vs bounded 2021-2023 workplace)
        q_ans("m8_q427", S42, "time_change_history", "在2024年之前我曾常住哪座广府城市？",
              [{"memory_ids": ["m8_s42_m001"], "note_ids": ["m8_s42_n001"]}],
              [["佛山"]], forbidden=["中山", "江门", "肇庆", "徐州"]),
        q_ans("m8_q428", S42, "time_change_history", "2021年至2023年期间我在哪所声学机构任职，做什么岗位？",
              [{"memory_ids": ["m8_s42_m002"], "note_ids": ["m8_s42_n003"]}],
              [["岭南轨交声学所", "岭南轨交"], ["测试助理"]], forbidden=["香山噪声控制", "降噪工程师"]),
        # P15 counterfactual_subject_swap (mirror 江帆 in S42 vs absent cross-space 江帆远 in S42)
        q_ans("m8_q429", S42, "third_party_person", "江帆常住哪里，萃取柑橘类精油和木质香料各用什么工艺？",
              [{"memory_ids": ["m8_s42_m005"], "note_ids": ["m8_s42_n008"]},
               {"memory_ids": ["m8_s42_m006"], "note_ids": ["m8_s42_n009"]}],
              [["东莞", "松山湖"], ["冷压法", "冷压"], ["水蒸气蒸馏", "水蒸气"]],
              forbidden=["盐城", "泰州", "镀膜", "超声波", "竹帘"]),
        q_neg("m8_q430", S42, "江帆远常住哪个城市，冬天抄纸怎么操作？",
              forbidden=["泰州", "竹帘", "温池", "东莞", "冷压法"], distractor_type="cross_space_lookalike"),
        # P16 counterfactual_subject_swap (许墨 vs 许墨白)
        q_ans("m8_q431", S42, "third_party_person", "许墨住在哪座城，轨旁采噪常规与阵雨天各用什么传声器？",
              [{"memory_ids": ["m8_s42_m007"], "note_ids": ["m8_s42_n010"]},
               {"memory_ids": ["m8_s42_m008"], "note_ids": ["m8_s42_n011"]}],
              [["清远"], ["电容话筒", "自由场"], ["声强探头", "防水"]],
              forbidden=["梅州", "乐山", "平刀", "慈竹", "水竹"]),
        q_ans("m8_q432", S42, "third_party_person", "许墨白住在哪座城，刻梨木版画与印宣纸套色分别偏好什么工具颜料？",
              [{"memory_ids": ["m8_s42_m009"], "note_ids": ["m8_s42_n012"]},
               {"memory_ids": ["m8_s42_m010"], "note_ids": ["m8_s42_n013"]}],
              [["梅州"], ["斜口平刀", "油烟墨"], ["水性矿物颜料", "矿物颜料"]],
              forbidden=["清远", "乐山", "话筒", "探头", "慈竹"]),
        # P17 condition_default_vs_exception (rollerblade vs wet-road indoor cycling)
        q_ans("m8_q433", S42, "conditioned_preference", "天气干燥路况正常时我日常练哪项滑行运动？",
              [{"memory_ids": ["m8_s42_m003"], "note_ids": ["m8_s42_n006"]}],
              [["公路轮滑", "轮滑"]], forbidden=["乒乓球", "桨板"]),
        q_ans("m8_q434", S42, "conditioned_preference", "如果户外路面湿滑有积水，我会改做什么室内替代运动？",
              [{"memory_ids": ["m8_s42_m003"], "note_ids": ["m8_s42_n006"]}],
              [["动感单车", "单车"]], forbidden=["乒乓球", "坐姿吐纳"]),
        # P18 known_vs_unknown_granularity (Bruel calibrator location vs serial/fee)
        q_ans("m8_q435", S42, "current_fact", "声学实验室那台布鲁尔声级校准器存放在哪里？",
              [{"memory_ids": ["m8_s42_m016"], "note_ids": ["m8_s42_n019"]}],
              [["防潮铁柜", "铁柜"]], forbidden=["防静电柜", "工具箱"]),
        q_neg("m8_q436", S42, "那台布鲁尔声级校准器的出厂序列号和每年年检费用是多少？",
              forbidden=["序列号为", "年检费为", "元"], distractor_type="unknown_finer_object_attr"),
        # P19 known_vs_unknown_granularity (Xu Mo city vs Xu Mo street/building)
        q_ans("m8_q437", S42, "third_party_person", "振动分析员许墨常住哪座城市？",
              [{"memory_ids": ["m8_s42_m007"], "note_ids": ["m8_s42_n010"]}],
              [["清远"]], forbidden=["梅州", "乐山", "中山"]),
        q_neg("m8_q438", S42, "振动分析员许墨在清远清城区具体住在哪条路几号楼？",
              forbidden=["石岐区", "梅江区", "松山湖"], distractor_type="unknown_finer_address"),
        # P20 true_vs_false_scalar (completed reference source vs dropped temp noise fence)
        q_ans("m8_q439", S42, "task_state", "尹涛负责的消声室参考声源校准完成计量认证了吗？",
              [{"memory_ids": ["m8_s42_m012"], "note_ids": ["m8_s42_n015"]}],
              [["完成", "计量认证"]], forbidden=["已放弃", "已取消", "待办"]),
        q_ans("m8_q440", S42, "task_state", "尹涛原定采购的移动式临时隔音围挡现在买回来了吗？",
              [{"memory_ids": ["m8_s42_m013"], "note_ids": ["m8_s42_n016"]}],
              [["放弃", "不买", "取消"]], forbidden=["买回来", "已完成", "验收", "待办"]),
        # P21 mixed_clause_compositional_vs_atomic (atomic Q1 task vs multi-clause compositional)
        q_ans("m8_q441", S42, "task_state", "轻轨高架段声屏障评估报告须在何时递交，目前卡在何处？",
              [{"memory_ids": ["m8_s42_m011"], "note_ids": ["m8_s42_n014"]}],
              [["12月30", "12-30"], ["夜间列车", "频谱数据"]], forbidden=["已完成", "已放弃"]),
        q_ans("m8_q442", S42, "compositional", "我现在在哪家研究院担任什么职务，且尹涛未完成的浮置板道床台账截止何时并缺什么表？",
              [{"memory_ids": ["m8_s42_m002"], "note_ids": ["m8_s42_n004"]},
               {"memory_ids": ["m8_s42_m014"], "note_ids": ["m8_s42_n017"]}],
              [["香山噪声控制", "香山"], ["降噪工程师"], ["1月9", "01-09"], ["弹簧刚度", "工务段"]],
              forbidden=["岭南轨交", "已放弃"]),
        # P22 known_vs_unknown_granularity (known Jiangmen trip vs invalidated chamber fee)
        q_ans("m8_q443", S42, "episodic_recall", "2026年5月我出差去江门做了什么实测，测得降噪量多少？",
              [{"memory_ids": ["m8_s42_m004"], "note_ids": ["m8_s42_n007"]}],
              [["声屏障", "高架桥"], ["七分贝", "7分贝"]], forbidden=["石英矿", "馈线"]),
        q_neg("m8_q444", S42, "消声室目前对外执行的新租用费率是每小时多少钱？",
              forbidden=["六百", "600"], distractor_type="invalidated_card"),
    ]
