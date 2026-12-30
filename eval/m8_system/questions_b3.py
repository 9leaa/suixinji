"""M8 unseen Chinese questions batch 3 (Space m8_sp_03, m8_q037..m8_q052)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S3 = "m8_sp_03"


def build_questions_b3() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q037", S3, "time_change_current", "我现在常住在哪个城市？",
              [{"memory_ids": ["m8_s03_m001"], "note_ids": ["m8_s03_n002"]}],
              [["长沙"]], forbidden=["合肥", "南京", "青岛"]),
        q_ans("m8_q038", S3, "time_change_history", "我2022年读研时住在哪个城市？",
              [{"memory_ids": ["m8_s03_m001"], "note_ids": ["m8_s03_n001"]}],
              [["合肥"]], forbidden=["苏州", "厦门"]),
        q_ans("m8_q039", S3, "time_change_current", "我现在是什么运动习惯，什么情况下会暂停？",
              [{"memory_ids": ["m8_s03_m003"], "note_ids": ["m8_s03_n004"]}],
              [["夜游", "泳池"], ["生理期", "感冒"]], forbidden=["晨跑", "六点"]),
        q_ans("m8_q040", S3, "time_change_history", "我2023年以前的运动习惯是什么？",
              [{"memory_ids": ["m8_s03_m003"], "note_ids": ["m8_s03_n003"]}],
              [["晨跑"]], forbidden=["半程马拉松", "攀岩"]),
        q_ans("m8_q041", S3, "conditioned_preference", "我画商业稿和外出写生分别用什么绘画工具？",
              [{"memory_ids": ["m8_s03_m004"], "note_ids": ["m8_s03_n005"]}],
              [["数位屏"], ["水彩本", "针管笔"]], forbidden=["爱普生", "监听耳机"]),
        q_ans("m8_q042", S3, "third_party_person", "苏晴常住哪里，在工作室负责什么工作？",
              [{"memory_ids": ["m8_s03_m005"], "note_ids": ["m8_s03_n006"]}],
              [["开福区", "长沙"], ["商务", "版税"]], forbidden=["西安", "文物", "眼科"]),
        q_ans("m8_q043", S3, "conditioned_preference", "苏晴吃火锅有什么口味要求和忌口？",
              [{"memory_ids": ["m8_s03_m006"], "note_ids": ["m8_s03_n007"]}],
              [["菌汤", "清汤"], ["不吃辣", "花椒", "辣"]], forbidden=["陈醋", "香菜"]),
        q_ans("m8_q044", S3, "third_party_person", "高远住在哪个城市，挑选耳机有什么标准？",
              [{"memory_ids": ["m8_s03_m007"], "note_ids": ["m8_s03_n008"]},
               {"memory_ids": ["m8_s03_m008"], "note_ids": ["m8_s03_n009"]}],
              [["西安"], ["有线开放式", "监听耳机"], ["拒绝蓝牙", "蓝牙降噪"]], forbidden=["长沙", "合肥"]),
        q_ans("m8_q045", S3, "task_state", "方静负责的绘本印刷PDF样稿什么时候截止，目前缺什么？",
              [{"memory_ids": ["m8_s03_m009"], "note_ids": ["m8_s03_n010"]}],
              [["12月30", "12-30"], ["烫金", "工艺参数"]], forbidden=["已完成", "已取消"]),
        q_ans("m8_q046", S3, "task_state", "补寄著作权授权书和申请春季文创市集摊位这两项任务现在分别是什么状态？",
              [{"memory_ids": ["m8_s03_m011"], "note_ids": ["m8_s03_n012"]},
               {"memory_ids": ["m8_s03_m012"], "note_ids": ["m8_s03_n013"]}],
              [["完成", "寄出", "办妥"], ["放弃", "取消", "不报"]], forbidden=[]),
        q_ans("m8_q047", S3, "episodic_recall", "2026年10月我在长沙梅溪湖艺术馆举办了什么展览，首日到场多少人？",
              [{"memory_ids": ["m8_s03_m013"], "note_ids": ["m8_s03_n014"]}],
              [["秋季插画联展", "插画联展"], ["三百二十", "320"]], forbidden=["智慧医疗", "半程马拉松"]),
        q_ans("m8_q048", S3, "compositional", "我在2026年6月去西安见高远看了什么展，高远平时从事什么工作？",
              [{"memory_ids": ["m8_s03_m014"], "note_ids": ["m8_s03_n015"]},
               {"memory_ids": ["m8_s03_m007"], "note_ids": ["m8_s03_n008"]}],
              [["唐代壁画", "壁画"], ["数字化修复", "文物"]], forbidden=["插画联展", "眼科"]),
        q_ans("m8_q049", S3, "compositional", "我和苏晴的常住区域分别在哪里，我当前未完成且由自己负责的待办是什么？",
              [{"memory_ids": ["m8_s03_m001"], "note_ids": ["m8_s03_n002"]},
               {"memory_ids": ["m8_s03_m005"], "note_ids": ["m8_s03_n006"]},
               {"memory_ids": ["m8_s03_m010"], "note_ids": ["m8_s03_n011"]}],
              [["岳麓区"], ["开福区"], ["新年明信片", "明信片礼盒"]], forbidden=["合肥", "绘本印刷"]),
        q_neg("m8_q050", S3, "工作室爱普生大幅面打印机的保修到期日是哪一天？",
              forbidden=["2026年", "2027年", "2028年"], distractor_type="missing_entity_attribute"),
        q_neg("m8_q051", S3, "旧版报价单模板当前的标准单价是多少？",
              forbidden=["三百", "300"], distractor_type="invalidated_card"),
        q_neg("m8_q052", S3, "林晓现在在杭州做什么工作？",
              forbidden=["工业设计师", "杭州", "眼科医生", "重庆"], distractor_type="cross_space_person"),
    ]
