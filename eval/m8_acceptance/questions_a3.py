"""Paired acceptance questions for Space 83 (m8_q853..m8_q868, 8 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_83"


def build_questions_a3() -> list[dict[str, Any]]:
    return [
        # acc_p17: discarded_vs_double_request
        q_ans("m8_q853", S, "current_fact", "先把山南户籍和去格尔木出差放一边，我现在长期安家住在哪座城？",
              [{"memory_ids": ["m8_s83_m001"], "note_ids": ["m8_s83_n001"]}],
              [["日喀则"]], forbidden=["山南", "格尔木", "昌都"], max_mems=1, max_notes=1),
        q_ans("m8_q854", S, "compositional", "九号风场分层图谱脚本卡在缺什么校正表，另外风机机组W-08后缘裂纹用了什么修复工艺？",
              [{"memory_ids": ["m8_s83_m006"], "note_ids": ["m8_s83_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s83_n020"]}],
              [["耦合剂声速校正表"], ["玻璃纤维布真空灌注", "真空灌注"]], forbidden=["环氧结构胶", "2.1"]),
        # acc_p18: adjacent_identifier_scope
        q_ans("m8_q855", S, "current_fact", "叶片探伤记录里，风机机组W-07查出分层几厘米，用了什么材料加固？",
              [{"memory_ids": [], "note_ids": ["m8_s83_n019"]}],
              [["2.1"], ["环氧结构胶注浆", "环氧结构胶"]], forbidden=["3.4", "玻璃纤维布", "W-08"], max_notes=1),
        q_neg("m8_q856", S, "叶片探伤记录里，风机机组W-09查出损伤几厘米，用了什么材料修复？",
              forbidden=["2.1", "3.4", "环氧结构胶", "玻璃纤维布"], distractor_type="adjacent_identifier_near_miss"),
        # acc_p19: time_change_and_pending_action
        q_ans("m8_q857", S, "time_change_history", "2023年至2024年期间我调去哪个高海拔风场做叶片覆冰监测？",
              [{"memory_ids": ["m8_s83_m004"], "note_ids": ["m8_s83_n004"]}],
              [["那曲高海拔风场", "那曲"]], forbidden=["玉树", "日喀则"]),
        q_neg("m8_q858", S, "2022年之前我最早在哪个山口做过风电塔筒焊缝初探？",
              forbidden=["玉树", "那曲", "日喀则"], distractor_type="forgotten_historical_version"),
        # acc_p20: disputed_identity_and_title
        q_ans("m8_q859", S, "third_party_person", "公司里叫龚工的那位住那曲，他已正式接手哪项超声复探工作？",
              [{"memory_ids": ["m8_s83_m010"], "note_ids": ["m8_s83_n010"]}],
              [["叶片根部碳纤维超声复探", "碳纤维超声复探"]], extra_mids=["m8_s83_m009"], forbidden=["格尔木"]),
        q_neg("m8_q860", S, "段昭在这个工作区里常住哪座城？",
              forbidden=["万宁", "那曲", "格尔木"], distractor_type="ghost_cross_space_person"),
        # acc_p21: discarded_vs_double_request (#2)
        q_ans("m8_q861", S, "current_fact", "不谈住处，我现在供职于哪家公司、主抓什么探伤工作？",
              [{"memory_ids": ["m8_s83_m002"], "note_ids": ["m8_s83_n001"]}],
              [["昌都高原风电检维公司"], ["叶片超声探伤"]], forbidden=["日喀则东脊风场"], max_mems=1, max_notes=1),
        q_ans("m8_q862", S, "compositional", "我如今长住在哪个城市，而个人户籍又登记在哪里？",
              [{"memory_ids": ["m8_s83_m001"], "note_ids": ["m8_s83_n001"]},
               {"memory_ids": ["m8_s83_m003"], "note_ids": ["m8_s83_n002"]}],
              [["日喀则"], ["山南"]], forbidden=["格尔木", "昌都"]),
        # acc_p22: slot_and_registration_boundary
        q_ans("m8_q863", S, "compositional", "龚岩和龚岩松现在分别常住哪两座城市？",
              [{"memory_ids": ["m8_s83_m009"], "note_ids": ["m8_s83_n010"]},
               {"memory_ids": ["m8_s83_m012"], "note_ids": ["m8_s83_n011"]}],
              [["那曲"], ["格尔木"]], forbidden=["日喀则", "山南"]),
        q_ans("m8_q864", S, "current_fact", "我的个人户籍登记在哪座城市？",
              [{"memory_ids": ["m8_s83_m003"], "note_ids": ["m8_s83_n002"]}],
              [["山南"]], forbidden=["日喀则", "格尔木", "昌都"], max_mems=1, max_notes=1),
        # acc_p23: conflict_and_certainty_boundary
        q_ans("m8_q865", S, "time_change_current", "撤销误登旧条子后，钱舒目前稳定定居在哪座城市？",
              [{"memory_ids": ["m8_s83_m013"], "note_ids": ["m8_s83_n012"]}],
              [["山南"]], forbidden=[], max_mems=1, max_notes=1),
        q_neg("m8_q866", S, "汤沛的银盐暗房工作室目前确定设在哪座城市？",
              forbidden=[], distractor_type="unresolved_contradiction"),
        # acc_p24: conflict_and_certainty_boundary (#2)
        q_ans("m8_q867", S, "current_fact", "定影之后漂洗照片我固定用什么药液缩短水洗时间？",
              [{"memory_ids": ["m8_s83_m018"], "note_ids": ["m8_s83_n017"]}],
              [["海波清除液"]], forbidden=["旧城暗房药液行"]),
        q_neg("m8_q868", S, "龚工下个月已经正式确认调往哪座城支援？",
              forbidden=["格尔木", "那曲"], distractor_type="unconfirmed_pending_transfer"),
    ]
