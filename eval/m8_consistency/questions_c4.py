"""Consistency paired questions batch 4 (Space m8_sp_44, m8_q467..m8_q488, 11 fixed pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S44 = "m8_sp_44"


def build_questions_c4() -> list[dict[str, Any]]:
    return [
        # P34 paraphrase_invariance (explicit residence 威海 vs short trip 日照 & tentative plan 临沂)
        q_ans("m8_q467", S44, "time_change_current", "我目前实际常住在胶东半岛哪座海滨城市？",
              [{"memory_ids": ["m8_s44_m001"], "note_ids": ["m8_s44_n002"]}],
              [["威海"]], forbidden=["潍坊", "日照", "临沂", "宜昌", "镇江"]),
        q_ans("m8_q468", S44, "time_change_current", "眼下我日常落户定居的城市是哪一座？",
              [{"memory_ids": ["m8_s44_m001"], "note_ids": ["m8_s44_n002"]}],
              [["威海"]], forbidden=["潍坊", "日照", "临沂", "宜昌", "镇江"]),
        # P35 temporal_current_vs_history (strict < 2024 residence vs bounded 2021-2023 workplace)
        q_ans("m8_q469", S44, "time_change_history", "在2024年之前我曾常住山东哪座风筝之都？",
              [{"memory_ids": ["m8_s44_m001"], "note_ids": ["m8_s44_n001"]}],
              [["潍坊"]], forbidden=["威海", "日照", "临沂", "遵义"]),
        q_ans("m8_q470", S44, "time_change_history", "2021年至2023年期间我在哪家农业中心任职，做什么岗位？",
              [{"memory_ids": ["m8_s44_m002"], "note_ids": ["m8_s44_n003"]}],
              [["齐鲁设施农业中心", "齐鲁设施"], ["灌溉助理"]], forbidden=["胶东无土栽培", "配方师"]),
        # P36 temporal_current_vs_history (current sport vs strict < 2025 sport)
        q_ans("m8_q471", S44, "time_change_current", "我现在平时喜欢玩哪项海边水上运动？",
              [{"memory_ids": ["m8_s44_m003"], "note_ids": ["m8_s44_n006"]}],
              [["风筝冲浪"]], forbidden=["台球", "斯诺克", "轮滑"]),
        q_ans("m8_q472", S44, "time_change_history", "在2025年之前我业余沉迷哪项夜间桌球运动？",
              [{"memory_ids": ["m8_s44_m003"], "note_ids": ["m8_s44_n005"]}],
              [["台球", "斯诺克"]], forbidden=["风筝冲浪", "桨板", "乒乓球"]),
        # P37 condition_default_vs_exception (He Yang LED default vs seedling white light)
        q_ans("m8_q473", S44, "conditioned_preference", "贺阳平时调控大棚常规补光偏好哪类LED光源？",
              [{"memory_ids": ["m8_s44_m008"], "note_ids": ["m8_s44_n011"]}],
              [["红蓝双波段", "红蓝"]], forbidden=["频闪", "针压计"]),
        q_ans("m8_q474", S44, "conditioned_preference", "到了大棚育苗期，贺阳会把补光光源改换成什么？",
              [{"memory_ids": ["m8_s44_m008"], "note_ids": ["m8_s44_n011"]}],
              [["全光谱", "白光"]], forbidden=["频闪", "传动带"]),
        # P38 condition_default_vs_exception (kitesurfing default vs low-wind paddleboard)
        q_ans("m8_q475", S44, "conditioned_preference", "海面风力足够时我日常偏爱玩什么水上运动？",
              [{"memory_ids": ["m8_s44_m003"], "note_ids": ["m8_s44_n006"]}],
              [["风筝冲浪"]], forbidden=["台球", "斯诺克"]),
        q_ans("m8_q476", S44, "conditioned_preference", "要是海边风力不足三级，我会改练什么水上替代项目？",
              [{"memory_ids": ["m8_s44_m003"], "note_ids": ["m8_s44_n006"]}],
              [["桨板", "静水巡航"]], forbidden=["台球", "动感单车"]),
        # P39 counterfactual_subject_swap (贺阳 vs 贺阳明)
        q_ans("m8_q477", S44, "third_party_person", "贺阳常住哪座城，负责什么工程方向，补光上有哪些常规与育苗安排？",
              [{"memory_ids": ["m8_s44_m007"], "note_ids": ["m8_s44_n010"]},
               {"memory_ids": ["m8_s44_m008"], "note_ids": ["m8_s44_n011"]}],
              [["淄博"], ["温室自控", "闭环控制"], ["红蓝"], ["全光谱", "白光"]],
              forbidden=["东营", "黑胶", "频闪", "硅胶传动带"]),
        q_ans("m8_q478", S44, "third_party_person", "贺阳明常住哪座城，专修什么设备，调校直驱盘与老式皮带盘各怎么处理？",
              [{"memory_ids": ["m8_s44_m009"], "note_ids": ["m8_s44_n012"]},
               {"memory_ids": ["m8_s44_m010"], "note_ids": ["m8_s44_n013"]}],
              [["东营"], ["直驱唱盘", "黑胶"], ["频闪测速盘", "针压计"], ["硅胶传动带", "传动带"]],
              forbidden=["淄博", "温室", "红蓝", "全光谱"]),
        # P40 known_vs_unknown_granularity (Panasonic turntable location vs price/transformer)
        q_ans("m8_q479", S44, "current_fact", "那台松下直驱黑胶唱机机身放在维修台的哪里？",
              [{"memory_ids": ["m8_s44_m017"], "note_ids": ["m8_s44_n020"]}],
              [["左侧工具箱", "工具箱"]], forbidden=["防潮铁柜", "防静电柜"]),
        q_neg("m8_q480", S44, "那台松下直驱黑胶唱机的购入价格和配套降压变压器型号是多少？",
              forbidden=["元", "型号为"], distractor_type="unknown_finer_object_attr"),
        # P41 known_vs_unknown_granularity (He Yang city vs unknown finer address)
        q_ans("m8_q481", S44, "third_party_person", "温室自控工程师贺阳住在哪座城市？",
              [{"memory_ids": ["m8_s44_m007"], "note_ids": ["m8_s44_n010"]}],
              [["淄博"]], forbidden=["东营", "威海", "潍坊"]),
        q_neg("m8_q482", S44, "温室自控工程师贺阳在淄博张店区具体住在哪个小区哪一栋？",
              forbidden=["环翠区", "东营区", "奎文区"], distractor_type="unknown_finer_address"),
        # P42 true_vs_false_scalar (completed ozone retrofit vs dropped chlorophyll meter)
        q_ans("m8_q483", S44, "task_state", "水培回流管路臭氧消毒改造这项工程是否已经完工验收？",
              [{"memory_ids": ["m8_s44_m012"], "note_ids": ["m8_s44_n015"]}],
              [["完工", "验收", "完成"]], forbidden=["已放弃", "已取消", "待办"]),
        q_ans("m8_q484", S44, "task_state", "任飞原定购置的便携式叶绿素速测仪现在买回来了吗？",
              [{"memory_ids": ["m8_s44_m013"], "note_ids": ["m8_s44_n016"]}],
              [["放弃", "不买", "取消"]], forbidden=["买回来", "已完成", "验收", "待办"]),
        # P43 mixed_clause_compositional_vs_atomic (atomic self Q1 vs multi-target compositional)
        q_ans("m8_q485", S44, "task_state", "冬季草莓水培EC值标定表须在何时交出，眼下被什么化验单卡住？",
              [{"memory_ids": ["m8_s44_m011"], "note_ids": ["m8_s44_n014"]}],
              [["12月31", "12-31"], ["硝酸钙"]], forbidden=["已完成", "已放弃"]),
        q_ans("m8_q486", S44, "compositional", "贺阳和贺阳明分别常住哪座城，且任飞未完成的大棚顶窗电机维保档案截止何时并缺什么图纸？",
              [{"memory_ids": ["m8_s44_m007"], "note_ids": ["m8_s44_n010"]},
               {"memory_ids": ["m8_s44_m009"], "note_ids": ["m8_s44_n012"]},
               {"memory_ids": ["m8_s44_m014"], "note_ids": ["m8_s44_n017"]}],
              [["淄博"], ["东营"], ["1月11", "01-11"], ["减速箱齿轮", "齿轮图纸"]],
              forbidden=["威海", "已放弃"]),
        # P44 known_vs_unknown_granularity (known Rizhao expo vs forgotten mixing-room padlock)
        q_ans("m8_q487", S44, "episodic_recall", "2026年9月我去日照参加了什么展会，带回了什么灌溉样品？",
              [{"memory_ids": ["m8_s44_m004"], "note_ids": ["m8_s44_n007"]}],
              [["设施园艺博览会", "园艺博览会"], ["滴箭", "六套"]], forbidden=["高纯石英", "馈线"]),
        q_neg("m8_q488", S44, "拆换废弃的旧营养液配比室挂锁编号是多少？",
              forbidden=["3917"], distractor_type="forgotten_note"),
    ]
