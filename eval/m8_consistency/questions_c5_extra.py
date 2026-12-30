"""Consistency paired questions batch 5 (m8_q489..m8_q496, 4 cross-space compositional/control pairs)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S41, S42, S43, S44 = "m8_sp_41", "m8_sp_42", "m8_sp_43", "m8_sp_44"


def build_questions_c5() -> list[dict[str, Any]]:
    return [
        # P45 known_vs_unknown_granularity (S41 compositional knowns vs expired cleanroom pass renewal)
        q_ans("m8_q489", S41, "compositional", "我对哪种焊剂烟气过敏、焊接时需什么防护，且我目前在哪家光学实验室工作？",
              [{"memory_ids": ["m8_s41_m005"], "note_ids": ["m8_s41_n008"]},
               {"memory_ids": ["m8_s41_m002"], "note_ids": ["m8_s41_n005"]}],
              [["松香"], ["活性炭面罩", "强排风"], ["润州精密光学", "润州"]],
              forbidden=["江海光学", "猕猴桃"]),
        q_neg("m8_q490", S41, "2026年度百级洁净间新进出证的卡号和签发日期是什么？",
              forbidden=["2025百级洁净间临时证", "仍然有效", "目前有效"], distractor_type="expired_credential_unknown_renewal"),
        # P46 known_vs_unknown_granularity (S42 compositional lookalikes vs uncertain Zhaoqing budget/date)
        q_ans("m8_q491", S42, "compositional", "许墨和许墨白分别住在哪里，各自专攻什么方向？",
              [{"memory_ids": ["m8_s42_m007"], "note_ids": ["m8_s42_n010"]},
               {"memory_ids": ["m8_s42_m009"], "note_ids": ["m8_s42_n012"]}],
              [["清远"], ["轮轨波磨", "振动"], ["梅州"], ["梨木", "版画"]],
              forbidden=["乐山", "竹编", "东莞"]),
        q_neg("m8_q492", S42, "明年秋天肇庆新线声环境踏勘已获批的经费金额和出发日期是多少？",
              forbidden=["已经获批", "已立项"], distractor_type="uncertain_plan_finer_unknown"),
        # P47 mixed_clause_compositional_vs_atomic (S43 compositional episode+pet vs mixed-status 2-task)
        q_ans("m8_q493", S43, "compositional", "2026年8月我去恩施抢修了什么，且我家里养的小刺猬叫什么名字？",
              [{"memory_ids": ["m8_s43_m006"], "note_ids": ["m8_s43_n008"]},
               {"memory_ids": ["m8_s43_m004"], "note_ids": ["m8_s43_n006"]}],
              [["馈线"], ["栗壳"]], forbidden=["粟米", "仓鼠", "声屏障"]),
        q_ans("m8_q494", S43, "compositional", "柴油备用发电机带载试车与高山探空气球夜间比对这两项任务各自是什么状态？",
              [{"memory_ids": ["m8_s43_m015"], "note_ids": ["m8_s43_n017"]},
               {"memory_ids": ["m8_s43_m016"], "note_ids": ["m8_s43_n018"]}],
              [["通过", "验收", "完成"], ["取消", "不办"]], forbidden=[]),
        # P48 known_vs_unknown_granularity (S44 compositional facts vs invalidated nutrient pricing)
        q_ans("m8_q495", S44, "compositional", "我家里北窗台种了几盆什么植物，我自己持有哪一级别的农艺师证书？",
              [{"memory_ids": ["m8_s44_m005"], "note_ids": ["m8_s44_n008"]},
               {"memory_ids": ["m8_s44_m006"], "note_ids": ["m8_s44_n009"]}],
              [["多肉玉露", "玉露"], ["二级农艺师", "二级"]], forbidden=["粟米", "栗壳"]),
        q_neg("m8_q496", S44, "试验站目前执行的新版通用水培母液对外报价是每升多少钱？",
              forbidden=["十八", "18"], distractor_type="invalidated_card"),
    ]
