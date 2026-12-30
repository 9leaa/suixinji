"""M8 unseen Chinese questions batch 1 (Space m8_sp_01, m8_q001..m8_q018)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S1 = "m8_sp_01"


def build_questions_b1() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q001", S1, "time_change_current", "我现在常住在哪个城市？",
              [{"memory_ids": ["m8_s01_m001"], "note_ids": ["m8_s01_n002"]}],
              [["南京"]], forbidden=["苏州", "厦门", "青岛", "长沙"]),
        q_ans("m8_q002", S1, "time_change_history", "我2021年的时候住在哪里？",
              [{"memory_ids": ["m8_s01_m001"], "note_ids": ["m8_s01_n004"]}],
              [["厦门"]], forbidden=["青岛", "合肥"]),
        q_ans("m8_q003", S1, "time_change_history", "我搬到南京之前常住的居住地变化历史是怎样的？",
              [{"memory_ids": ["m8_s01_m001"], "note_ids": ["m8_s01_n001"]},
               {"memory_ids": ["m8_s01_m001"], "note_ids": ["m8_s01_n004"]}],
              [["厦门"], ["苏州"]], forbidden=["青岛", "长沙"], extra_nids=["m8_s01_n002"]),
        q_ans("m8_q004", S1, "time_change_current", "我现在在哪家公司工作？",
              [{"memory_ids": ["m8_s01_m002"], "note_ids": ["m8_s01_n005"]}],
              [["青禾数科"]], forbidden=["星云互联", "海风生物", "远景医疗"]),
        q_ans("m8_q005", S1, "time_change_history", "我以前在青禾数科之前就职过哪家公司？",
              [{"memory_ids": ["m8_s01_m002"], "note_ids": ["m8_s01_n003"]}],
              [["星云互联"]], forbidden=["远景医疗", "海风生物"]),
        q_ans("m8_q006", S1, "current_fact", "我家里养的宠物是什么，叫什么名字？",
              [{"memory_ids": ["m8_s01_m003"], "note_ids": ["m8_s01_n006"]}],
              [["橘猫", "猫"], ["核桃"]], forbidden=["边牧", "松果"]),
        q_ans("m8_q007", S1, "current_fact", "我对什么食物过敏？",
              [{"memory_ids": ["m8_s01_m004"], "note_ids": ["m8_s01_n007"]}],
              [["芒果"]], forbidden=["香菜", "花椒"]),
        q_ans("m8_q008", S1, "conditioned_preference", "工作日早上我喜欢喝什么，胃不舒服时怎么调整？",
              [{"memory_ids": ["m8_s01_m005"], "note_ids": ["m8_s01_n008"]}],
              [["无糖热豆浆", "热豆浆", "豆浆"], ["温小米粥", "小米粥"]], forbidden=["耶加雪菲", "拿铁"]),
        q_ans("m8_q009", S1, "conditioned_preference", "周末露营我对营地有什么偏好，下雨天怎么安排？",
              [{"memory_ids": ["m8_s01_m006"], "note_ids": ["m8_s01_n009"]}],
              [["山谷溪边", "溪边营地"], ["室内攀岩", "攀岩馆"]], forbidden=["恒温泳池"]),
        q_ans("m8_q010", S1, "third_party_person", "林晓现在住在哪个城市？",
              [{"memory_ids": ["m8_s01_m007"], "note_ids": ["m8_s01_n010"]}],
              [["杭州"]], forbidden=["武汉", "重庆", "眼科医生"]),
        q_ans("m8_q011", S1, "third_party_person", "林晓峰住在哪个城市，平时喝茶有什么习惯和禁忌？",
              [{"memory_ids": ["m8_s01_m009"], "note_ids": ["m8_s01_n012"]},
               {"memory_ids": ["m8_s01_m010"], "note_ids": ["m8_s01_n013"]}],
              [["武汉"], ["大红袍", "乌龙茶"], ["十点", "10点"]], forbidden=["杭州", "香菜", "陈醋"]),
        q_ans("m8_q012", S1, "task_state", "季度预算核对表这项待办什么时候截止，目前卡在哪里？",
              [{"memory_ids": ["m8_s01_m011"], "note_ids": ["m8_s01_n014"]}],
              [["12月30", "12-30"], ["财务部", "差旅明细"]], forbidden=["已完成", "已取消"]),
        q_ans("m8_q013", S1, "task_state", "周明负责的海南团建民宿预订现在是什么状态？",
              [{"memory_ids": ["m8_s01_m013"], "note_ids": ["m8_s01_n016"]}],
              [["取消", "不办"]], forbidden=["已完成", "待办"]),
        q_ans("m8_q014", S1, "episodic_recall", "2026年5月我在苏州参加过什么体育比赛，成绩如何？",
              [{"memory_ids": ["m8_s01_m015"], "note_ids": ["m8_s01_n018"]}],
              [["半程马拉松", "半马"], ["1小时54分"]], forbidden=["夜游", "晨跑"]),
        q_ans("m8_q015", S1, "compositional", "我和林晓现在分别常住在哪个城市？",
              [{"memory_ids": ["m8_s01_m001"], "note_ids": ["m8_s01_n002"]},
               {"memory_ids": ["m8_s01_m007"], "note_ids": ["m8_s01_n010"]}],
              [["南京"], ["杭州"]], forbidden=["武汉", "重庆", "青岛"]),
        q_neg("m8_q016", S1, "临时仓库旧门禁编号是多少？",
              forbidden=["4829"], distractor_type="forgotten_note"),
        q_neg("m8_q017", S1, "陈浩在哪个城市上班？",
              forbidden=["济南", "大连", "南京"], distractor_type="cross_space_person"),
        q_neg("m8_q018", S1, "我确定明年春天要去成都出差吗？",
              forbidden=["确定要去成都", "已经确定去成都"], distractor_type="uncertain_assertion"),
    ]
