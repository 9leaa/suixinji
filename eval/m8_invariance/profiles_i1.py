"""Eight person profile checks across Spaces 71-73 (m8_p73..m8_p80)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof


def build_profiles_i1() -> list[dict[str, Any]]:
    return [
        prof("m8_p73", "m8_sp_71", "user",
             ["m8_s71_m001", "m8_s71_m002", "m8_s71_m003", "m8_s71_m004", "m8_s71_m005", "m8_s71_m018"],
             ["m8_s71_m006", "m8_s71_m007", "m8_s71_m008", "m8_s71_m009", "m8_s71_m019"],
             req_facts=[["宣城"], ["池州古建木作研究所"], ["六安"], ["硬铅细笔"], ["铜制游标卡尺"]],
             forbidden_text=["黑色遮阳网", "北街锯木厂", "雷钧川"]),
        prof("m8_p74", "m8_sp_71", "雷钧",
             ["m8_s71_m009", "m8_s71_m010"],
             ["m8_s71_m011", "m8_s71_m012", "m8_s71_m001"],
             req_facts=[["铜陵"], ["清代抬梁大木放样"]],
             forbidden_text=["池州古建顾问", "马鞍山", "淡水珠蚌"]),
        prof("m8_p75", "m8_sp_71", "姜禾",
             ["m8_s71_m013", "m8_s71_m014"],
             ["m8_s71_m015", "m8_s71_m001", "m8_s71_m009"],
             req_facts=[["安庆"], ["铜陵水产技术站"], ["水质化验"]],
             forbidden_text=["禾姐", "六安", "池州古建木作研究所"]),
        prof("m8_p76", "m8_sp_72", "user",
             ["m8_s72_m001", "m8_s72_m002", "m8_s72_m003", "m8_s72_m004", "m8_s72_m005", "m8_s72_m017"],
             ["m8_s72_m006", "m8_s72_m007", "m8_s72_m008", "m8_s72_m009", "m8_s72_m015", "m8_s72_m016", "m8_s72_m018"],
             req_facts=[["汕尾"], ["揭阳海缆运维中心"], ["潮州"], ["青檀皮浆"], ["棕毛软刷"]],
             forbidden_text=["潮州工艺馆", "T-06", "东岸旧竹料行", "应急柴油发电机"]),
        prof("m8_p77", "m8_sp_72", "丁瑶",
             ["m8_s72_m013"],
             ["m8_s72_m014", "m8_s72_m009", "m8_s72_m010", "m8_s72_m001"],
             req_facts=[["河源"], ["纸浆发酵监控"]],
             forbidden_text=["揭阳", "阳江"]),
        prof("m8_p78", "m8_sp_73", "user",
             ["m8_s73_m001", "m8_s73_m002", "m8_s73_m003", "m8_s73_m004", "m8_s73_m005", "m8_s73_m018"],
             ["m8_s73_m006", "m8_s73_m007", "m8_s73_m008", "m8_s73_m009", "m8_s73_m017", "m8_s73_m019"],
             req_facts=[["酒泉"], ["嘉峪关索道机电检验所"], ["金昌"], ["金刚石抛光液"], ["环氧光学树脂胶"]],
             forbidden_text=["F-19", "早班双检", "老西关金刚砂铺"]),
        prof("m8_p79", "m8_sp_73", "夏岚",
             ["m8_s73_m013"],
             ["m8_s73_m014", "m8_s73_m009", "m8_s73_m012", "m8_s73_m001"],
             req_facts=[["白银"]],
             forbidden_text=["金昌", "武威"]),
        prof("m8_p80", "m8_sp_73", "雷钧",
             [],
             ["m8_s71_m009", "m8_s71_m010", "m8_s73_m001", "m8_s73_m009"],
             req_facts=[],
             forbidden_text=["铜陵", "清代抬梁大木放样", "酒泉"]),
    ]
