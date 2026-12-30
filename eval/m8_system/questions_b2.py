"""M8 unseen Chinese questions batch 2 (Space m8_sp_02, m8_q019..m8_q036)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S2 = "m8_sp_02"


def build_questions_b2() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q019", S2, "current_fact", "我现在常住在哪个城市？",
              [{"memory_ids": ["m8_s02_m001"], "note_ids": ["m8_s02_n001"]}],
              [["青岛"]], forbidden=["南京", "苏州", "长沙"]),
        q_ans("m8_q020", S2, "time_change_current", "我现在在哪家单位工作？",
              [{"memory_ids": ["m8_s02_m002"], "note_ids": ["m8_s02_n003"]}],
              [["海风生物"]], forbidden=["远景医疗", "青禾数科", "星云互联"]),
        q_ans("m8_q021", S2, "time_change_history", "我2024年的时候在哪家公司工作？",
              [{"memory_ids": ["m8_s02_m002"], "note_ids": ["m8_s02_n002"]}],
              [["远景医疗"]], forbidden=["星云互联", "青禾数科"]),
        q_ans("m8_q022", S2, "current_fact", "我养的宠物是什么品种，叫什么名字？",
              [{"memory_ids": ["m8_s02_m003"], "note_ids": ["m8_s02_n004"]}],
              [["边牧"], ["松果"]], forbidden=["橘猫", "核桃"]),
        q_ans("m8_q023", S2, "conditioned_preference", "我现在喝咖啡有什么偏好和禁忌时间？",
              [{"memory_ids": ["m8_s02_m004"], "note_ids": ["m8_s02_n005"]}],
              [["耶加雪菲", "手冲"], ["四点", "4点"]], forbidden=["燕麦拿铁", "豆浆", "十点"]),
        q_ans("m8_q024", S2, "time_change_history", "我2024年以前喝咖啡的习惯是什么？",
              [{"memory_ids": ["m8_s02_m004"], "note_ids": ["m8_s02_n006"]}],
              [["燕麦拿铁", "拿铁"]], forbidden=["豆浆", "大红袍"]),
        q_ans("m8_q025", S2, "third_party_person", "林晓现在住在哪里，从事什么职业？",
              [{"memory_ids": ["m8_s02_m005"], "note_ids": ["m8_s02_n007"]}],
              [["重庆"], ["眼科医生"]], forbidden=["杭州", "工业设计师", "武汉"]),
        q_ans("m8_q026", S2, "conditioned_preference", "林晓看电影有什么偏好和忌讳？",
              [{"memory_ids": ["m8_s02_m006"], "note_ids": ["m8_s02_n008"]}],
              [["IMAX", "杜比"], ["恐怖片"]], forbidden=["陈醋", "香菜"]),
        q_ans("m8_q027", S2, "third_party_person", "陈浩住在哪个城市，出差选酒店有什么条件？",
              [{"memory_ids": ["m8_s02_m007"], "note_ids": ["m8_s02_n009"]},
               {"memory_ids": ["m8_s02_m008"], "note_ids": ["m8_s02_n010"]}],
              [["济南"], ["泳池"], ["六百", "600"]], forbidden=["大连", "生物统计", "深色主题"]),
        q_ans("m8_q028", S2, "third_party_person", "陈浩宇住在哪个城市，阅读论文和打印评审稿各有什么习惯？",
              [{"memory_ids": ["m8_s02_m009"], "note_ids": ["m8_s02_n011"]},
               {"memory_ids": ["m8_s02_m010"], "note_ids": ["m8_s02_n012"]}],
              [["大连"], ["深色主题"], ["白底黑字"]], forbidden=["济南", "泳池", "六百"]),
        q_ans("m8_q029", S2, "task_state", "伦理审查补充材料任务何时截止，目前阻塞项是什么？",
              [{"memory_ids": ["m8_s02_m011"], "note_ids": ["m8_s02_n013"]}],
              [["12月31", "12-31"], ["医院盖章", "盖章"]], forbidden=["已完成", "已取消", "财务部"]),
        q_ans("m8_q030", S2, "task_state", "许宁负责的样本冷链巡检脚本和基因测序流水线压测报告分别是什么进展？",
              [{"memory_ids": ["m8_s02_m012"], "note_ids": ["m8_s02_n014"]},
               {"memory_ids": ["m8_s02_m013"], "note_ids": ["m8_s02_n015"]}],
              [["完成", "验收"], ["2027年1月12", "2027-01-12", "1月12", "待办"]], forbidden=["已取消"]),
        q_ans("m8_q031", S2, "episodic_recall", "2026年9月我在青岛国际会展中心参加了什么活动并分享了什么主题？",
              [{"memory_ids": ["m8_s02_m014"], "note_ids": ["m8_s02_n016"]}],
              [["智慧医疗峰会"], ["数据脱敏"]], forbidden=["半程马拉松", "插画联展"]),
        q_ans("m8_q032", S2, "compositional", "陈浩和陈浩宇分别住在哪个城市？",
              [{"memory_ids": ["m8_s02_m007"], "note_ids": ["m8_s02_n009"]},
               {"memory_ids": ["m8_s02_m009"], "note_ids": ["m8_s02_n011"]}],
              [["济南"], ["大连"]], forbidden=["青岛", "重庆", "杭州"]),
        q_neg("m8_q033", S2, "办公区搬迁前的旧工位编号是多少？",
              forbidden=["B409", "b409"], distractor_type="redacted_span"),
        q_neg("m8_q034", S2, "我买《临床试验统计方法》这本书花了多少钱？",
              forbidden=["元", "块"], distractor_type="missing_entity_attribute"),
        q_neg("m8_q035", S2, "苏晴吃火锅偏好什么锅底？",
              forbidden=["菌汤", "清汤", "花椒"], distractor_type="cross_space_person"),
        q_neg("m8_q036", S2, "陈浩的本科毕业院校是哪所大学？",
              forbidden=["山东大学", "清华大学", "北京大学"], distractor_type="unrecorded_person_attr"),
    ]
