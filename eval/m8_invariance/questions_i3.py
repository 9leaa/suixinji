"""Paired metamorphic questions for Space 73 (m8_q765..m8_q784, 10 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_73"


def build_questions_i3() -> list[dict[str, Any]]:
    return [
        # P23: intro_clause_invariance
        q_ans("m8_q765", S, "current_fact", "我目前定居在哪座城市？",
              [{"memory_ids": ["m8_s73_m001"], "note_ids": ["m8_s73_n001"]}],
              [["酒泉"]], forbidden=["金昌", "平凉", "嘉峪关"], max_mems=1, max_notes=1),
        q_ans("m8_q766", S, "current_fact", "先把平凉出差和金昌户口放一边，我现在长期生活定居在哪个市？",
              [{"memory_ids": ["m8_s73_m001"], "note_ids": ["m8_s73_n001"]}],
              [["酒泉"]], forbidden=["金昌", "平凉", "嘉峪关"], max_mems=1, max_notes=1),
        # P24: slot_registration_vs_home
        q_ans("m8_q767", S, "current_fact", "我的个人户口登记在哪个市？",
              [{"memory_ids": ["m8_s73_m003"], "note_ids": ["m8_s73_n002"]}],
              [["金昌"]], forbidden=["酒泉", "平凉", "嘉峪关"], max_mems=1, max_notes=1),
        q_ans("m8_q768", S, "current_fact", "我目前供职于哪家机电检验所，专做哪类探伤？",
              [{"memory_ids": ["m8_s73_m002"], "note_ids": ["m8_s73_n001"]}],
              [["嘉峪关索道机电检验所"], ["钢缆磁粉探伤"]], forbidden=["白银"], max_mems=1, max_notes=1),
        # P25: clause_split_identifier
        q_ans("m8_q769", S, "current_fact", "对于陨石切片M-08的岩相显微手记，它磨到了多少微米厚，在什么光下呈现什么特征纹？",
              [{"memory_ids": [], "note_ids": ["m8_s73_n020"]}],
              [["25"], ["反射光"], ["铁纹石维斯台登纹", "维斯台登纹"]], forbidden=["30", "正交偏光", "橄榄石球粒", "M-07"], max_notes=1),
        q_ans("m8_q770", S, "current_fact", "对于陨石切片M-07的岩相显微手记，它磨到了多少微米厚，在什么光下看到什么球粒结构？",
              [{"memory_ids": [], "note_ids": ["m8_s73_n019"]}],
              [["30"], ["正交偏光"], ["橄榄石球粒"]], forbidden=["25", "反射光", "维斯台登纹", "M-08"], max_notes=1),
        # P26: similar_object_near_miss
        q_ans("m8_q771", S, "compositional", "二号索道断丝波形复算卡在缺少什么模板，另外陨石切片M-07的厚度磨到了多少微米？",
              [{"memory_ids": ["m8_s73_m006"], "note_ids": ["m8_s73_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s73_n019"]}],
              [["高通滤波参数模板"], ["30"]], forbidden=["25", "维斯台登纹"]),
        q_neg("m8_q772", S, "岩相显微手记里陨石切片M-09磨到了多少微米，看到了什么矿物结构？",
              forbidden=["30", "25", "橄榄石", "铁纹石", "维斯台登纹"], distractor_type="similar_object_near_miss"),
        # P27: title_vs_name_boundary
        q_ans("m8_q773", S, "compositional", "索道磁粉探伤总工莫衡现居哪座城，已正式负责什么复检？",
              [{"memory_ids": ["m8_s73_m009"], "note_ids": ["m8_s73_n010"]},
               {"memory_ids": ["m8_s73_m010"], "note_ids": ["m8_s73_n010"]}],
              [["武威"], ["承载索断丝磁粉复检"]], forbidden=["金昌", "带教", "平凉"]),
        q_neg("m8_q774", S, "陨石实验室首席光学主任现在定居在哪座城？",
              forbidden=["武威", "平凉", "白银", "酒泉"], distractor_type="title_mistaken_for_name"),
        # P28: pronoun_alias_counterfactual
        q_ans("m8_q775", S, "third_party_person", "检验所里大家都叫莫师的那位住武威，他已经正式接手什么磁粉复检工作？",
              [{"memory_ids": ["m8_s73_m010"], "note_ids": ["m8_s73_n010"]}],
              [["承载索断丝磁粉复检"]], extra_mids=["m8_s73_m009"], forbidden=["金昌", "带教"]),
        q_neg("m8_q776", S, "莫师下季度已经确认要去哪个城市带教？",
              forbidden=["金昌"], distractor_type="uncertain_coordinated_claim"),
        # P29: temporal_state_flip
        q_ans("m8_q777", S, "time_change_history", "2023年至2024年期间我调往哪个山区索道段做轴承测振？",
              [{"memory_ids": ["m8_s73_m004"], "note_ids": ["m8_s73_n004"]}],
              [["武威山区索道段", "武威"]], forbidden=["白银", "酒泉"]),
        q_neg("m8_q778", S, "2022年之前我最早在哪个矿山索道站做过钢缆初检？",
              forbidden=["白银", "武威", "酒泉"], distractor_type="forgotten_historical_version"),
        # P30: certainty_conflict_flip
        q_ans("m8_q779", S, "time_change_current", "撤销误登旧条子后，夏岚目前稳定定居在哪座城市？",
              [{"memory_ids": ["m8_s73_m013"], "note_ids": ["m8_s73_n012"]}],
              [["白银"]], forbidden=[], max_mems=1, max_notes=1),
        q_neg("m8_q780", S, "庄毅的陨石切片制备室目前确认设在哪座城市？",
              forbidden=[], distractor_type="unresolved_contradiction"),
        # P31: slot_registration_vs_home (#2)
        q_ans("m8_q781", S, "compositional", "我目前定居在哪座城市，而个人户口又登记在哪里？",
              [{"memory_ids": ["m8_s73_m001"], "note_ids": ["m8_s73_n001"]},
               {"memory_ids": ["m8_s73_m003"], "note_ids": ["m8_s73_n002"]}],
              [["酒泉"], ["金昌"]], forbidden=["平凉", "嘉峪关"]),
        q_ans("m8_q782", S, "episodic_recall", "2025年十月中旬我去哪儿短期出差五天交流索道制动器年检规程？",
              [{"memory_ids": ["m8_s73_m008"], "note_ids": ["m8_s73_n009"]}],
              [["平凉"]], forbidden=["金昌"]),
        # P32: similar_object_near_miss (#2 — prefix person vs ghost person)
        q_ans("m8_q783", S, "third_party_person", "莫衡远常住在什么城市，专做哪类陨石工艺？",
              [{"memory_ids": ["m8_s73_m012"], "note_ids": ["m8_s73_n011"]}],
              [["平凉"], ["球粒陨石薄片抛光", "薄片抛光"]], forbidden=["武威", "磁粉"]),
        q_neg("m8_q784", S, "孔哲在这个工作区里定居在哪座城？",
              forbidden=["茂名", "潮州", "武威"], distractor_type="ghost_cross_space_person"),
    ]
