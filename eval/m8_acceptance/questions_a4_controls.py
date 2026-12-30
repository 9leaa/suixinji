"""Twelve unrelated standalone controls across Spaces 81-83 (m8_q869..m8_q880, 9 ans + 3 neg)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg


def build_questions_a4_controls() -> list[dict[str, Any]]:
    return [
        # Space 81 controls (3 ans + 1 neg)
        q_ans("m8_q869", "m8_sp_81", "conditioned_preference", "做防烈日遮阳彩绘伞时，伞面我只涂什么清漆？",
              [{"memory_ids": ["m8_s81_m005"], "note_ids": ["m8_s81_n006"]}],
              [["亚麻仁清漆"]]),
        q_ans("m8_q870", "m8_sp_81", "task_state", "三十二根老竹伞骨蒸煮防蛀处理验收入库了吗？",
              [{"memory_ids": ["m8_s81_m007"], "note_ids": ["m8_s81_n008"]}],
              [["已完成", "验收入库", "完成"]]),
        q_ans("m8_q871", "m8_sp_81", "episodic_recall", "2025年十月上旬我去哪座城市短期出差五天踏勘滩涂沉积剖面？",
              [{"memory_ids": ["m8_s81_m008"], "note_ids": ["m8_s81_n009"]}],
              [["东方"]], forbidden=["琼海"]),
        q_neg("m8_q878", "m8_sp_81", "我早年进过毛竹但现已歇业的那家竹料行叫什么名字？",
              forbidden=["西港竹料行"], distractor_type="redacted_span"),
        # Space 82 controls (3 ans + 1 neg)
        q_ans("m8_q872", "m8_sp_82", "time_change_history", "2023年至2024年期间我调往哪座暗夜台做星点畸变校准？",
              [{"memory_ids": ["m8_s82_m004"], "note_ids": ["m8_s82_n004"]}],
              [["乌兰察布暗夜台", "乌兰察布"]], forbidden=["呼伦贝尔", "通辽"]),
        q_ans("m8_q873", "m8_sp_82", "conditioned_preference", "精抛高档眉纹老坑石时我只改用什么石料抛光？",
              [{"memory_ids": ["m8_s82_m005"], "note_ids": ["m8_s82_n006"]}],
              [["天然油石"]]),
        q_ans("m8_q874", "m8_sp_82", "episodic_recall", "2025年十月中旬我赴哪个城市短期出差六天测光污染底噪？",
              [{"memory_ids": ["m8_s82_m008"], "note_ids": ["m8_s82_n009"]}],
              [["巴彦淖尔"]], forbidden=["鄂尔多斯"]),
        q_neg("m8_q879", "m8_sp_82", "已报废核销的那台旧全天空相机机身编号是多少？",
              forbidden=["A-03"], distractor_type="forgotten_note"),
        # Space 83 controls (3 ans + 1 neg)
        q_ans("m8_q875", "m8_sp_83", "time_change_current", "现在我常驻的主力超声巡检风场定在哪里？",
              [{"memory_ids": ["m8_s83_m004"], "note_ids": ["m8_s83_n005"]}],
              [["日喀则东脊风场", "日喀则"]], forbidden=["玉树", "那曲"]),
        q_ans("m8_q876", "m8_sp_83", "conditioned_preference", "放印高反差雪山大画幅时我只换用哪种显影液？",
              [{"memory_ids": ["m8_s83_m005"], "note_ids": ["m8_s83_n006"]}],
              [["微粒显影液"]]),
        q_ans("m8_q877", "m8_sp_83", "task_state", "暗房恒温水浴槽温控漂移校准测试通过了吗？",
              [{"memory_ids": ["m8_s83_m007"], "note_ids": ["m8_s83_n008"]}],
              [["已完成", "测试通过", "通过", "完成"]]),
        q_neg("m8_q880", "m8_sp_83", "按目前仍在执行的常规排班，我每天风机夜巡固定采用哪种雷暴季临时方案？",
              forbidden=["双机红外复查"], distractor_type="expired_temporary_rule"),
    ]
