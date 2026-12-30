"""Paired metamorphic questions for Space 71 (m8_q721..m8_q742, 11 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_71"


def build_questions_i1() -> list[dict[str, Any]]:
    return [
        # P01: intro_clause_invariance
        q_ans("m8_q721", S, "current_fact", "我现在长住在哪个城市？",
              [{"memory_ids": ["m8_s71_m001"], "note_ids": ["m8_s71_n001"]}],
              [["宣城"]], forbidden=["池州", "六安", "安庆"], max_mems=1, max_notes=1),
        q_ans("m8_q722", S, "current_fact", "先别提六安户口本和去安庆出差那回事，我眼下真正常住安家在哪个市？",
              [{"memory_ids": ["m8_s71_m001"], "note_ids": ["m8_s71_n001"]}],
              [["宣城"]], forbidden=["池州", "六安", "安庆"], max_mems=1, max_notes=1),
        # P02: slot_registration_vs_home
        q_ans("m8_q723", S, "current_fact", "我的户口本和户籍还留在哪座城市？",
              [{"memory_ids": ["m8_s71_m003"], "note_ids": ["m8_s71_n002"]}],
              [["六安"]], forbidden=["宣城", "池州", "安庆"], max_mems=1, max_notes=1),
        q_ans("m8_q724", S, "current_fact", "抛开住处不谈，我目前在哪家研究所任职，负责什么业务？",
              [{"memory_ids": ["m8_s71_m002"], "note_ids": ["m8_s71_n001"]}],
              [["池州古建木作研究所"], ["斗拱榫卯测绘"]], forbidden=["铜陵水产技术站"], max_mems=1, max_notes=1),
        # P03: clause_split_identifier
        q_ans("m8_q725", S, "current_fact", "针对塘号P-12育珠塘的那次巡塘记录，溶氧量测出多少，又补投了什么调水剂？",
              [{"memory_ids": [], "note_ids": ["m8_s71_n020"]}],
              [["7.8"], ["芽孢杆菌"]], forbidden=["6.2", "生石灰", "P-11"], max_notes=1),
        q_ans("m8_q726", S, "current_fact", "针对塘号P-11育珠塘的那次巡塘记录，溶氧量测出多少，又补投了什么调水剂？",
              [{"memory_ids": [], "note_ids": ["m8_s71_n019"]}],
              [["6.2"], ["生石灰"]], forbidden=["7.8", "芽孢杆菌", "P-12"], max_notes=1),
        # P04: similar_object_near_miss
        q_ans("m8_q727", S, "compositional", "北殿斗拱点云合并卡在缺少什么校准表，另外2月16日塘号P-12补投了什么净水菌剂？",
              [{"memory_ids": ["m8_s71_m006"], "note_ids": ["m8_s71_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s71_n020"]}],
              [["标靶球坐标校准表"], ["芽孢杆菌"]], forbidden=["生石灰", "6.2"]),
        q_neg("m8_q728", S, "针对塘号P-13育珠塘的巡塘记录，溶氧量测出多少，补投了什么调水剂？",
              forbidden=["6.2", "7.8", "生石灰", "芽孢杆菌"], distractor_type="similar_object_near_miss"),
        # P05: title_vs_name_boundary
        q_ans("m8_q729", S, "third_party_person", "古建掌墨师雷钧现在定居在哪座城市？",
              [{"memory_ids": ["m8_s71_m009"], "note_ids": ["m8_s71_n010"]}],
              [["铜陵"]], forbidden=["马鞍山", "安庆", "池州"]),
        q_neg("m8_q730", S, "塘口养殖总顾问目前常住在哪个城市？",
              forbidden=["铜陵", "马鞍山", "安庆", "宣城"], distractor_type="title_mistaken_for_name"),
        # P06: pronoun_alias_counterfactual
        q_ans("m8_q731", S, "third_party_person", "珠蚌苗种检疫员姜禾常住安庆，她在什么单位上班、管什么化验？",
              [{"memory_ids": ["m8_s71_m014"], "note_ids": ["m8_s71_n013"]}],
              [["铜陵水产技术站"], ["水质化验"]], extra_mids=["m8_s71_m013"], forbidden=["池州古建木作研究所", "六安"]),
        q_neg("m8_q732", S, "禾姐目前常住在哪个城市，在哪家单位上班？",
              forbidden=["安庆", "六安", "铜陵水产技术站"], distractor_type="forgotten_alias_no_live_source"),
        # P07: pronoun_alias_counterfactual (#2)
        q_ans("m8_q733", S, "compositional", "木作队里叫老雷的那位现居哪里，已经正式负责哪项业务？",
              [{"memory_ids": ["m8_s71_m009"], "note_ids": ["m8_s71_n010"]},
               {"memory_ids": ["m8_s71_m010"], "note_ids": ["m8_s71_n011"]}],
              [["铜陵"], ["清代抬梁大木放样", "抬梁大木放样"]], forbidden=["池州", "古建顾问", "马鞍山"]),
        q_ans("m8_q734", S, "third_party_person", "雷钧川定居在哪个市，专门干哪一行？",
              [{"memory_ids": ["m8_s71_m012"], "note_ids": ["m8_s71_n012"]}],
              [["马鞍山"], ["淡水珠蚌插片育苗", "插片育苗"]], forbidden=["铜陵", "抬梁大木放样"]),
        # P08: temporal_state_flip
        q_ans("m8_q735", S, "time_change_current", "现在我常驻的主力育珠测绘点定在哪里？",
              [{"memory_ids": ["m8_s71_m004"], "note_ids": ["m8_s71_n005"]}],
              [["宣城南湖塘区", "宣城"]], forbidden=["马鞍山", "安庆"]),
        q_ans("m8_q736", S, "time_change_history", "2022年之前我最早在哪个老祠堂组做木构测绘？",
              [{"memory_ids": ["m8_s71_m004"], "note_ids": ["m8_s71_n003"]}],
              [["马鞍山老祠堂组", "马鞍山"]], forbidden=["安庆", "宣城"]),
        # P09: temporal_state_flip (#2)
        q_ans("m8_q737", S, "time_change_history", "2022年至2024年期间我转去了哪个沿江基地照看育珠塘？",
              [{"memory_ids": ["m8_s71_m004"], "note_ids": ["m8_s71_n004"]}],
              [["安庆沿江基地", "安庆"]], forbidden=["马鞍山", "宣城"]),
        q_neg("m8_q738", S, "2020年之前我把主力育珠测绘点设在哪个城市？",
              forbidden=["马鞍山", "安庆", "宣城"], distractor_type="pre_history_cutoff"),
        # P10: certainty_conflict_flip
        q_ans("m8_q739", S, "third_party_person", "雷钧已经正式拍板负责哪项大木工程？",
              [{"memory_ids": ["m8_s71_m010"], "note_ids": ["m8_s71_n011"]}],
              [["清代抬梁大木放样", "抬梁大木放样"]], forbidden=["池州", "古建顾问"]),
        q_neg("m8_q740", S, "雷钧明年已经正式拍板去哪座城兼任顾问？",
              forbidden=["池州"], distractor_type="uncertain_coordinated_claim"),
        # P11: certainty_conflict_flip (#2)
        q_ans("m8_q741", S, "third_party_person", "姜禾目前确认常住哪座城市？",
              [{"memory_ids": ["m8_s71_m013"], "note_ids": ["m8_s71_n013"]}],
              [["安庆"]], forbidden=["六安", "铜陵"], max_mems=1, max_notes=1),
        q_neg("m8_q742", S, "蔡岳的木雕构件修复坊目前确定迁到了哪座城市？",
              forbidden=[], distractor_type="unresolved_contradiction"),
    ]
