"""Transfer generalization questions batch 1 (Space m8_sp_31, m8_q301..m8_q318)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S31 = "m8_sp_31"


def build_questions_t1() -> list[dict[str, Any]]:
    return [
        # Paraphrase pair 1: explicit residence vs short business trip (丽水) & tentative plan (衢州)
        q_ans("m8_q301", S31, "time_change_current", "我目前的固定常住城市是哪一座？",
              [{"memory_ids": ["m8_s31_m001"], "note_ids": ["m8_s31_n002"]}],
              [["金华"]], forbidden=["台州", "温州", "丽水", "衢州", "西宁", "三亚"]),
        q_ans("m8_q302", S31, "time_change_current", "眼下我日常落脚安家的城市在哪里？",
              [{"memory_ids": ["m8_s31_m001"], "note_ids": ["m8_s31_n002"]}],
              [["金华"]], forbidden=["台州", "温州", "丽水", "衢州", "西宁", "三亚"]),
        q_ans("m8_q303", S31, "time_change_history", "在2022年之前我曾落脚住过哪座浙南城市？",
              [{"memory_ids": ["m8_s31_m001"], "note_ids": ["m8_s31_n003"]}],
              [["温州"]], forbidden=["台州", "金华", "丽水", "银川"]),
        q_ans("m8_q304", S31, "time_change_history", "2021年至2024年期间我在哪家工坊任职，做什么岗位？",
              [{"memory_ids": ["m8_s31_m002"], "note_ids": ["m8_s31_n004"]}],
              [["瓯江发酵工坊"], ["酵种技术员", "技术员"]], forbidden=["婺州麦田", "主厨", "贺兰矿研院"]),
        q_ans("m8_q305", S31, "conditioned_preference", "制作欧包平时采取哪种发酵节奏，午市临时加单怎么变通？",
              [{"memory_ids": ["m8_s31_m004"], "note_ids": ["m8_s31_n007"]}],
              [["十二小时", "12小时", "低温冷藏"], ["恒温醒发箱", "醒发箱", "快发"]], forbidden=["风冷钢磨", "石磨"]),
        q_ans("m8_q306", S31, "conditioned_preference", "磨全麦面粉平时首选哪种工艺，超过五十公斤大单换成什么机器？",
              [{"memory_ids": ["m8_s31_m005"], "note_ids": ["m8_s31_n008"]}],
              [["石磨"], ["风冷钢磨机", "钢磨机"]], forbidden=["醒发箱", "蒸汽烤箱"]),
        q_ans("m8_q307", S31, "third_party_person", "叶舟平时定居哪儿，烤法棍的烤箱偏好和梅雨闷热天的配比调整是什么？",
              [{"memory_ids": ["m8_s31_m006"], "note_ids": ["m8_s31_n009"]},
               {"memory_ids": ["m8_s31_m007"], "note_ids": ["m8_s31_n010"]}],
              [["义乌"], ["石板蒸汽烤箱", "蒸汽烤箱"], ["两成", "20%", "含水量"]],
              forbidden=["湖州", "绵阳", "双光源", "阶梯式", "拉格"]),
        q_ans("m8_q308", S31, "third_party_person", "叶舟航常住哪座城，糖化控温和酿拉格底发酵各有什么温控要求？",
              [{"memory_ids": ["m8_s31_m008"], "note_ids": ["m8_s31_n011"]},
               {"memory_ids": ["m8_s31_m009"], "note_ids": ["m8_s31_n012"]}],
              [["湖州"], ["阶梯式浸出", "阶梯式"], ["十度", "10度", "10℃"]],
              forbidden=["义乌", "绵阳", "石板", "头灯"]),
        q_ans("m8_q309", S31, "task_state", "黑麦酸面团菌群检测表须在何时交出，眼下卡在什么外协环节？",
              [{"memory_ids": ["m8_s31_m010"], "note_ids": ["m8_s31_n013"]}],
              [["12月31", "12-31"], ["菌落测序", "测序报告"]], forbidden=["已完成", "已取消", "光纤探头"]),
        q_ans("m8_q310", S31, "task_state", "邓启名下的跨年快闪摊位和有机小麦采购合同目前各是什么状态与堵点？",
              [{"memory_ids": ["m8_s31_m012"], "note_ids": ["m8_s31_n015"]},
               {"memory_ids": ["m8_s31_m013"], "note_ids": ["m8_s31_n016"]}],
              [["取消", "不办"], ["2027年1月11", "2027-01-11", "1月11", "待办"], ["农残", "面粉厂"]],
              forbidden=["已完成"]),
        q_ans("m8_q311", S31, "episodic_recall", "2026年6月我临时出差去丽水考察了什么作坊，带回了什么样品？",
              [{"memory_ids": ["m8_s31_m003"], "note_ids": ["m8_s31_n006"]}],
              [["山茶油", "榨坊"], ["冷榨油", "两桶"]], forbidden=["水文论坛", "珊瑚礁"]),
        q_ans("m8_q312", S31, "compositional", "叶舟和叶舟航分别常住在哪个城市，各自做什么行当？",
              [{"memory_ids": ["m8_s31_m006"], "note_ids": ["m8_s31_n009"]},
               {"memory_ids": ["m8_s31_m008"], "note_ids": ["m8_s31_n011"]}],
              [["义乌"], ["面包师", "长棍"], ["湖州"], ["麦芽师", "大麦"]],
              forbidden=["绵阳", "洞穴", "宝鸡"]),
        q_ans("m8_q313", S31, "compositional", "我现在在哪家烘焙实验室担任什么职务，且发酵间紫外杀菌灯管更换进度如何？",
              [{"memory_ids": ["m8_s31_m002"], "note_ids": ["m8_s31_n005"]},
               {"memory_ids": ["m8_s31_m011"], "note_ids": ["m8_s31_n014"]}],
              [["婺州麦田"], ["研发主厨", "主厨"], ["完工", "验收", "完成"]],
              forbidden=["瓯江发酵工坊", "已取消"]),
        q_neg("m8_q314", S31, "废弃停用的旧面粉冷库机械门闩编号是多少？",
              forbidden=["5183"], distractor_type="forgotten_note"),
        q_neg("m8_q315", S31, "过户注销的旧配送车牌号是什么？",
              forbidden=["浙G719", "G719"], distractor_type="redacted_span"),
        q_neg("m8_q316", S31, "烘焙间那台瑞士螺旋和面机的电机额定功率和购置发票号是多少？",
              forbidden=["千瓦", "瓦", "发票号为"], distractor_type="unknown_finer_attribute"),
        q_neg("m8_q317", S31, "明年春天衢州非遗谷物发酵市集的确认摊位号和正式出发日期是什么？",
              forbidden=["已经拍板", "正式定案"], distractor_type="uncertain_plan_finer_unknown"),
        q_neg("m8_q318", S31, "搜救犬训导员陆遥星常住哪座城市？",
              forbidden=["天水", "宝鸡", "金华"], distractor_type="cross_space_person"),
    ]
