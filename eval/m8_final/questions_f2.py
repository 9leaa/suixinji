"""Final holdout unseen concise Chinese questions batch 2 (Space m8_sp_22, m8_q218..m8_q234)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S22 = "m8_sp_22"


def build_questions_f2() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q218", S22, "time_change_current", "我现在供职哪家古建机构，担任什么职位？",
              [{"memory_ids": ["m8_s22_m002"], "note_ids": ["m8_s22_n003"]}],
              [["晋韵古建院"], ["木构修缮师", "木构"]], forbidden=["古建营造社", "测绘助理", "北林种质库"]),
        q_ans("m8_q219", S22, "time_change_history", "在2025年之前我在哪家单位工作，担任什么岗位？",
              [{"memory_ids": ["m8_s22_m002"], "note_ids": ["m8_s22_n002"]}],
              [["古建营造社"], ["测绘助理"]], forbidden=["晋韵古建院", "松花农研所"]),
        q_ans("m8_q220", S22, "time_change_history", "在2024年之前我业余痴迷哪项手工活？",
              [{"memory_ids": ["m8_s22_m003"], "note_ids": ["m8_s22_n004"]}],
              [["皮具", "手工皮具"]], forbidden=["钟表", "评书", "壁球"]),
        q_ans("m8_q221", S22, "conditioned_preference", "我现在业余钻研什么修复爱好，眼睛干涩累了会怎么调整？",
              [{"memory_ids": ["m8_s22_m003"], "note_ids": ["m8_s22_n005"]}],
              [["钟表修复", "古董钟表", "钟表"], ["评书", "历史评书"]], forbidden=["皮具", "抓绒"]),
        q_ans("m8_q222", S22, "third_party_person", "宋宁常住哪座城，做什么修复工作，午休和饮品上有什么讲究？",
              [{"memory_ids": ["m8_s22_m004"], "note_ids": ["m8_s22_n006"]},
               {"memory_ids": ["m8_s22_m005"], "note_ids": ["m8_s22_n007"]}],
              [["洛阳"], ["壁画", "颜料"], ["打坐"], ["咖啡因"]],
              forbidden=["吉林", "冻存", "呼和浩特", "羊毛抓绒", "奶茶"]),
        q_ans("m8_q223", S22, "conditioned_preference", "程风做现场碑刻拓片爱用什么耗材，刮大风时怎么变通？",
              [{"memory_ids": ["m8_s22_m007"], "note_ids": ["m8_s22_n009"]}],
              [["宣纸", "松烟墨"], ["三维光学扫描", "光学扫描"]], forbidden=["低紫外", "勒克斯"]),
        q_ans("m8_q224", S22, "third_party_person", "程风云常驻哪座城市，给展柜布光和书画特展分别执行什么标准？",
              [{"memory_ids": ["m8_s22_m008"], "note_ids": ["m8_s22_n010"]},
               {"memory_ids": ["m8_s22_m009"], "note_ids": ["m8_s22_n011"]}],
              [["石家庄"], ["低紫外", "暖白光"], ["五十勒克斯", "50勒克斯", "五十"]],
              forbidden=["大同", "松烟墨", "宣纸"]),
        q_ans("m8_q225", S22, "task_state", "悬空寺东廊斗拱测绘复核报告须在何时交卷，眼下被什么堵住？",
              [{"memory_ids": ["m8_s22_m010"], "note_ids": ["m8_s22_n012"]}],
              [["12月30", "12-30"], ["点云", "误差表", "未签字"]], forbidden=["已完成", "已取消", "压力表"]),
        q_ans("m8_q226", S22, "task_state", "邱衡名下的展厅恒湿机过滤棉芯更换与户外彩绘遮雨棚采购各自是什么结果？",
              [{"memory_ids": ["m8_s22_m011"], "note_ids": ["m8_s22_n013"]},
               {"memory_ids": ["m8_s22_m012"], "note_ids": ["m8_s22_n014"]}],
              [["换完", "验收", "完成"], ["放弃", "不买", "取消"]], forbidden=[]),
        q_ans("m8_q227", S22, "episodic_recall", "2026年6月我在大同云冈石窟研究院参加了什么会议，作了哪类汇报？",
              [{"memory_ids": ["m8_s22_m014"], "note_ids": ["m8_s22_n016"]}],
              [["彩绘风化", "研讨会"], ["木构防潮"]], forbidden=["红松球果", "能源论坛"]),
        q_ans("m8_q228", S22, "compositional", "程风和程风云分别常住哪座城市，各自负责什么方向？",
              [{"memory_ids": ["m8_s22_m006"], "note_ids": ["m8_s22_n008"]},
               {"memory_ids": ["m8_s22_m008"], "note_ids": ["m8_s22_n010"]}],
              [["大同"], ["石刻", "砂岩"], ["石家庄"], ["展柜", "灯光"]],
              forbidden=["太原", "洛阳", "吉林"]),
        q_ans("m8_q229", S22, "compositional", "我目前定居哪座城市，邱衡手上尚未清点完的榫卯教具库存截止何时且卡在何处？",
              [{"memory_ids": ["m8_s22_m001"], "note_ids": ["m8_s22_n001"]},
               {"memory_ids": ["m8_s22_m013"], "note_ids": ["m8_s22_n015"]}],
              [["太原"], ["1月8", "01-08"], ["燕尾榫", "木工坊"]], forbidden=["长春", "嘉兴", "已放弃"]),
        q_ans("m8_q230", S22, "compositional", "我和宋宁现在分别居住在哪个城市？",
              [{"memory_ids": ["m8_s22_m001"], "note_ids": ["m8_s22_n001"]},
               {"memory_ids": ["m8_s22_m004"], "note_ids": ["m8_s22_n006"]}],
              [["太原"], ["洛阳"]], forbidden=["吉林", "长春", "大同"]),
        q_neg("m8_q231", S22, "工作台左侧玻璃柜里那台瑞士老式摆钟机芯的出厂年份和估值是多少？",
              forbidden=["1920", "1950", "万元"], distractor_type="partial_unknown_entity_attr"),
        q_neg("m8_q232", S22, "院里目前执行的新版古建测绘收费标准是每平米多少钱？",
              forbidden=["八十", "80"], distractor_type="invalidated_card"),
        q_neg("m8_q233", S22, "孟清河画电路原理图通常使用什么电脑配置？",
              forbidden=["双屏", "台式机", "墨水屏"], distractor_type="cross_space_person"),
        q_neg("m8_q234", S22, "石刻保护师程风在大同平城区具体居住在哪个小区？",
              forbidden=["迎泽区", "涧西区", "长安区"], distractor_type="partial_unknown_person_attr"),
    ]
