"""Transfer generalization questions batch 2 (Space m8_sp_32, m8_q319..m8_q335)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S32 = "m8_sp_32"


def build_questions_t2() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q319", S32, "time_change_current", "我现在实际定居在哪座高原省会城市？",
              [{"memory_ids": ["m8_s32_m001"], "note_ids": ["m8_s32_n002"]}],
              [["西宁"]], forbidden=["银川", "张掖", "敦煌", "金华", "三亚"]),
        q_ans("m8_q320", S32, "time_change_history", "在2024年之前我常住哪座西北城市？",
              [{"memory_ids": ["m8_s32_m001"], "note_ids": ["m8_s32_n001"]}],
              [["银川"]], forbidden=["西宁", "张掖", "敦煌", "温州"]),
        q_ans("m8_q321", S32, "time_change_history", "2021年至2023年期间我在哪所科研院所工作，担任什么职位？",
              [{"memory_ids": ["m8_s32_m002"], "note_ids": ["m8_s32_n003"]}],
              [["贺兰矿研院"], ["岩芯分析员", "岩芯"]], forbidden=["青藏地热", "水文地质", "瓯江"]),
        q_ans("m8_q322", S32, "time_change_history", "在2025年之前我业余沉迷哪项静态爱好？",
              [{"memory_ids": ["m8_s32_m003"], "note_ids": ["m8_s32_n005"]}],
              [["硬笔书法", "书法临帖", "临帖"]], forbidden=["弓箭", "反曲", "古籍"]),
        q_ans("m8_q323", S32, "conditioned_preference", "我现在业余练什么射艺项目，肩袖酸痛时怎么调整？",
              [{"memory_ids": ["m8_s32_m003"], "note_ids": ["m8_s32_n006"]}],
              [["反曲射艺", "传统弓箭", "弓箭"], ["空手推弓", "推弓稳态"]], forbidden=["硬笔书法", "单簧管"]),
        q_ans("m8_q324", S32, "third_party_person", "叶舟住在哪座城市，做什么测绘方向，下洞和涉水暗河段各用什么照明装备？",
              [{"memory_ids": ["m8_s32_m005"], "note_ids": ["m8_s32_n008"]},
               {"memory_ids": ["m8_s32_m006"], "note_ids": ["m8_s32_n009"]}],
              [["绵阳"], ["洞穴", "暗河"], ["双光源头灯", "头灯"], ["防水防爆手电", "防爆手电"]],
              forbidden=["义乌", "湖州", "面包", "蒸汽烤箱", "阶梯式"]),
        q_ans("m8_q325", S32, "third_party_person", "陆遥常住哪座城，采集温泉水样与高温沸泉防护各有什么要求？",
              [{"memory_ids": ["m8_s32_m007"], "note_ids": ["m8_s32_n010"]},
               {"memory_ids": ["m8_s32_m008"], "note_ids": ["m8_s32_n011"]}],
              [["宝鸡"], ["聚四氟乙烯"], ["芳纶手套", "隔热"]],
              forbidden=["天水", "响片", "牛肉粒"]),
        q_ans("m8_q326", S32, "third_party_person", "陆遥星常住哪里，训犬奖励方式和雷雨天的替代训练是什么？",
              [{"memory_ids": ["m8_s32_m009"], "note_ids": ["m8_s32_n012"]},
               {"memory_ids": ["m8_s32_m010"], "note_ids": ["m8_s32_n013"]}],
              [["天水"], ["响片", "牛肉粒"], ["室内服从", "服从训练"]],
              forbidden=["宝鸡", "聚四氟乙烯", "芳纶"]),
        q_ans("m8_q327", S32, "task_state", "共和盆地深井测温年报何时截止递交，当前被哪项设备问题卡住？",
              [{"memory_ids": ["m8_s32_m011"], "note_ids": ["m8_s32_n014"]}],
              [["12月30", "12-30"], ["光纤探头", "三号观测井"]], forbidden=["已完成", "已取消", "菌落测序"]),
        q_ans("m8_q328", S32, "task_state", "彭毅负责的便携式电导率仪校准和高寒移动钻井保温棚添置目前分别是什么结果？",
              [{"memory_ids": ["m8_s32_m012"], "note_ids": ["m8_s32_n015"]},
               {"memory_ids": ["m8_s32_m013"], "note_ids": ["m8_s32_n016"]}],
              [["完成", "复检"], ["放弃", "不买", "取消"]], forbidden=[]),
        q_ans("m8_q329", S32, "episodic_recall", "2026年7月我出差去张掖参加了什么学术活动，作了哪类汇报？",
              [{"memory_ids": ["m8_s32_m004"], "note_ids": ["m8_s32_n007"]}],
              [["丹霞水文论坛", "水文论坛"], ["热储回灌"]], forbidden=["山茶油", "大亚湾"]),
        q_ans("m8_q330", S32, "compositional", "陆遥和陆遥星分别常住哪座城市，各自专攻什么方向？",
              [{"memory_ids": ["m8_s32_m007"], "note_ids": ["m8_s32_n010"]},
               {"memory_ids": ["m8_s32_m009"], "note_ids": ["m8_s32_n012"]}],
              [["宝鸡"], ["温泉", "同位素", "水化学"], ["天水"], ["搜救犬"]],
              forbidden=["西宁", "绵阳", "汕头"]),
        q_ans("m8_q331", S32, "compositional", "我现在供职哪家地热机构，且彭毅手上未完成的泉眼台账截止哪天并缺什么数据？",
              [{"memory_ids": ["m8_s32_m002"], "note_ids": ["m8_s32_n004"]},
               {"memory_ids": ["m8_s32_m014"], "note_ids": ["m8_s32_n017"]}],
              [["青藏地热勘测站", "青藏地热"], ["1月9", "01-09"], ["硼锂离子", "硼锂"]],
              forbidden=["贺兰矿研院", "已放弃"]),
        q_neg("m8_q332", S32, "器材室铁柜里那台天宝GNSS接收机的机身序列号和固件版本号是多少？",
              forbidden=["序列号为", "固件版本为"], distractor_type="unknown_finer_attribute"),
        q_neg("m8_q333", S32, "目前生效的新版地热钻井每米包干费率是多少元？",
              forbidden=["一千二百", "1200"], distractor_type="invalidated_card"),
        q_neg("m8_q334", S32, "水化学师陆遥在宝鸡金台区具体住在哪条街道的哪栋楼？",
              forbidden=["城西区", "秦州区", "涪城区"], distractor_type="unknown_finer_attribute"),
        q_neg("m8_q335", S32, "水声工程师乔木森出海临检时用什么水听器？",
              forbidden=["便携式", "水听器", "消声水池", "惠州"], distractor_type="cross_space_person"),
    ]
