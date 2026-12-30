"""Paired metamorphic questions for Space 72 (m8_q743..m8_q764, 11 pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_72"


def build_questions_i2() -> list[dict[str, Any]]:
    return [
        # P12: intro_clause_invariance
        q_ans("m8_q743", S, "current_fact", "我平时长住在哪个城市？",
              [{"memory_ids": ["m8_s72_m001"], "note_ids": ["m8_s72_n001"]}],
              [["汕尾"]], forbidden=["潮州", "阳江", "揭阳"], max_mems=1, max_notes=1),
        q_ans("m8_q744", S, "current_fact", "上个月刚把细竹帘张力复检完，顺便核对一下，我本人长住在哪座城？",
              [{"memory_ids": ["m8_s72_m001"], "note_ids": ["m8_s72_n001"]}],
              [["汕尾"]], forbidden=["潮州", "阳江", "揭阳", "细竹帘"], max_mems=1, max_notes=1),
        # P13: slot_registration_vs_home
        q_ans("m8_q745", S, "current_fact", "我的手工宣纸捞帘作坊营业执照登记在哪座城市？",
              [{"memory_ids": ["m8_s72_m003"], "note_ids": ["m8_s72_n002"]}],
              [["潮州"]], forbidden=["汕尾", "阳江", "揭阳"], max_mems=1, max_notes=1),
        q_ans("m8_q746", S, "current_fact", "我现在在哪个中心上班，负责什么调度工作？",
              [{"memory_ids": ["m8_s72_m002"], "note_ids": ["m8_s72_n001"]}],
              [["揭阳海缆运维中心"], ["登陆站巡护调度"]], forbidden=["潮州海事通信站"], max_mems=1, max_notes=1),
        # P14: clause_split_identifier
        q_ans("m8_q747", S, "current_fact", "在海缆段C-05的巡检日志里，埋深多少米，接头盒问题又是用什么材料重封的？",
              [{"memory_ids": [], "note_ids": ["m8_s72_n020"]}],
              [["2.4"], ["导热硅脂"]], forbidden=["1.8", "聚乙烯", "C-04"], max_notes=1),
        q_ans("m8_q748", S, "current_fact", "在海缆段C-04的巡检日志里，埋深多少米，护套擦痕又是加装了什么保护件？",
              [{"memory_ids": [], "note_ids": ["m8_s72_n019"]}],
              [["1.8"], ["聚乙烯保护套管", "聚乙烯"]], forbidden=["2.4", "导热硅脂", "C-05"], max_notes=1),
        # P15: similar_object_near_miss
        q_ans("m8_q749", S, "compositional", "东线海缆衰减曲线导出卡在缺少什么配件，且海缆段C-04浅滩埋深是多少米？",
              [{"memory_ids": ["m8_s72_m006"], "note_ids": ["m8_s72_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s72_n019"]}],
              [["单模尾纤转接头"], ["1.8"]], forbidden=["2.4", "导热硅脂"]),
        q_neg("m8_q750", S, "海缆巡检日志里海缆段C-06的埋深是多少米，做了什么防护处理？",
              forbidden=["1.8", "2.4", "聚乙烯", "导热硅脂"], distractor_type="similar_object_near_miss"),
        # P16: title_vs_name_boundary
        q_ans("m8_q751", S, "third_party_person", "海缆登陆站值班长薛朗眼下驻守定居在哪个市？",
              [{"memory_ids": ["m8_s72_m009"], "note_ids": ["m8_s72_n010"]}],
              [["阳江"]], forbidden=["河源", "茂名"]),
        q_neg("m8_q752", S, "大师傅目前定居在哪个城市？",
              forbidden=[], distractor_type="ambiguous_shared_honorific"),
        # P17: title_vs_name_boundary (#2)
        q_ans("m8_q753", S, "third_party_person", "薛朗宇常住哪座城，专攻哪门手艺？",
              [{"memory_ids": ["m8_s72_m010"], "note_ids": ["m8_s72_n011"]}],
              [["河源"], ["手工宣纸捞帘编竹", "捞帘编竹"]], forbidden=["阳江"]),
        q_neg("m8_q754", S, "海底光缆首席潜航总监现在常住哪座城？",
              forbidden=["阳江", "河源", "汕尾", "茂名"], distractor_type="title_mistaken_for_name"),
        # P18: pronoun_alias_counterfactual
        q_ans("m8_q755", S, "third_party_person", "站里叫老孔的那位住茂名，他现在在哪家通信站工作、管什么？",
              [{"memory_ids": ["m8_s72_m012"], "note_ids": ["m8_s72_n012"]}],
              [["潮州海事通信站"], ["终端供电"]], extra_mids=["m8_s72_m011"], forbidden=["揭阳海缆运维中心"]),
        q_neg("m8_q756", S, "雷钧在当前空间里住在哪个市，管什么业务？",
              forbidden=["铜陵", "茂名", "阳江"], distractor_type="ghost_cross_space_person"),
        # P19: temporal_state_flip
        q_ans("m8_q757", S, "time_change_current", "目前我常驻的主力巡护登陆站固定在哪里？",
              [{"memory_ids": ["m8_s72_m004"], "note_ids": ["m8_s72_n005"]}],
              [["汕尾红海湾", "汕尾"]], forbidden=["茂名", "河源"]),
        q_ans("m8_q758", S, "time_change_history", "2022年之前我最早在哪个滨海登陆点巡查光缆路由？",
              [{"memory_ids": ["m8_s72_m004"], "note_ids": ["m8_s72_n003"]}],
              [["茂名滨海登陆点", "茂名"]], forbidden=["河源", "汕尾"]),
        # P20: certainty_conflict_flip
        q_ans("m8_q759", S, "third_party_person", "丁瑶已经正式定居在哪座城市，负责什么监控工作？",
              [{"memory_ids": ["m8_s72_m013"], "note_ids": ["m8_s72_n013"]}],
              [["河源"], ["纸浆发酵监控"]], forbidden=["揭阳"]),
        q_neg("m8_q760", S, "丁瑶年底已经落实调往哪座城市？",
              forbidden=["揭阳"], distractor_type="uncertain_coordinated_claim"),
        # P21: intro_clause_invariance (#2 — default vs condition flip)
        q_ans("m8_q761", S, "conditioned_preference", "平时捞普通生宣我主要用哪种纸浆？",
              [{"memory_ids": ["m8_s72_m005"], "note_ids": ["m8_s72_n006"]}],
              [["青檀皮浆"]]),
        q_ans("m8_q762", S, "conditioned_preference", "如果是赶制特薄蝉翼宣，我会改掺哪种浆料？",
              [{"memory_ids": ["m8_s72_m005"], "note_ids": ["m8_s72_n006"]}],
              [["桑皮细浆"]]),
        # P22: certainty_conflict_flip (#2 — retracted plan vs live preference)
        q_ans("m8_q763", S, "current_fact", "晒纸刷板我固定用哪种刷子？",
              [{"memory_ids": ["m8_s72_m017"], "note_ids": ["m8_s72_n017"]}],
              [["棕毛软刷"]], forbidden=["东岸旧竹料行"]),
        q_neg("m8_q764", S, "今年古法竹帘宣纸特展最终定在哪座展馆举办？",
              forbidden=["潮州工艺馆"], distractor_type="retracted_invalidated_plan"),
    ]
