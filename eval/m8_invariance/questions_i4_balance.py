"""Unrelated standalone balance questions across Spaces 71-73 (m8_q785..m8_q800, 12 ans + 4 neg)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg


def build_questions_i4_balance() -> list[dict[str, Any]]:
    return [
        # Space 71 standalone balance (5 ans + 2 neg)
        q_ans("m8_q785", "m8_sp_71", "current_fact", "测绘老木构我习惯随身带什么量具？",
              [{"memory_ids": ["m8_s71_m018"], "note_ids": ["m8_s71_n017"]}],
              [["铜制游标卡尺", "游标卡尺"]], forbidden=["北街锯木厂"]),
        q_ans("m8_q786", "m8_sp_71", "conditioned_preference", "拓绘潮湿老梁柱时我只改用哪种笔？",
              [{"memory_ids": ["m8_s71_m005"], "note_ids": ["m8_s71_n006"]}],
              [["防水碳素笔"]]),
        q_ans("m8_q787", "m8_sp_71", "task_state", "合并北殿斗拱点云的配准脚本待办目前被什么缺口拦住了？",
              [{"memory_ids": ["m8_s71_m006"], "note_ids": ["m8_s71_n007"]}],
              [["缺标靶球坐标校准表", "标靶球坐标校准表"]]),
        q_ans("m8_q788", "m8_sp_71", "task_state", "冬季育珠塘溶氧仪探头零点漂移复校录库通过了吗？",
              [{"memory_ids": ["m8_s71_m007"], "note_ids": ["m8_s71_n008"]}],
              [["已完成", "录库通过", "通过", "完成"]]),
        q_ans("m8_q789", "m8_sp_71", "episodic_recall", "2025年十月中旬我去哪个城市出差六天复核老牌坊尺寸？",
              [{"memory_ids": ["m8_s71_m008"], "note_ids": ["m8_s71_n009"]}],
              [["安庆"]], forbidden=["六安"]),
        q_neg("m8_q797", "m8_sp_71", "我早年进过木料但现已停业的那家锯木厂叫什么？",
              forbidden=["北街锯木厂"], distractor_type="redacted_span"),
        q_neg("m8_q798", "m8_sp_71", "按照目前仍生效的日常管护做法，育珠塘上固定挂着哪种高温季临时遮阳设施？",
              forbidden=["黑色遮阳网"], distractor_type="expired_temporary_rule"),
        # Space 72 standalone balance (4 ans + 1 neg)
        q_ans("m8_q790", "m8_sp_72", "time_change_history", "2023年至2024年期间我轮岗去了哪个山谷竹林收购老竹丝？",
              [{"memory_ids": ["m8_s72_m004"], "note_ids": ["m8_s72_n004"]}],
              [["河源山谷竹林", "河源"]], forbidden=["茂名", "汕尾"]),
        q_ans("m8_q791", "m8_sp_72", "task_state", "用光时域反射仪导出东线登陆海缆衰减曲线的待办眼下缺什么接头？",
              [{"memory_ids": ["m8_s72_m006"], "note_ids": ["m8_s72_n007"]}],
              [["缺单模尾纤转接头", "单模尾纤转接头"]]),
        q_ans("m8_q792", "m8_sp_72", "task_state", "三套手工细竹帘编丝张力复检验收归档完成了吗？",
              [{"memory_ids": ["m8_s72_m007"], "note_ids": ["m8_s72_n008"]}],
              [["已完成", "验收归档", "完成"]]),
        q_ans("m8_q793", "m8_sp_72", "episodic_recall", "2025年十月下旬我赴哪座城短期出差一周排查锚害警示浮标？",
              [{"memory_ids": ["m8_s72_m008"], "note_ids": ["m8_s72_n009"]}],
              [["阳江"]], forbidden=["潮州"]),
        q_neg("m8_q799", "m8_sp_72", "已退役拆解的那艘旧巡逻艇编号是多少？",
              forbidden=["T-06"], distractor_type="forgotten_note"),
        # Space 73 standalone balance (3 ans + 1 neg)
        q_ans("m8_q794", "m8_sp_73", "time_change_current", "现在我常驻的主力索道检验站定在什么位置？",
              [{"memory_ids": ["m8_s73_m004"], "note_ids": ["m8_s73_n005"]}],
              [["酒泉北麓索道站", "酒泉"]], forbidden=["白银", "武威"]),
        q_ans("m8_q795", "m8_sp_73", "conditioned_preference", "精抛脆弱碳质球粒薄片时我只换用哪种抛光液？",
              [{"memory_ids": ["m8_s73_m005"], "note_ids": ["m8_s73_n006"]}],
              [["氧化铝悬浮液"]]),
        q_ans("m8_q796", "m8_sp_73", "task_state", "偏光显微镜目镜测微尺标定数据校验归档了吗？",
              [{"memory_ids": ["m8_s73_m007"], "note_ids": ["m8_s73_n008"]}],
              [["已完成", "校验归档", "完成"]]),
        q_neg("m8_q800", "m8_sp_73", "我在酒泉目前所住小区的具体街道和门牌号是多少？",
              forbidden=[], distractor_type="fine_grained_unknown"),
    ]
