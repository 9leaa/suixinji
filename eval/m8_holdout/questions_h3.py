"""Holdout unseen Chinese questions batch 3 (Space m8_sp_13, m8_q137..m8_q154)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S13 = "m8_sp_13"


def build_questions_h3() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q137", S13, "time_change_current", "我目前安家定居在哪座城市？",
              [{"memory_ids": ["m8_s13_m001"], "note_ids": ["m8_s13_n002"]}],
              [["无锡"]], forbidden=["兰州", "宁波", "昆明"]),
        q_ans("m8_q138", S13, "time_change_history", "在2024年之前我常住在哪个城市？",
              [{"memory_ids": ["m8_s13_m001"], "note_ids": ["m8_s13_n001"]}],
              [["兰州"]], forbidden=["无锡", "舟山", "湛江"]),
        q_ans("m8_q139", S13, "conditioned_preference", "我现在业余练什么手工爱好，梅雨季湿度过高时如何调整？",
              [{"memory_ids": ["m8_s13_m003"], "note_ids": ["m8_s13_n004"]}],
              [["柴烧", "陶艺", "拉坯"], ["釉下彩", "素坯"]], forbidden=["胶片", "暗房", "抱石"]),
        q_ans("m8_q140", S13, "time_change_history", "在2025年之前我的业余爱好是什么？",
              [{"memory_ids": ["m8_s13_m003"], "note_ids": ["m8_s13_n003"]}],
              [["胶片", "暗房"]], forbidden=["柴烧", "陶艺", "越野骑行"]),
        q_ans("m8_q141", S13, "current_fact", "我家里养了什么宠物，分别叫什么名字？",
              [{"memory_ids": ["m8_s13_m004"], "note_ids": ["m8_s13_n005"]}],
              [["虎皮鹦鹉", "鹦鹉"], ["小青"], ["阿白"]], forbidden=["柠檬树", "迷迭香"]),
        q_ans("m8_q142", S13, "third_party_person", "谢雨常住哪个城市，在工程领域负责什么工作？",
              [{"memory_ids": ["m8_s13_m006"], "note_ids": ["m8_s13_n007"]}],
              [["常州"], ["钢箱梁", "疲劳评估", "结构工程师"]], forbidden=["大理", "客栈", "星云"]),
        q_ans("m8_q143", S13, "conditioned_preference", "谢雨外业巡检穿什么鞋靴，高温天气怎么更换？",
              [{"memory_ids": ["m8_s13_m007"], "note_ids": ["m8_s13_n008"]}],
              [["防滑钢头靴", "钢头靴"], ["三十五度", "35度", "35℃"], ["透气防刺靴", "防刺靴"]],
              forbidden=["赤道仪", "窄带滤镜"]),
        q_ans("m8_q144", S13, "third_party_person", "谢雨辰常住哪里，拍摄深空星云的器材偏好和满月期间的安排是什么？",
              [{"memory_ids": ["m8_s13_m008"], "note_ids": ["m8_s13_n009"]},
               {"memory_ids": ["m8_s13_m009"], "note_ids": ["m8_s13_n010"]}],
              [["大理"], ["赤道仪", "窄带滤镜"], ["满月"], ["校色", "后期", "暂停"]],
              forbidden=["常州", "钢头靴", "钢箱梁"]),
        q_ans("m8_q145", S13, "task_state", "顾明远负责的斜拉索张力复测数据汇总什么时候截止，目前被什么阻塞？",
              [{"memory_ids": ["m8_s13_m010"], "note_ids": ["m8_s13_n011"]}],
              [["12月31", "12-31"], ["传感器", "北塔三号"]], forbidden=["已完成", "已取消", "物业"]),
        q_ans("m8_q146", S13, "episodic_recall", "2026年11月我在无锡太湖陶瓷艺博会展出了什么作品，结果如何？",
              [{"memory_ids": ["m8_s13_m015"], "note_ids": ["m8_s13_n016"]}],
              [["柴烧茶壶", "茶壶"], ["提名"]], forbidden=["玫瑰星云", "绕标赛"]),
        q_ans("m8_q147", S13, "compositional", "2026年4月我和谢雨辰在哪里拍到了什么天体，谢雨辰平时经营什么？",
              [{"memory_ids": ["m8_s13_m014"], "note_ids": ["m8_s13_n015"]},
               {"memory_ids": ["m8_s13_m008"], "note_ids": ["m8_s13_n009"]}],
              [["苍山", "大理"], ["玫瑰星云"], ["星空客栈", "客栈"]], forbidden=["常州", "钢箱梁", "陶瓷"]),
        q_ans("m8_q148", S13, "compositional", "谢雨和谢雨辰分别常住在哪个城市？",
              [{"memory_ids": ["m8_s13_m006"], "note_ids": ["m8_s13_n007"]},
               {"memory_ids": ["m8_s13_m008"], "note_ids": ["m8_s13_n009"]}],
              [["常州"], ["大理"]], forbidden=["无锡", "兰州", "桂林"]),
        q_ans("m8_q149", S13, "compositional", "无人机桥梁巡检空域续签和高空桥检车夜间封路测试目前分别是什么状态？",
              [{"memory_ids": ["m8_s13_m012"], "note_ids": ["m8_s13_n013"]},
               {"memory_ids": ["m8_s13_m013"], "note_ids": ["m8_s13_n014"]}],
              [["完成", "办完", "批复"], ["取消", "不测"]], forbidden=[]),
        q_ans("m8_q150", S13, "compositional", "我对什么花粉敏感、秋季去西北外业需佩戴什么，且我自己目前未完成的寄送待办是什么？",
              [{"memory_ids": ["m8_s13_m005"], "note_ids": ["m8_s13_n006"]},
               {"memory_ids": ["m8_s13_m011"], "note_ids": ["m8_s13_n012"]}],
              [["荞麦花粉", "荞麦"], ["N95", "n95"], ["古窑瓷片", "瓷片", "陶瓷博物馆"]],
              forbidden=["虾蟹", "防冻预案", "无人机"]),
        q_neg("m8_q151", S13, "在2020年之前我常住在哪个城市？",
              forbidden=["兰州", "无锡", "湛江", "舟山"], distractor_type="strict_exclusive_before_year_unknown"),
        q_neg("m8_q152", S13, "实验室那台徕卡全站仪的采购金额和资产编号是多少？",
              forbidden=["万元", "千元", "编号为"], distractor_type="missing_entity_attribute"),
        q_neg("m8_q153", S13, "韩江现在常住在福州还是珠海？",
              forbidden=["福州", "珠海", "报关", "灯光"], distractor_type="cross_space_person"),
        q_neg("m8_q154", S13, "2026年度高速公路特勤巡检新通行卡的卡号和续办审批人是谁？",
              forbidden=["2025特勤通行卡", "仍然有效", "目前有效"], distractor_type="expired_credential_unknown_renewal"),
    ]
