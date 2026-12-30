"""Paired acceptance questions for Space 81 (m8_q821..m8_q836, 8 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_81"


def build_questions_a1() -> list[dict[str, Any]]:
    return [
        # acc_p01: discarded_vs_double_request
        q_ans("m8_q821", S, "current_fact", "先别管琼海户口本和东方出差的事，只确认我如今实际长住哪座城？",
              [{"memory_ids": ["m8_s81_m001"], "note_ids": ["m8_s81_n001"]}],
              [["儋州"]], forbidden=["琼海", "东方", "文昌"], max_mems=1, max_notes=1),
        q_ans("m8_q822", S, "compositional", "东滩通量观测脚本卡在缺少什么文件，另外2月15日样方R-22换装了什么护筒？",
              [{"memory_ids": ["m8_s81_m006"], "note_ids": ["m8_s81_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s81_n019"]}],
              [["气压补偿零点文件"], ["聚碳酸酯防藻护筒", "防藻护筒"]], forbidden=["不锈钢防冲标杆", "26.4"]),
        # acc_p02: adjacent_identifier_scope
        q_ans("m8_q823", S, "current_fact", "滩涂观测手记里，样方R-22退潮期测得盐度多少，换装了什么护筒？",
              [{"memory_ids": [], "note_ids": ["m8_s81_n019"]}],
              [["31.2"], ["聚碳酸酯防藻护筒", "防藻护筒"]], forbidden=["26.4", "不锈钢", "R-21"], max_notes=1),
        q_neg("m8_q824", S, "滩涂观测手记里，样方R-23退潮期测得盐度多少，换装了什么护筒？",
              forbidden=["26.4", "31.2", "不锈钢", "防藻护筒"], distractor_type="adjacent_identifier_near_miss"),
        # acc_p03: time_change_and_pending_action
        q_ans("m8_q825", S, "time_change_current", "现在我常驻的主力碳汇监测塔设在什么地方？",
              [{"memory_ids": ["m8_s81_m004"], "note_ids": ["m8_s81_n005"]}],
              [["儋州新英湾", "儋州"]], forbidden=["澄迈", "万宁"]),
        q_ans("m8_q826", S, "time_change_history", "2022年之前我最早在哪个湿地建过潮位标尺？",
              [{"memory_ids": ["m8_s81_m004"], "note_ids": ["m8_s81_n003"]}],
              [["澄迈红树林湿地", "澄迈"]], forbidden=["万宁", "儋州"]),
        # acc_p04: time_change_and_pending_action (#2)
        q_ans("m8_q827", S, "third_party_person", "生态站里老段已经正式负责什么仪器巡校工作？",
              [{"memory_ids": ["m8_s81_m010"], "note_ids": ["m8_s81_n010"]}],
              [["涡度相关仪巡校"]], extra_mids=["m8_s81_m009"], forbidden=["琼海"]),
        q_neg("m8_q828", S, "段昭明年已经拍板调去哪座城市带队？",
              forbidden=["琼海", "万宁"], distractor_type="unconfirmed_pending_transfer"),
        # acc_p05: disputed_identity_and_title
        q_ans("m8_q829", S, "third_party_person", "潮汐水文主管段昭目前现居哪座城市？",
              [{"memory_ids": ["m8_s81_m009"], "note_ids": ["m8_s81_n010"]}],
              [["万宁"]], forbidden=["澄迈", "琼海", "东方"]),
        q_neg("m8_q830", S, "红树林碳汇首席审计官目前常住哪座城？",
              forbidden=["万宁", "儋州", "澄迈", "东方"], distractor_type="title_mistaken_for_name"),
        # acc_p06: disputed_identity_and_title (#2)
        q_ans("m8_q831", S, "third_party_person", "倪清常住东方，她在哪家合作社负责什么工序？",
              [{"memory_ids": ["m8_s81_m014"], "note_ids": ["m8_s81_n012"]}],
              [["万宁竹艺合作社"], ["伞骨削坯"]], extra_mids=["m8_s81_m013"], forbidden=["文昌红树林生态站", "琼海"]),
        q_neg("m8_q832", S, "清姐目前常住在哪个城市，在哪家单位上班？",
              forbidden=["东方", "琼海", "万宁竹艺合作社"], distractor_type="forgotten_alias_no_live_source"),
        # acc_p07: slot_and_registration_boundary
        q_ans("m8_q833", S, "current_fact", "我的个人户口本目前落在哪个城市？",
              [{"memory_ids": ["m8_s81_m003"], "note_ids": ["m8_s81_n002"]}],
              [["琼海"]], forbidden=["儋州", "文昌", "东方"], max_mems=1, max_notes=1),
        q_ans("m8_q834", S, "current_fact", "我目前供职于哪家生态站，干什么监测？",
              [{"memory_ids": ["m8_s81_m002"], "note_ids": ["m8_s81_n001"]}],
              [["文昌红树林生态站"], ["潮汐碳通量监测"]], forbidden=["万宁竹艺合作社"], max_mems=1, max_notes=1),
        # acc_p08: conflict_and_certainty_boundary
        q_ans("m8_q835", S, "third_party_person", "段昭明定居在哪个城市，专做哪门手艺？",
              [{"memory_ids": ["m8_s81_m012"], "note_ids": ["m8_s81_n011"]}],
              [["澄迈"], ["手工油纸伞穿线绕边", "穿线绕边"]], forbidden=["万宁", "涡度相关仪"]),
        q_neg("m8_q836", S, "傅言的油纸伞彩绘工坊目前确定迁到了哪座城市？",
              forbidden=[], distractor_type="unresolved_contradiction"),
    ]
