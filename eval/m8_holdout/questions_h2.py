"""Holdout unseen Chinese questions batch 2 (Space m8_sp_12, m8_q119..m8_q136)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import q_ans, q_neg

S12 = "m8_sp_12"


def build_questions_h2() -> list[dict[str, Any]]:
    return [
        q_ans("m8_q119", S12, "time_change_current", "我现在在哪家单位工作，负责什么？",
              [{"memory_ids": ["m8_s12_m002"], "note_ids": ["m8_s12_n003"]}],
              [["南风剧场"], ["演出制作"]], forbidden=["星桥话剧社", "舞台监督", "东港联运", "江南桥隧院"]),
        q_ans("m8_q120", S12, "time_change_history", "在2026年之前我在哪家单位供职，担任什么职务？",
              [{"memory_ids": ["m8_s12_m002"], "note_ids": ["m8_s12_n002"]}],
              [["星桥话剧社"], ["舞台监督"]], forbidden=["南风剧场", "海岳航运", "东港联运"]),
        q_ans("m8_q121", S12, "time_change_current", "我现在日常练什么运动，手腕拉伤恢复期怎么调整？",
              [{"memory_ids": ["m8_s12_m003"], "note_ids": ["m8_s12_n005"]}],
              [["抱石", "攀爬"], ["拉伸瑜伽", "瑜伽"]], forbidden=["越野骑行", "山地", "柴烧"]),
        q_ans("m8_q122", S12, "time_change_history", "在2025年之前我业余最热衷什么运动？",
              [{"memory_ids": ["m8_s12_m003"], "note_ids": ["m8_s12_n004"]}],
              [["山地越野骑行", "越野骑行", "骑行"]], forbidden=["抱石", "帆船", "胶片"]),
        q_ans("m8_q123", S12, "third_party_person", "韩江常住哪里，在剧场担任什么职务？",
              [{"memory_ids": ["m8_s12_m004"], "note_ids": ["m8_s12_n006"]}],
              [["珠海"], ["灯光", "舞美"]], forbidden=["福州", "报关", "烟台", "石斑鱼"]),
        q_ans("m8_q124", S12, "conditioned_preference", "韩江在排练期间喝什么饮品，忌讳什么？",
              [{"memory_ids": ["m8_s12_m005"], "note_ids": ["m8_s12_n007"]}],
              [["姜枣茶"], ["冰饮"]], forbidden=["石斑鱼", "虾蟹", "爵士"]),
        q_ans("m8_q125", S12, "third_party_person", "唐安住在哪个城市，定稿和初稿构思分别偏好什么写作方式？",
              [{"memory_ids": ["m8_s12_m006"], "note_ids": ["m8_s12_n008"]},
               {"memory_ids": ["m8_s12_m007"], "note_ids": ["m8_s12_n009"]}],
              [["桂林"], ["机械键盘", "草稿纸"], ["自习室", "手写"]],
              forbidden=["贵阳", "混音", "音箱", "头戴"]),
        q_ans("m8_q126", S12, "third_party_person", "唐安琪常住哪个城市，负责什么工作？",
              [{"memory_ids": ["m8_s12_m008"], "note_ids": ["m8_s12_n010"]}],
              [["贵阳"], ["混音", "母带"]], forbidden=["桂林", "编剧", "珠海"]),
        q_ans("m8_q127", S12, "conditioned_preference", "唐安琪混音监听偏好什么设备，夜间十一点后怎么切换？",
              [{"memory_ids": ["m8_s12_m009"], "note_ids": ["m8_s12_n011"]}],
              [["有源音箱", "近场"], ["封闭式", "监听头戴", "头戴"]],
              forbidden=["机械键盘", "草稿纸", "降噪耳塞"]),
        q_ans("m8_q128", S12, "task_state", "巡演场馆消防备案表什么时候截止签署，眼下卡在哪里？",
              [{"memory_ids": ["m8_s12_m010"], "note_ids": ["m8_s12_n012"]}],
              [["12月30", "12-30"], ["物业", "盖章"]], forbidden=["已完成", "已取消", "气象台"]),
        q_ans("m8_q129", S12, "task_state", "陆沉负责的主舞台调光硅箱校准和露天草坪演出帐篷采购目前各是什么状态？",
              [{"memory_ids": ["m8_s12_m011"], "note_ids": ["m8_s12_n013"]},
               {"memory_ids": ["m8_s12_m012"], "note_ids": ["m8_s12_n014"]}],
              [["完成", "验收"], ["放弃", "不买", "取消"]], forbidden=[]),
        q_ans("m8_q130", S12, "episodic_recall", "2026年7月我们在昆明滇池大剧院首演了哪部剧目，演出反响如何？",
              [{"memory_ids": ["m8_s12_m014"], "note_ids": ["m8_s12_n016"]}],
              [["灯塔守夜人"], ["三场", "座无虚席"]], forbidden=["潮汐", "绕标赛"]),
        q_ans("m8_q131", S12, "compositional", "唐安和唐安琪分别常住在哪个城市，各自从事什么职业？",
              [{"memory_ids": ["m8_s12_m006"], "note_ids": ["m8_s12_n008"]},
               {"memory_ids": ["m8_s12_m008"], "note_ids": ["m8_s12_n010"]}],
              [["桂林"], ["编剧"], ["贵阳"], ["混音"]], forbidden=["昆明", "珠海", "福州"]),
        q_ans("m8_q132", S12, "compositional", "我现在常住哪个城市，陆沉目前尚未完成的预告片剪辑任务截止何时且缺什么？",
              [{"memory_ids": ["m8_s12_m001"], "note_ids": ["m8_s12_n001"]},
               {"memory_ids": ["m8_s12_m013"], "note_ids": ["m8_s12_n015"]}],
              [["昆明"], ["1月11", "01-11"], ["配乐", "终混音轨", "音轨"]],
              forbidden=["宁波", "无锡", "已放弃"]),
        q_neg("m8_q133", S12, "后台道具间三号柜那把雅马哈民谣吉他的购入年份和序列号是多少？",
              forbidden=["2024", "2025", "2026"], distractor_type="missing_entity_attribute"),
        q_neg("m8_q134", S12, "剧场目前生效的早鸟票新折扣比例是多少折？",
              forbidden=["七折", "7折"], distractor_type="invalidated_card"),
        q_neg("m8_q135", S12, "谢雨辰平时拍摄深空星云用什么设备？",
              forbidden=["赤道仪", "窄带滤镜", "满月"], distractor_type="cross_space_person"),
        q_neg("m8_q136", S12, "编剧唐安大学本科就读的专业是什么？",
              forbidden=["中文系", "戏剧文学", "新闻"], distractor_type="unrecorded_person_attr"),
    ]
