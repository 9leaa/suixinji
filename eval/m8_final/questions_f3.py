"""Final holdout unseen concise Chinese questions batch 3 (Space m8_sp_23, m8_q235..m8_q250)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S23 = "m8_sp_23"


def build_questions_f3() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q235", S23, "time_change_current", "我目前定居在华东哪座城市？",
              [{"memory_ids": ["m8_s23_m001"], "note_ids": ["m8_s23_n002"]}],
              [["嘉兴"]], forbidden=["南昌", "长春", "太原"]),
        q_ans("m8_q236", S23, "time_change_history", "在2024年之前我长期落脚在哪座城市？",
              [{"memory_ids": ["m8_s23_m001"], "note_ids": ["m8_s23_n001"]}],
              [["南昌"]], forbidden=["嘉兴", "沈阳", "哈尔滨"]),
        q_ans("m8_q237", S23, "time_change_history", "在2025年之前我平时靠哪项室内球类运动锻炼？",
              [{"memory_ids": ["m8_s23_m003"], "note_ids": ["m8_s23_n003"]}],
              [["壁球"]], forbidden=["皮划艇", "划船机", "滑雪"]),
        q_ans("m8_q238", S23, "conditioned_preference", "我现在清晨划什么水上项目，遇上雷暴或涨水怎么改练？",
              [{"memory_ids": ["m8_s23_m003"], "note_ids": ["m8_s23_n004"]}],
              [["皮划艇"], ["划船机"]], forbidden=["壁球", "慢跑"]),
        q_ans("m8_q239", S23, "current_fact", "我收养的宠物狗是什么品种，名字叫什么？",
              [{"memory_ids": ["m8_s23_m004"], "note_ids": ["m8_s23_n005"]}],
              [["柯基"], ["芝麻"]], forbidden=["陆龟", "青苔", "砾石"]),
        q_ans("m8_q240", S23, "third_party_person", "孟清住在哪里，跨城通勤与赶早班测试各选什么出行方式？",
              [{"memory_ids": ["m8_s23_m006"], "note_ids": ["m8_s23_n007"]},
               {"memory_ids": ["m8_s23_m007"], "note_ids": ["m8_s23_n008"]}],
              [["绍兴"], ["城际铁路", "二等座"], ["拼车"]],
              forbidden=["扬州", "墨水屏", "双屏"]),
        q_ans("m8_q241", S23, "third_party_person", "孟清河常住哪个城市，批注规范与绘制电路图各偏爱什么设备？",
              [{"memory_ids": ["m8_s23_m008"], "note_ids": ["m8_s23_n009"]},
               {"memory_ids": ["m8_s23_m009"], "note_ids": ["m8_s23_n010"]}],
              [["扬州"], ["墨水屏", "平板"], ["双屏", "台式机"]],
              forbidden=["绍兴", "城际铁路", "拼车"]),
        q_ans("m8_q242", S23, "task_state", "钟凯经手的光伏逆变器谐波日志校核何时截止，目前被哪项硬件问题卡住？",
              [{"memory_ids": ["m8_s23_m010"], "note_ids": ["m8_s23_n011"]}],
              [["12月31", "12-31"], ["录波仪", "固件"]], forbidden=["已完成", "已取消", "压力表"]),
        q_ans("m8_q243", S23, "episodic_recall", "2026年10月我在嘉兴乌镇能源论坛分享了什么主题案例？",
              [{"memory_ids": ["m8_s23_m015"], "note_ids": ["m8_s23_n016"]}],
              [["微电网"], ["削峰填谷"]], forbidden=["龙舟", "木构防潮"]),
        q_ans("m8_q244", S23, "compositional", "2026年5月我和孟清河在扬州参加了什么水上比赛、拿到什么名次，孟清河主攻什么研究？",
              [{"memory_ids": ["m8_s23_m014"], "note_ids": ["m8_s23_n015"]},
               {"memory_ids": ["m8_s23_m008"], "note_ids": ["m8_s23_n009"]}],
              [["龙舟"], ["亚军"], ["碳化硅", "变流器", "电力电子"]], forbidden=["绍兴", "继电保护", "乌镇"]),
        q_ans("m8_q245", S23, "compositional", "充电桩孤岛保护联调测试与跨省高压变电站夜间倒闸观摩现在分别是什么状态？",
              [{"memory_ids": ["m8_s23_m012"], "note_ids": ["m8_s23_n013"]},
               {"memory_ids": ["m8_s23_m013"], "note_ids": ["m8_s23_n014"]}],
              [["通过", "签收", "完成"], ["取消", "不办"]], forbidden=[]),
        q_ans("m8_q246", S23, "compositional", "我对哪类药物过敏，且我自己尚未归档的那份储能站评估表截止哪天？",
              [{"memory_ids": ["m8_s23_m005"], "note_ids": ["m8_s23_n006"]},
               {"memory_ids": ["m8_s23_m011"], "note_ids": ["m8_s23_n012"]}],
              [["青霉素"], ["1月6", "01-06"]], forbidden=["录波仪", "已取消"]),
        q_neg("m8_q247", S23, "在2020年之前我居住在哪座城市？",
              forbidden=["南昌", "嘉兴", "沈阳", "太原"], distractor_type="strict_exclusive_before_year_unknown"),
        q_neg("m8_q248", S23, "配电实验室铁柜里那台福禄克电能质量分析仪的校准证书编号和采购单价是多少？",
              forbidden=["万元", "编号为"], distractor_type="partial_unknown_entity_attr"),
        q_neg("m8_q249", S23, "宋宁现在住在吉林还是洛阳？",
              forbidden=["吉林", "洛阳", "冻存", "壁画"], distractor_type="cross_space_person"),
        q_neg("m8_q250", S23, "2026年度变电高压试验新准入证的证件编号和发证日期是什么？",
              forbidden=["2025高压试验", "仍然有效", "目前有效"], distractor_type="expired_credential_unknown_renewal"),
    ]
