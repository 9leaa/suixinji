"""Consistency paired questions batch 3 (Space m8_sp_43, m8_q445..m8_q466, 11 fixed pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S43 = "m8_sp_43"


def build_questions_c3() -> list[dict[str, Any]]:
    return [
        # P23 paraphrase_invariance (explicit residence 宜昌 vs short trip 恩施)
        q_ans("m8_q445", S43, "time_change_current", "我现在正式定居在湖北哪座江城？",
              [{"memory_ids": ["m8_s43_m001"], "note_ids": ["m8_s43_n002"]}],
              [["宜昌"]], forbidden=["遵义", "恩施", "威海", "中山"]),
        q_ans("m8_q446", S43, "time_change_current", "眼下我平时安家常住的地方是哪座城市？",
              [{"memory_ids": ["m8_s43_m001"], "note_ids": ["m8_s43_n002"]}],
              [["宜昌"]], forbidden=["遵义", "恩施", "威海", "中山"]),
        # P24 temporal_current_vs_history (strict < 2024 residence vs bounded 2021-2024 hobby)
        q_ans("m8_q447", S43, "time_change_history", "在2024年之前我常住哪座黔北城市？",
              [{"memory_ids": ["m8_s43_m001"], "note_ids": ["m8_s43_n001"]}],
              [["遵义"]], forbidden=["宜昌", "恩施", "佛山", "徐州"]),
        q_ans("m8_q448", S43, "time_change_history", "2021年至2024年期间我业余痴迷哪项模型手工？",
              [{"memory_ids": ["m8_s43_m003"], "note_ids": ["m8_s43_n004"]}],
              [["舰船拼装", "模型舰船", "舰船"]], forbidden=["太极", "八段锦", "斯诺克"]),
        # P25 temporal_current_vs_history (bounded 2020-2023 workplace vs strict < 2020 unknown)
        q_ans("m8_q449", S43, "time_change_history", "2020年至2023年期间我在哪所气象站任职，做什么岗位？",
              [{"memory_ids": ["m8_s43_m002"], "note_ids": ["m8_s43_n003"]}],
              [["黔北水文气象站", "黔北"], ["观测值班员", "值班员"]], forbidden=["峡江气象观测台", "雷达维护"]),
        q_neg("m8_q450", S43, "在2020年之前我常住在哪座山城？",
              forbidden=["遵义", "宜昌", "恩施"], distractor_type="strict_before_year_unknown"),
        # P26 counterfactual_subject_swap (mirror 许墨 in S43 vs absent cross-space 许墨白 in S43)
        q_ans("m8_q451", S43, "third_party_person", "许墨常住哪里，劈篾与编细丝茶漏分别选用什么竹材？",
              [{"memory_ids": ["m8_s43_m007"], "note_ids": ["m8_s43_n009"]},
               {"memory_ids": ["m8_s43_m008"], "note_ids": ["m8_s43_n010"]}],
              [["乐山", "峨眉山"], ["老慈竹", "慈竹"], ["薄壁水竹", "水竹"]],
              forbidden=["清远", "梅州", "话筒", "平刀", "矿物颜料"]),
        q_neg("m8_q452", S43, "许墨白常住哪座城市，刻版画偏好什么刀具？",
              forbidden=["梅州", "斜口平刀", "油烟墨", "乐山", "老慈竹"], distractor_type="cross_space_lookalike"),
        # P27 counterfactual_subject_swap (范青 vs 范青松)
        q_ans("m8_q453", S43, "third_party_person", "范青住在哪座城，登塔检修天线与雷暴临近各遵守什么安全规程？",
              [{"memory_ids": ["m8_s43_m009"], "note_ids": ["m8_s43_n011"]},
               {"memory_ids": ["m8_s43_m010"], "note_ids": ["m8_s43_n012"]}],
              [["襄阳"], ["双钩防坠安全带", "安全带"], ["撤回机房", "严禁登塔"]],
              forbidden=["十堰", "苔藓", "牛皮纸", "硅胶"]),
        q_ans("m8_q454", S43, "third_party_person", "范青松住在哪座城，常规采集苔藓与高湿雾天各怎么干燥标本？",
              [{"memory_ids": ["m8_s43_m011"], "note_ids": ["m8_s43_n013"]},
               {"memory_ids": ["m8_s43_m012"], "note_ids": ["m8_s43_n014"]}],
              [["十堰"], ["牛皮纸", "常温风干"], ["硅胶干燥箱", "干燥箱"]],
              forbidden=["襄阳", "安全带", "多普勒"]),
        # P28 condition_default_vs_exception (taiji default vs cold-knee seated breathing)
        q_ans("m8_q455", S43, "conditioned_preference", "我现在身体状态正常时业余练哪类传统养生功法？",
              [{"memory_ids": ["m8_s43_m003"], "note_ids": ["m8_s43_n005"]}],
              [["太极推手", "八段锦", "太极"]], forbidden=["舰船", "动感单车"]),
        q_ans("m8_q456", S43, "conditioned_preference", "一旦膝盖受凉发紧，我会停做低架弓步改练什么动作？",
              [{"memory_ids": ["m8_s43_m003"], "note_ids": ["m8_s43_n005"]}],
              [["坐姿吐纳", "吐纳"]], forbidden=["舰船", "桨板"]),
        # P29 paraphrase_invariance (kiwi allergy direct vs colloquial fruit paraphrase)
        q_ans("m8_q457", S43, "current_fact", "我对猕猴桃的哪个部位过敏，切果时必须戴什么？",
              [{"memory_ids": ["m8_s43_m005"], "note_ids": ["m8_s43_n007"]}],
              [["绒毛"], ["薄膜手套", "一次性"]], forbidden=["松香", "活性炭"]),
        q_ans("m8_q458", S43, "current_fact", "处理哪种带毛水果时我会皮肤过敏，需要佩戴什么防护？",
              [{"memory_ids": ["m8_s43_m005"], "note_ids": ["m8_s43_n007"]}],
              [["猕猴桃"], ["薄膜手套", "一次性"]], forbidden=["松香", "活性炭"]),
        # P30 known_vs_unknown_granularity (Keysight analyzer placement vs lease/expiry)
        q_ans("m8_q459", S43, "current_fact", "机房那台是德频谱分析仪存放在什么柜子里？",
              [{"memory_ids": ["m8_s43_m017"], "note_ids": ["m8_s43_n019"]}],
              [["防静电柜"]], forbidden=["防潮铁柜", "工具箱"]),
        q_neg("m8_q460", S43, "那台是德频谱分析仪的租赁单价和下次校准到期日是多少？",
              forbidden=["万元", "千元", "到期日为"], distractor_type="unknown_finer_object_attr"),
        # P31 true_vs_false_scalar (completed generator test vs cancelled weather balloon)
        q_ans("m8_q461", S43, "task_state", "雷达机房柴油备用发电机带载试车是否已经通过验收？",
              [{"memory_ids": ["m8_s43_m015"], "note_ids": ["m8_s43_n017"]}],
              [["通过", "验收", "完成"]], forbidden=["已取消", "未完成", "待办"]),
        q_ans("m8_q462", S43, "task_state", "崔明原定组织的高山探空气球夜间比对如期完成了吗？",
              [{"memory_ids": ["m8_s43_m016"], "note_ids": ["m8_s43_n018"]}],
              [["取消", "不办"]], forbidden=["已完成", "通过验收", "如期完成"]),
        # P32 mixed_clause_compositional_vs_atomic (atomic Cui Ming Q1 vs 3-target compositional)
        q_ans("m8_q463", S43, "task_state", "崔明经手的多普勒雷达冬季防冰巡检表何时截止，目前卡在哪项硬件？",
              [{"memory_ids": ["m8_s43_m013"], "note_ids": ["m8_s43_n015"]}],
              [["12月31", "12-31"], ["加热丝", "天线罩"]], forbidden=["已完成", "已取消"]),
        q_ans("m8_q464", S43, "compositional", "范青和范青松分别常住哪座城，且我自己寄送气压计校准证书复印件的截止日是哪天？",
              [{"memory_ids": ["m8_s43_m009"], "note_ids": ["m8_s43_n011"]},
               {"memory_ids": ["m8_s43_m011"], "note_ids": ["m8_s43_n013"]},
               {"memory_ids": ["m8_s43_m014"], "note_ids": ["m8_s43_n016"]}],
              [["襄阳"], ["十堰"], ["1月7", "01-07"]], forbidden=["乐山", "已取消"]),
        # P33 known_vs_unknown_granularity (known Enshi trip vs expired 2025 tower pass 2026 renewal)
        q_ans("m8_q465", S43, "episodic_recall", "2026年8月我去恩施高山雷达站抢修了什么，取得了什么结果？",
              [{"memory_ids": ["m8_s43_m006"], "note_ids": ["m8_s43_n008"]}],
              [["馈线"], ["双偏振", "回波信号"]], forbidden=["声屏障", "滴箭"]),
        q_neg("m8_q466", S43, "2026年度高空雷达塔登高新作业证的证件编号和签发人是谁？",
              forbidden=["2025雷达塔登高临时证", "仍然有效", "目前有效"], distractor_type="expired_credential_unknown_renewal"),
    ]
