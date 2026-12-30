"""Transfer generalization questions batch 3 (Space m8_sp_33, m8_q336..m8_q352)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S33 = "m8_sp_33"


def build_questions_t3() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q336", S33, "time_change_current", "我现在长期定居在哪座滨海城市？",
              [{"memory_ids": ["m8_s33_m001"], "note_ids": ["m8_s33_n002"]}],
              [["三亚"]], forbidden=["海口", "北海", "金华", "西宁"]),
        q_ans("m8_q337", S33, "time_change_history", "在2024年之前我曾常住哪座海南城市？",
              [{"memory_ids": ["m8_s33_m001"], "note_ids": ["m8_s33_n001"]}],
              [["海口"]], forbidden=["三亚", "北海", "温州", "银川"]),
        q_ans("m8_q338", S33, "time_change_history", "2021年至2024年期间我业余热衷什么手工修复？",
              [{"memory_ids": ["m8_s33_m003"], "note_ids": ["m8_s33_n003"]}],
              [["古籍", "线装修复"]], forbidden=["单簧管", "木管", "硬笔书法"]),
        q_ans("m8_q339", S33, "conditioned_preference", "我现在业余调修哪种木管乐器，空气湿度过高时改做什么工序？",
              [{"memory_ids": ["m8_s33_m003"], "note_ids": ["m8_s33_n004"]}],
              [["单簧管"], ["金属按键垫片", "按键垫片", "垫片"]], forbidden=["古籍", "托裱", "弓箭"]),
        q_ans("m8_q340", S33, "current_fact", "鱼缸里养的两条观赏鱼分别叫什么名字？",
              [{"memory_ids": ["m8_s33_m004"], "note_ids": ["m8_s33_n005"]}],
              [["靛青"], ["赤焰"]], forbidden=["丁腈", "乳胶"]),
        q_ans("m8_q341", S33, "current_fact", "我对哪种材质手套会接触过敏，出海检修需换戴什么手套？",
              [{"memory_ids": ["m8_s33_m005"], "note_ids": ["m8_s33_n006"]}],
              [["乳胶"], ["丁腈"]], forbidden=["芳纶", "防寒服"]),
        q_ans("m8_q342", S33, "third_party_person", "乔木常住哪座城，潜水巡礁和浅滩高温水域分别穿什么装备？",
              [{"memory_ids": ["m8_s33_m007"], "note_ids": ["m8_s33_n008"]},
               {"memory_ids": ["m8_s33_m008"], "note_ids": ["m8_s33_n009"]}],
              [["汕头"], ["防寒服", "五毫米", "5毫米"], ["水母衣", "三毫米", "3毫米"]],
              forbidden=["惠州", "消声水池", "水听器"]),
        q_ans("m8_q343", S33, "third_party_person", "乔木森住在哪座城市，常规测声呐频响和出海临检分别采用什么校准方案？",
              [{"memory_ids": ["m8_s33_m009"], "note_ids": ["m8_s33_n010"]},
               {"memory_ids": ["m8_s33_m010"], "note_ids": ["m8_s33_n011"]}],
              [["惠州"], ["消声水池"], ["便携式", "水听器"]],
              forbidden=["汕头", "防寒服", "水母衣"]),
        q_ans("m8_q344", S33, "task_state", "魏平经手的沉船木质构件含水率检测表何时截止提交，眼下卡在何处？",
              [{"memory_ids": ["m8_s33_m011"], "note_ids": ["m8_s33_n012"]}],
              [["12月31", "12-31"], ["干燥箱", "温控模块"]], forbidden=["已完成", "已取消", "光纤探头"]),
        q_ans("m8_q345", S33, "episodic_recall", "2026年5月我乘科考船去北海涠洲岛潜测了什么，完成了哪些布设？",
              [{"memory_ids": ["m8_s33_m006"], "note_ids": ["m8_s33_n007"]}],
              [["珊瑚礁"], ["海床基线", "三处"]], forbidden=["山茶油", "水文论坛"]),
        q_ans("m8_q346", S33, "compositional", "2026年10月我和乔木森在惠州大亚湾完成了什么海试，乔木森平时主攻什么方向？",
              [{"memory_ids": ["m8_s33_m015"], "note_ids": ["m8_s33_n016"]},
               {"memory_ids": ["m8_s33_m009"], "note_ids": ["m8_s33_n010"]}],
              [["换能器", "海试"], ["多波束", "标定", "水声"]], forbidden=["汕头", "幼鱼", "珊瑚礁"]),
        q_ans("m8_q347", S33, "compositional", "声呐缆绳防水接头耐压测试与西沙深潜打捞模拟演练目前分别处于什么状态？",
              [{"memory_ids": ["m8_s33_m013"], "note_ids": ["m8_s33_n014"]},
               {"memory_ids": ["m8_s33_m014"], "note_ids": ["m8_s33_n015"]}],
              [["通过", "验收", "完成"], ["取消", "不办"]], forbidden=[]),
        q_ans("m8_q348", S33, "compositional", "乔木和乔木森分别住在哪里，且我自己未寄出的单簧管样管任务截止日期是什么？",
              [{"memory_ids": ["m8_s33_m007"], "note_ids": ["m8_s33_n008"]},
               {"memory_ids": ["m8_s33_m009"], "note_ids": ["m8_s33_n010"]},
               {"memory_ids": ["m8_s33_m012"], "note_ids": ["m8_s33_n013"]}],
              [["汕头"], ["惠州"], ["1月8", "01-08"]], forbidden=["三亚", "已取消", "干燥箱"]),
        q_neg("m8_q349", S33, "在2020年之前我长居在哪座海岛城市？",
              forbidden=["海口", "三亚", "北海", "温州"], distractor_type="strict_before_year_unknown"),
        q_neg("m8_q350", S33, "库房防潮柜里那套水下微距光学镜头组的购买单价和保修卡号是多少？",
              forbidden=["万元", "保修卡号为"], distractor_type="unknown_finer_attribute"),
        q_neg("m8_q351", S33, "2026年度海域水下考古新作业证的证件编号和核发日期是什么？",
              forbidden=["2025水下考古", "仍然有效", "目前有效"], distractor_type="expired_credential_unknown_renewal"),
        q_neg("m8_q352", S33, "叶舟目前常住在义乌还是绵阳？",
              forbidden=["义乌", "绵阳", "面包", "洞穴"], distractor_type="cross_space_person"),
    ]
