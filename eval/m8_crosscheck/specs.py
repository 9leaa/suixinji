"""Six profile checks (m8_p53..m8_p58) and 18 single-change pair specs (cc_p01..cc_p18)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof

PAIR_TYPES = frozenset({"change_person", "change_relationship", "change_time", "change_object"})


def build_profiles() -> list[dict[str, Any]]:
    return [
        prof("m8_p53", "m8_sp_91", "user",
             ["m8_s91_m001", "m8_s91_m002", "m8_s91_m003", "m8_s91_m004", "m8_s91_m005", "m8_s91_m018"],
             ["m8_s91_m006", "m8_s91_m007", "m8_s91_m008", "m8_s91_m009", "m8_s91_m019"],
             req_facts=[["驻马店"], ["周口地磁观测中心"], ["商丘"], ["榆皮粘粉"], ["柏木炭粉"]],
             forbidden_text=["双层遮雨棚", "南关旧药材行", "瞿安平"]),
        prof("m8_p54", "m8_sp_91", "戚敏",
             ["m8_s91_m013", "m8_s91_m014"],
             ["m8_s91_m015", "m8_s91_m001", "m8_s91_m009"],
             req_facts=[["漯河"], ["平顶山天然香料社"], ["原香分级"]],
             forbidden_text=["敏姐", "商丘", "周口地磁观测中心"]),
        prof("m8_p55", "m8_sp_92", "user",
             ["m8_s92_m001", "m8_s92_m002", "m8_s92_m003", "m8_s92_m004", "m8_s92_m005", "m8_s92_m017"],
             ["m8_s92_m006", "m8_s92_m007", "m8_s92_m008", "m8_s92_m015", "m8_s92_m016"],
             req_facts=[["安康"], ["商洛高山茶业气象站"], ["铜川"], ["上蜡亚麻线"], ["手掌皮顶针"]],
             forbidden_text=["铜川非遗馆", "V-08", "东门帆布旧货店"]),
        prof("m8_p56", "m8_sp_92", "季晴",
             ["m8_s92_m011"],
             ["m8_s92_m012", "m8_s92_m001", "m8_s92_m009"],
             req_facts=[["渭南"]],
             forbidden_text=["固原", "延安"]),
        prof("m8_p57", "m8_sp_92", "伍浩",
             ["m8_s92_m013"],
             ["m8_s92_m014", "m8_s92_m009", "m8_s92_m010"],
             req_facts=[["铜川"], ["茶园霜冻预警值班"]],
             forbidden_text=["渭南", "延安"]),
        prof("m8_p58", "m8_sp_92", "瞿安",
             [],
             ["m8_s91_m009", "m8_s91_m010", "m8_s92_m001", "m8_s92_m009"],
             req_facts=[],
             forbidden_text=["平顶山", "深井磁通门标定", "安康"]),
    ]


def build_pair_specs() -> list[dict[str, Any]]:
    raw = [
        ("cc_p01", "m8_sp_91", "change_relationship", "m8_q901", "m8_q902"),
        ("cc_p02", "m8_sp_91", "change_relationship", "m8_q903", "m8_q904"),
        ("cc_p03", "m8_sp_91", "change_object", "m8_q905", "m8_q906"),
        ("cc_p04", "m8_sp_91", "change_person", "m8_q907", "m8_q908"),
        ("cc_p05", "m8_sp_91", "change_person", "m8_q909", "m8_q910"),
        ("cc_p06", "m8_sp_91", "change_time", "m8_q911", "m8_q912"),
        ("cc_p07", "m8_sp_91", "change_time", "m8_q913", "m8_q914"),
        ("cc_p08", "m8_sp_91", "change_object", "m8_q915", "m8_q916"),
        ("cc_p09", "m8_sp_91", "change_person", "m8_q917", "m8_q918"),
        ("cc_p10", "m8_sp_92", "change_relationship", "m8_q925", "m8_q926"),
        ("cc_p11", "m8_sp_92", "change_relationship", "m8_q927", "m8_q928"),
        ("cc_p12", "m8_sp_92", "change_object", "m8_q929", "m8_q930"),
        ("cc_p13", "m8_sp_92", "change_object", "m8_q931", "m8_q932"),
        ("cc_p14", "m8_sp_92", "change_person", "m8_q933", "m8_q934"),
        ("cc_p15", "m8_sp_92", "change_person", "m8_q935", "m8_q936"),
        ("cc_p16", "m8_sp_92", "change_time", "m8_q937", "m8_q938"),
        ("cc_p17", "m8_sp_92", "change_time", "m8_q939", "m8_q940"),
        ("cc_p18", "m8_sp_92", "change_object", "m8_q941", "m8_q942"),
    ]
    return [
        {"pair_id": pid, "space_id": sid, "pair_type": ptype, "a_qid": a, "b_qid": b}
        for pid, sid, ptype, a, b in raw
    ]
