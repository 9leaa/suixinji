"""Questions for Space 92 (m8_q925..m8_q948): 16 answerable + 8 unanswerable."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S = "m8_sp_92"


def build_questions_s92() -> list[dict[str, Any]]:
    return [
        # cc_p10 (change_relationship)
        q_ans("m8_q925", S, "current_fact", "刚把三十枚黄铜帆眼扣验收完，顺便问一句，我本人平时定居在哪座城市？",
              [{"memory_ids": ["m8_s92_m001"], "note_ids": ["m8_s92_n001"]}],
              [["安康"]], forbidden=["铜川", "渭南", "商洛", "帆眼扣"], max_mems=1, max_notes=1),
        q_ans("m8_q926", S, "current_fact", "手工木帆缝补作坊的营业执照注册在哪个城市？",
              [{"memory_ids": ["m8_s92_m003"], "note_ids": ["m8_s92_n002"]}],
              [["铜川"]], forbidden=["安康", "渭南", "商洛"], max_mems=1, max_notes=1),
        # cc_p11 (change_relationship)
        q_ans("m8_q927", S, "compositional", "我平时定居在哪座城市，而木帆作坊执照又注册在哪儿？",
              [{"memory_ids": ["m8_s92_m001"], "note_ids": ["m8_s92_n001"]},
               {"memory_ids": ["m8_s92_m003"], "note_ids": ["m8_s92_n002"]}],
              [["安康"], ["铜川"]], forbidden=["渭南", "商洛"]),
        q_ans("m8_q928", S, "compositional", "防霜风塔联调待办卡在缺少什么探头，且风塔T-12齿轮箱油温偏低后换了什么润滑脂？",
              [{"memory_ids": ["m8_s92_m006"], "note_ids": ["m8_s92_n007"]},
               {"memory_ids": [], "note_ids": ["m8_s92_n020"]}],
              [["逆温层无线测温探头"], ["低温合成脂"]], forbidden=["防冰硅油", "420"]),
        # cc_p12 (change_object)
        q_ans("m8_q929", S, "current_fact", "防风塔巡检录里，风塔T-11霜夜启机转速是多少，叶尖结霜后加喷了什么？",
              [{"memory_ids": [], "note_ids": ["m8_s92_n019"]}],
              [["420"], ["防冰硅油"]], forbidden=["380", "低温合成脂", "T-12"], max_notes=1),
        q_ans("m8_q930", S, "current_fact", "防风塔巡检录里，风塔T-12霜夜启机转速是多少，油温偏低后改换了什么？",
              [{"memory_ids": [], "note_ids": ["m8_s92_n020"]}],
              [["380"], ["低温合成脂"]], forbidden=["420", "防冰硅油", "T-11"], max_notes=1),
        # cc_p13 (change_object)
        q_ans("m8_q931", S, "current_fact", "缝帆时保护手掌我固定戴什么工具？",
              [{"memory_ids": ["m8_s92_m017"], "note_ids": ["m8_s92_n018"]}],
              [["手掌皮顶针"]], forbidden=["东门帆布旧货店"]),
        q_neg("m8_q932", S, "防风塔巡检录里，风塔T-13霜夜启机转速是多少，采取了什么维护措施？",
              forbidden=["420", "380", "防冰硅油", "低温合成脂"], distractor_type="change_object_near_miss"),
        # cc_p14 (change_person)
        q_ans("m8_q933", S, "third_party_person", "防风塔机电班长童越目前定居在哪个城市？",
              [{"memory_ids": ["m8_s92_m009"], "note_ids": ["m8_s92_n010"]}],
              [["延安"]], forbidden=["固原", "铜川"]),
        q_neg("m8_q934", S, "大师兄目前定居在哪座城市？",
              forbidden=[], distractor_type="change_person_ambiguous_honorific"),
        # cc_p15 (change_person)
        q_ans("m8_q935", S, "third_party_person", "童越舟常住哪座城，专做哪门工艺？",
              [{"memory_ids": ["m8_s92_m010"], "note_ids": ["m8_s92_n011"]}],
              [["固原"], ["古帆麻绳打结编索", "打结编索"]], forbidden=["延安"]),
        q_neg("m8_q936", S, "茶园防霜总督察眼下常住哪座城？",
              forbidden=["安康", "延安", "固原", "铜川"], distractor_type="change_person_unheld_title"),
        # cc_p16 (change_time)
        q_ans("m8_q937", S, "time_change_history", "2023年至2024年期间我调往哪片高坡茶园负责防霜风塔巡检？",
              [{"memory_ids": ["m8_s92_m004"], "note_ids": ["m8_s92_n004"]}],
              [["延安高坡茶园", "延安"]], forbidden=["固原", "安康"]),
        q_neg("m8_q938", S, "2022年之前我最早在哪个山梁装过茶园防霜风塔？",
              forbidden=["固原", "延安", "安康"], distractor_type="change_time_forgotten_v1"),
        # cc_p17 (change_time)
        q_ans("m8_q939", S, "third_party_person", "伍浩已经正式定居哪座城市，负责什么值班？",
              [{"memory_ids": ["m8_s92_m013"], "note_ids": ["m8_s92_n014"]}],
              [["铜川"], ["茶园霜冻预警值班", "霜冻预警值班"]], forbidden=["渭南"]),
        q_neg("m8_q940", S, "伍浩年底已经落实调往哪座城支援？",
              forbidden=["渭南", "铜川"], distractor_type="change_time_unconfirmed_future"),
        # cc_p18 (change_object)
        q_ans("m8_q941", S, "time_change_current", "撤销误登旧条子后，季晴目前稳定定居在哪座城市？",
              [{"memory_ids": ["m8_s92_m011"], "note_ids": ["m8_s92_n012"]}],
              [["渭南"]], forbidden=[], max_mems=1, max_notes=1),
        q_neg("m8_q942", S, "今年古法木帆工艺展最终定在哪座展馆举办？",
              forbidden=["铜川非遗馆"], distractor_type="change_object_retracted_plan"),
        # Standalone controls in S92 (4 ans + 2 neg)
        q_ans("m8_q943", S, "current_fact", "我现在供职于哪家茶业气象站，管什么设备？",
              [{"memory_ids": ["m8_s92_m002"], "note_ids": ["m8_s92_n001"]}],
              [["商洛高山茶业气象站"], ["防霜风塔管护"]], forbidden=["铜川非遗馆"], max_mems=1, max_notes=1),
        q_ans("m8_q944", S, "task_state", "三十枚黄铜帆眼扣冲压镶边验收合格了吗？",
              [{"memory_ids": ["m8_s92_m007"], "note_ids": ["m8_s92_n008"]}],
              [["已完成", "验收合格", "合格", "完成"]]),
        q_ans("m8_q945", S, "conditioned_preference", "补轻质前帆角时我只改用什么线？",
              [{"memory_ids": ["m8_s92_m005"], "note_ids": ["m8_s92_n006"]}],
              [["涤纶编织线"]]),
        q_ans("m8_q946", S, "episodic_recall", "2025年十月中旬我赴哪个城市短期出差五天交流老木帆拼接针法？",
              [{"memory_ids": ["m8_s92_m008"], "note_ids": ["m8_s92_n009"]}],
              [["渭南"]], forbidden=["铜川"]),
        q_neg("m8_q947", S, "已报废核销的那台旧机械杯式风速仪编号是多少？",
              forbidden=["V-08"], distractor_type="forgotten_note"),
        q_neg("m8_q948", S, "我在安康目前住处的具体街道和楼栋门牌号是多少？",
              forbidden=[], distractor_type="fine_grained_unknown"),
    ]
