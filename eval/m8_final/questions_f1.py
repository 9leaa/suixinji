"""Final holdout unseen concise Chinese questions batch 1 (Space m8_sp_21, m8_q201..m8_q217)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S21 = "m8_sp_21"


def build_questions_f1() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q201", S21, "time_change_current", "我眼下落脚长居在东北哪座城？",
              [{"memory_ids": ["m8_s21_m001"], "note_ids": ["m8_s21_n002"]}],
              [["长春"]], forbidden=["哈尔滨", "沈阳", "太原", "嘉兴"]),
        q_ans("m8_q202", S21, "time_change_history", "在2022年之前我曾落脚住过哪座城市？",
              [{"memory_ids": ["m8_s21_m001"], "note_ids": ["m8_s21_n003"]}],
              [["沈阳"]], forbidden=["哈尔滨", "长春", "太原", "南昌"]),
        q_ans("m8_q203", S21, "time_change_current", "我现在供职于哪家机构，担任什么岗位？",
              [{"memory_ids": ["m8_s21_m002"], "note_ids": ["m8_s21_n005"]}],
              [["北林种质库"], ["保藏员", "寒地作物"]], forbidden=["松花农研所", "田间试验员", "晋韵古建院"]),
        q_ans("m8_q204", S21, "time_change_history", "在2025年之前我在哪所科研单位上班？",
              [{"memory_ids": ["m8_s21_m002"], "note_ids": ["m8_s21_n004"]}],
              [["松花农研所"]], forbidden=["北林种质库", "古建营造社", "晋韵古建院"]),
        q_ans("m8_q205", S21, "current_fact", "家中饲养的两只爬宠分别叫什么？",
              [{"memory_ids": ["m8_s21_m003"], "note_ids": ["m8_s21_n006"]}],
              [["青苔"], ["砾石"]], forbidden=["芝麻", "柯基"]),
        q_ans("m8_q206", S21, "conditioned_preference", "冬天滑雪我常选哪条雪道，极寒降温时怎么替代锻炼？",
              [{"memory_ids": ["m8_s21_m004"], "note_ids": ["m8_s21_n007"]}],
              [["长白山", "北坡中级道"], ["室内恒温跑道", "慢跑", "跑道"]], forbidden=["皮划艇", "划船机"]),
        q_ans("m8_q207", S21, "conditioned_preference", "平时记实验样本台账我爱用什么载体，跨单位联合审查时有什么额外要求？",
              [{"memory_ids": ["m8_s21_m005"], "note_ids": ["m8_s21_n008"]}],
              [["纸质手账", "双栏", "手账"], ["电子表格"]], forbidden=["墨水屏", "双屏"]),
        q_ans("m8_q208", S21, "third_party_person", "宋宁现居哪座城市，冬季外业穿搭与进液氮库时各有什么讲究？",
              [{"memory_ids": ["m8_s21_m006"], "note_ids": ["m8_s21_n009"]},
               {"memory_ids": ["m8_s21_m007"], "note_ids": ["m8_s21_n010"]}],
              [["吉林"], ["羊毛抓绒", "抓绒内胆"], ["化纤"]],
              forbidden=["呼和浩特", "洛阳", "奶茶", "打坐", "咖啡因"]),
        q_ans("m8_q209", S21, "third_party_person", "宋宁远住在哪里，热饮喜好与晨间空腹禁忌分别是什么？",
              [{"memory_ids": ["m8_s21_m008"], "note_ids": ["m8_s21_n011"]},
               {"memory_ids": ["m8_s21_m009"], "note_ids": ["m8_s21_n012"]}],
              [["呼和浩特"], ["蒙古奶茶", "奶茶"], ["砖茶", "浓砖茶"]],
              forbidden=["吉林", "洛阳", "化纤", "打坐"]),
        q_ans("m8_q210", S21, "task_state", "种质库液氮液位年报的核验截止时间是什么，当下受限于什么卡点？",
              [{"memory_ids": ["m8_s21_m010"], "note_ids": ["m8_s21_n013"]}],
              [["12月31", "12-31"], ["压力表", "三号冷罐"]], forbidden=["已完成", "已取消", "点云"]),
        q_ans("m8_q211", S21, "task_state", "严明名下的湿地候鸟联测与东北大豆种质目录修订稿各自处于什么进展？",
              [{"memory_ids": ["m8_s21_m012"], "note_ids": ["m8_s21_n015"]},
               {"memory_ids": ["m8_s21_m013"], "note_ids": ["m8_s21_n016"]}],
              [["取消", "不去"], ["2027年1月10", "2027-01-10", "1月10", "待办"], ["抗倒伏", "育种组"]],
              forbidden=["已完成"]),
        q_ans("m8_q212", S21, "episodic_recall", "2026年9月我在长白山保护区收获了什么林木样本，数量是多少？",
              [{"memory_ids": ["m8_s21_m014"], "note_ids": ["m8_s21_n017"]}],
              [["红松球果", "球果"], ["十二份", "12份"]], forbidden=["云冈", "龙舟"]),
        q_ans("m8_q213", S21, "compositional", "宋宁和宋宁远分别常住哪座城市，各自专攻什么方向？",
              [{"memory_ids": ["m8_s21_m006"], "note_ids": ["m8_s21_n009"]},
               {"memory_ids": ["m8_s21_m008"], "note_ids": ["m8_s21_n011"]}],
              [["吉林"], ["冻存", "保藏"], ["呼和浩特"], ["盐碱地", "土壤化学"]],
              forbidden=["洛阳", "颜料", "大同"]),
        q_neg("m8_q214", S21, "已经拆除的旧冷库机械挂锁编号是多少？",
              forbidden=["9642"], distractor_type="forgotten_note"),
        q_neg("m8_q215", S21, "报废注销的旧采样越野车牌号是什么？",
              forbidden=["黑A804", "A804"], distractor_type="redacted_span"),
        q_neg("m8_q216", S21, "明年夏天延吉林下参调研的获批经费额度和出发日期是多少？",
              forbidden=["已经获批", "已批复"], distractor_type="uncertain_partial_unknown"),
        q_neg("m8_q217", S21, "程风云目前在石家庄负责哪项工作？",
              forbidden=["展柜配光", "展陈灯光", "石家庄", "大同"], distractor_type="cross_space_person"),
    ]
