"""Holdout unseen Chinese person profile checks (m8_p11..m8_p19) across 3 isolated spaces."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof

S11, S12, S13 = "m8_sp_11", "m8_sp_12", "m8_sp_13"


def build_holdout_profiles() -> list[dict[str, Any]]:
    return [
        prof(
            "m8_p11", S11, "我",
            expected_mids=["m8_s11_m001", "m8_s11_m002", "m8_s11_m003", "m8_s11_m004", "m8_s11_m005", "m8_s11_m006", "m8_s11_m019"],
            forbidden_mids=["m8_s11_m007", "m8_s11_m008", "m8_s11_m009", "m8_s11_m010", "m8_s11_m011",
                            "m8_s11_m015", "m8_s11_m016", "m8_s11_m017", "m8_s11_m018", "m8_s12_m001", "m8_s13_m001"],
            req_facts=[["宁波"], ["东港联运"], ["柠檬树"], ["A2F"], ["帆船"], ["省道"], ["甚高频电台", "右舷"]],
            forbidden_text=["7315", "BG5K9", "泉州", "东海游艇码头", "福州", "烟台", "昆明", "无锡"],
        ),
        prof(
            "m8_p12", S11, "韩江",
            expected_mids=["m8_s11_m007", "m8_s11_m008"],
            forbidden_mids=["m8_s11_m009", "m8_s11_m010", "m8_s11_m001", "m8_s12_m004", "m8_s12_m005"],
            req_facts=[["福州"], ["石斑鱼"]],
            forbidden_text=["烟台", "爵士", "珠海", "姜枣茶", "灯光"],
        ),
        prof(
            "m8_p13", S11, "韩江涛",
            expected_mids=["m8_s11_m009", "m8_s11_m010"],
            forbidden_mids=["m8_s11_m007", "m8_s11_m008", "m8_s11_m001"],
            req_facts=[["烟台"], ["爵士", "黑胶"]],
            forbidden_text=["福州", "石斑鱼", "虾蟹"],
        ),
        prof(
            "m8_p14", S12, "韩江",
            expected_mids=["m8_s12_m004", "m8_s12_m005"],
            forbidden_mids=["m8_s11_m007", "m8_s11_m008", "m8_s12_m001", "m8_s12_m006", "m8_s12_m008"],
            req_facts=[["珠海"], ["姜枣茶"]],
            forbidden_text=["福州", "报关", "石斑鱼", "桂林", "贵阳"],
        ),
        prof(
            "m8_p15", S12, "唐安",
            expected_mids=["m8_s12_m006", "m8_s12_m007"],
            forbidden_mids=["m8_s12_m008", "m8_s12_m009", "m8_s12_m001"],
            req_facts=[["桂林"], ["机械键盘", "草稿纸"]],
            forbidden_text=["贵阳", "混音", "音箱", "头戴"],
        ),
        prof(
            "m8_p16", S12, "唐安琪",
            expected_mids=["m8_s12_m008", "m8_s12_m009"],
            forbidden_mids=["m8_s12_m006", "m8_s12_m007", "m8_s12_m001"],
            req_facts=[["贵阳"], ["有源音箱", "近场"]],
            forbidden_text=["桂林", "编剧", "机械键盘", "自习室"],
        ),
        prof(
            "m8_p17", S13, "我",
            expected_mids=["m8_s13_m001", "m8_s13_m002", "m8_s13_m003", "m8_s13_m004", "m8_s13_m005", "m8_s13_m016"],
            forbidden_mids=["m8_s13_m006", "m8_s13_m007", "m8_s13_m008", "m8_s13_m009",
                            "m8_s13_m011", "m8_s13_m014", "m8_s13_m017", "m8_s11_m001", "m8_s12_m001"],
            req_facts=[["无锡"], ["江南桥隧院"], ["柴烧", "陶艺"], ["小青"], ["荞麦花粉"], ["防潮箱", "全站仪"]],
            forbidden_text=["特勤通行卡", "常州", "大理", "宁波", "昆明"],
        ),
        prof(
            "m8_p18", S13, "谢雨",
            expected_mids=["m8_s13_m006", "m8_s13_m007"],
            forbidden_mids=["m8_s13_m008", "m8_s13_m009", "m8_s13_m001"],
            req_facts=[["常州"], ["钢头靴"]],
            forbidden_text=["大理", "客栈", "赤道仪", "窄带滤镜"],
        ),
        prof(
            "m8_p19", S12, "谢雨辰",
            expected_mids=[],
            forbidden_mids=["m8_s13_m008", "m8_s13_m009", "m8_s12_m001", "m8_s12_m004", "m8_s12_m006"],
            req_facts=[],
            forbidden_text=["大理", "赤道仪", "昆明", "珠海", "桂林"],
        ),
    ]
