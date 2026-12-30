"""Questions for Space 91 (m8_q901..m8_q924): 16 answerable + 8 unanswerable."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_91"


def build_questions_s91() -> list[dict[str, Any]]:
    return [
        # cc_p01 (change_relationship)
        q_ans("m8_q901", S, "current_fact", "先别管商丘户口本和去漯河出差，我现在实际长住在哪个市？",
              [{"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]}],
              [["驻马店"]], forbidden=["商丘", "漯河", "周口"], max_mems=1, max_notes=1),
        q_ans("m8_q902", S, "current_fact", "我的个人户口本还落在哪座城？",
              [{"memory_ids": ["m8_s91_m003"], "note_ids": ["m8_s91_n002"]}],
              [["商丘"]], forbidden=["驻马店", "周口", "漯河"], max_mems=1, max_notes=1),
        # cc_p02 (change_relationship)
        q_ans("m8_q903", S, "current_fact", "我目前供职于哪家观测中心，负责什么业务？",
              [{"memory_ids": ["m8_s91_m002"], "note_ids": ["m8_s91_n001"]}],
              [["周口地磁观测中心"], ["深井地磁值守"]], forbidden=["平顶山天然香料社"], max_mems=1, max_notes=1),
        q_ans("m8_q904", S, "compositional", "质子旋进仪地磁基线校准卡在缺什么零件，另外2月18日香窑K-05出窑后装进了什么容器？",
              [{"memory_ids": ["m8_s91_m006"], "note_ids": ["m8_s91_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s91_n019"]}],
              [["校准晶振"], ["锡箔密封袋"]], forbidden=["紫砂防潮罐", "9.4%"]),
        # cc_p03 (change_object)
        q_ans("m8_q905", S, "current_fact", "制香窑记里，香窑K-05测得含水率多少，出窑后装进了什么容器？",
              [{"memory_ids": [], "note_ids": ["m8_s91_n019"]}],
              [["8.1%"], ["锡箔密封袋"]], forbidden=["9.4%", "紫砂", "K-04"], max_notes=1),
        q_neg("m8_q906", S, "制香窑记里，香窑K-06测得含水率多少，出窑后装进了什么容器？",
              forbidden=["9.4%", "8.1%", "紫砂", "锡箔"], distractor_type="change_object_near_miss"),
        # cc_p04 (change_person)
        q_ans("m8_q907", S, "third_party_person", "地磁总值班瞿安目前现居哪座城市？",
              [{"memory_ids": ["m8_s91_m009"], "note_ids": ["m8_s91_n010"]}],
              [["平顶山"]], forbidden=["鹤壁", "商丘", "漯河"]),
        q_neg("m8_q908", S, "地磁台首席顾问目前常住哪座城？",
              forbidden=["平顶山", "驻马店", "鹤壁", "漯河"], distractor_type="change_person_unheld_title"),
        # cc_p05 (change_person)
        q_ans("m8_q909", S, "third_party_person", "戚敏常住漯河，她在哪家香料社负责什么？",
              [{"memory_ids": ["m8_s91_m014"], "note_ids": ["m8_s91_n012"]}],
              [["平顶山天然香料社"], ["原香分级"]], extra_mids=["m8_s91_m013"], forbidden=["周口地磁观测中心", "商丘"]),
        q_neg("m8_q910", S, "敏姐目前常住哪个市，在哪家单位上班？",
              forbidden=["漯河", "商丘", "平顶山天然香料社"], distractor_type="change_person_forgotten_alias"),
        # cc_p06 (change_time)
        q_ans("m8_q911", S, "time_change_current", "现在我常驻的主力深井地磁台站定在什么地方？",
              [{"memory_ids": ["m8_s91_m004"], "note_ids": ["m8_s91_n005"]}],
              [["驻马店南坡台", "驻马店"]], forbidden=["鹤壁", "平顶山"]),
        q_ans("m8_q912", S, "time_change_history", "2022年之前我最早在哪个井点值守地磁探头？",
              [{"memory_ids": ["m8_s91_m004"], "note_ids": ["m8_s91_n003"]}],
              [["鹤壁老井点", "鹤壁"]], forbidden=["平顶山", "驻马店"]),
        # cc_p07 (change_time)
        q_ans("m8_q913", S, "third_party_person", "台里老瞿已经正式负责哪项标定工作？",
              [{"memory_ids": ["m8_s91_m010"], "note_ids": ["m8_s91_n010"]}],
              [["深井磁通门标定"]], extra_mids=["m8_s91_m009"], forbidden=["商丘"]),
        q_neg("m8_q914", S, "瞿安明年已经拍板调去哪座城带队？",
              forbidden=["商丘", "平顶山"], distractor_type="change_time_unconfirmed_future"),
        # cc_p08 (change_object)
        q_ans("m8_q915", S, "third_party_person", "瞿安平定居在哪个城市，专做哪门工艺？",
              [{"memory_ids": ["m8_s91_m012"], "note_ids": ["m8_s91_n011"]}],
              [["鹤壁"], ["古法隔火熏香炭坯压制", "炭坯压制"]], forbidden=["平顶山", "磁通门"]),
        q_neg("m8_q916", S, "毕成的手工合香工坊目前确定迁到了哪座城市？",
              forbidden=[], distractor_type="unresolved_contradiction"),
        # cc_p09 (change_person)
        q_ans("m8_q917", S, "current_fact", "制香窑记里，香窑K-04测得含水率是多少？",
              [{"memory_ids": [], "note_ids": ["m8_s91_n018"]}],
              [["9.4%"]], forbidden=["8.1%", "K-05"], max_notes=1),
        q_neg("m8_q918", S, "童越在这个工作区里常住哪座城？",
              forbidden=["延安", "平顶山", "驻马店"], distractor_type="change_person_cross_space_ghost"),
        # Standalone controls in S91 (4 ans + 2 neg)
        q_ans("m8_q919", S, "conditioned_preference", "制梅雨季盘香防潮时，我只换用哪种粘粉？",
              [{"memory_ids": ["m8_s91_m005"], "note_ids": ["m8_s91_n006"]}],
              [["楠木粘粉"]]),
        q_ans("m8_q920", S, "task_state", "冬季两批檀香原粉过筛除杂入库验收了吗？",
              [{"memory_ids": ["m8_s91_m007"], "note_ids": ["m8_s91_n008"]}],
              [["已完成", "入库验收", "验收", "完成"]]),
        q_ans("m8_q921", S, "episodic_recall", "2025年十月上旬我赴哪个城市短期出差四天交流古法合香配伍？",
              [{"memory_ids": ["m8_s91_m008"], "note_ids": ["m8_s91_n009"]}],
              [["漯河"]], forbidden=["商丘"]),
        q_ans("m8_q922", S, "current_fact", "制篆香引燃底灰我固定用哪种炭粉？",
              [{"memory_ids": ["m8_s91_m018"], "note_ids": ["m8_s91_n016"]}],
              [["柏木炭粉"]], forbidden=["南关旧药材行"]),
        q_neg("m8_q923", S, "我早年进货但现已歇业的那家药材行叫什么？",
              forbidden=["南关旧药材行"], distractor_type="redacted_span"),
        q_neg("m8_q924", S, "按照目前仍生效的日常配置，井口固定搭着哪种汛期临时棚？",
              forbidden=["双层遮雨棚"], distractor_type="expired_temporary_rule"),
    ]
