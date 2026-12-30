"""Paired acceptance questions for Space 82 (m8_q837..m8_q852, 8 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_82"


def build_questions_a2() -> list[dict[str, Any]]:
    return [
        # acc_p09: discarded_vs_double_request
        q_ans("m8_q837", S, "current_fact", "刚把四块老坑砚坯粗雕验收入库，顺便问一句，我本人平时定居在哪座城市？",
              [{"memory_ids": ["m8_s82_m001"], "note_ids": ["m8_s82_n001"]}],
              [["通辽"]], forbidden=["鄂尔多斯", "巴彦淖尔", "乌海", "砚坯"], max_mems=1, max_notes=1),
        q_ans("m8_q838", S, "compositional", "星点畸变拟合脚本目前缺什么帧没跑成，且滤光片F-42标定后存在什么防潮设备里？",
              [{"memory_ids": ["m8_s82_m006"], "note_ids": ["m8_s82_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s82_n020"]}],
              [["冬季暗场本底帧"], ["氮气防潮箱"]], forbidden=["硅胶干燥盒", "557.7"]),
        # acc_p10: adjacent_identifier_scope
        q_ans("m8_q839", S, "current_fact", "滤光片维护记录里，滤光片F-41中心波长多少纳米，标定后收在何处？",
              [{"memory_ids": [], "note_ids": ["m8_s82_n019"]}],
              [["557.7"], ["硅胶干燥盒"]], forbidden=["630.0", "氮气防潮箱", "F-42"], max_notes=1),
        q_ans("m8_q840", S, "current_fact", "滤光片维护记录里，滤光片F-42中心波长多少纳米，标定后存在何处？",
              [{"memory_ids": [], "note_ids": ["m8_s82_n020"]}],
              [["630.0"], ["氮气防潮箱"]], forbidden=["557.7", "硅胶干燥盒", "F-41"], max_notes=1),
        # acc_p11: adjacent_identifier_scope (#2)
        q_ans("m8_q841", S, "current_fact", "滤光片F-41用于哪条极光通道？",
              [{"memory_ids": [], "note_ids": ["m8_s82_n019"]}],
              [["绿光极光通道", "绿光"]], forbidden=["红光", "630.0", "F-42"], max_notes=1),
        q_neg("m8_q842", S, "滤光片维护记录里，滤光片F-43中心波长多少纳米，标定后收在何处？",
              forbidden=["557.7", "630.0", "硅胶干燥盒", "氮气防潮箱"], distractor_type="adjacent_identifier_near_miss"),
        # acc_p12: time_change_and_pending_action
        q_ans("m8_q843", S, "third_party_person", "柳依已正式定居在哪座城市，负责什么工作？",
              [{"memory_ids": ["m8_s82_m011"], "note_ids": ["m8_s82_n012"]}],
              [["巴彦淖尔"], ["极光滤光片校色", "滤光片校色"]], forbidden=["乌兰察布"]),
        q_neg("m8_q844", S, "柳依年底已经落实调往哪座城市进修？",
              forbidden=["乌兰察布", "巴彦淖尔"], distractor_type="unconfirmed_pending_transfer"),
        # acc_p13: disputed_identity_and_title
        q_ans("m8_q845", S, "third_party_person", "光学标定组长袁拓目前定居在哪个城市？",
              [{"memory_ids": ["m8_s82_m009"], "note_ids": ["m8_s82_n010"]}],
              [["乌兰察布"]], forbidden=["呼伦贝尔", "鄂尔多斯"]),
        q_neg("m8_q846", S, "老班长现在定居在哪座城市？",
              forbidden=[], distractor_type="ambiguous_shared_honorific"),
        # acc_p14: slot_and_registration_boundary
        q_ans("m8_q847", S, "current_fact", "手工制砚工作室的营业执照注册在哪座城市？",
              [{"memory_ids": ["m8_s82_m003"], "note_ids": ["m8_s82_n002"]}],
              [["鄂尔多斯"]], forbidden=["通辽", "乌海", "巴彦淖尔"], max_mems=1, max_notes=1),
        q_ans("m8_q848", S, "current_fact", "我目前供职于哪家观测所，主抓什么标定？",
              [{"memory_ids": ["m8_s82_m002"], "note_ids": ["m8_s82_n001"]}],
              [["乌海光学极光观测所"], ["全天空相机标定"]], forbidden=["通辽矿石加工厂"], max_mems=1, max_notes=1),
        # acc_p15: slot_and_registration_boundary (#2)
        q_ans("m8_q849", S, "compositional", "邹凯现居哪座城，又在哪家厂负责什么质检？",
              [{"memory_ids": ["m8_s82_m013"], "note_ids": ["m8_s82_n013"]},
               {"memory_ids": ["m8_s82_m014"], "note_ids": ["m8_s82_n013"]}],
              [["鄂尔多斯"], ["通辽矿石加工厂"], ["石材切片质检"]], forbidden=["乌海光学极光观测所"]),
        q_neg("m8_q850", S, "极光光学台副台长眼下定居在哪座城？",
              forbidden=["通辽", "鄂尔多斯", "乌兰察布", "呼伦贝尔"], distractor_type="title_mistaken_for_name"),
        # acc_p16: conflict_and_certainty_boundary
        q_ans("m8_q851", S, "current_fact", "雕琢砚堂线条我最顺手用的是什么凿子？",
              [{"memory_ids": ["m8_s82_m017"], "note_ids": ["m8_s82_n017"]}],
              [["高碳钢平口凿"]], forbidden=["老西郊砚石矿场"]),
        q_neg("m8_q852", S, "今年古法制砚交流展最终确认在哪座场馆举办？",
              forbidden=["鄂尔多斯文化馆"], distractor_type="retracted_invalidated_plan"),
    ]
