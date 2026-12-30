"""Transfer generalization person profile checks (m8_p31..m8_p38) across 3 isolated spaces."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof

S31, S32, S33 = "m8_sp_31", "m8_sp_32", "m8_sp_33"


def build_transfer_profiles() -> list[dict[str, Any]]:
    return [
        prof(
            "m8_p31", S31, "我",
            expected_mids=["m8_s31_m001", "m8_s31_m002", "m8_s31_m004", "m8_s31_m005", "m8_s31_m016", "m8_s31_m017"],
            forbidden_mids=["m8_s31_m003", "m8_s31_m006", "m8_s31_m007", "m8_s31_m008", "m8_s31_m009",
                            "m8_s31_m010", "m8_s31_m014", "m8_s31_m015", "m8_s31_m018", "m8_s32_m001", "m8_s33_m001"],
            req_facts=[["金华"], ["婺州麦田"], ["冷藏发酵", "醒发箱"], ["石磨"], ["和面机"], ["冷藏箱"]],
            forbidden_text=["5183", "浙G719", "衢州", "丽水", "临时展销证", "义乌", "湖州", "西宁", "三亚"],
        ),
        prof(
            "m8_p32", S31, "叶舟",
            expected_mids=["m8_s31_m006", "m8_s31_m007"],
            forbidden_mids=["m8_s31_m008", "m8_s31_m009", "m8_s31_m001", "m8_s32_m005", "m8_s32_m006"],
            req_facts=[["义乌"], ["蒸汽烤箱"]],
            forbidden_text=["湖州", "麦芽", "绵阳", "头灯", "手电"],
        ),
        prof(
            "m8_p33", S31, "叶舟航",
            expected_mids=["m8_s31_m008", "m8_s31_m009"],
            forbidden_mids=["m8_s31_m006", "m8_s31_m007", "m8_s31_m001"],
            req_facts=[["湖州"], ["阶梯式浸出"]],
            forbidden_text=["义乌", "法棍", "蒸汽烤箱"],
        ),
        prof(
            "m8_p34", S32, "叶舟",
            expected_mids=["m8_s32_m005", "m8_s32_m006"],
            forbidden_mids=["m8_s31_m006", "m8_s31_m007", "m8_s32_m001", "m8_s32_m007", "m8_s32_m009"],
            req_facts=[["绵阳"], ["双光源头灯", "头灯"]],
            forbidden_text=["义乌", "面包", "蒸汽烤箱", "宝鸡", "天水"],
        ),
        prof(
            "m8_p35", S32, "陆遥",
            expected_mids=["m8_s32_m007", "m8_s32_m008"],
            forbidden_mids=["m8_s32_m009", "m8_s32_m010", "m8_s32_m001"],
            req_facts=[["宝鸡"], ["聚四氟乙烯"]],
            forbidden_text=["天水", "搜救犬", "响片", "牛肉粒"],
        ),
        prof(
            "m8_p36", S32, "陆遥星",
            expected_mids=["m8_s32_m009", "m8_s32_m010"],
            forbidden_mids=["m8_s32_m007", "m8_s32_m008", "m8_s32_m001"],
            req_facts=[["天水"], ["响片", "牛肉粒"]],
            forbidden_text=["宝鸡", "温泉", "聚四氟乙烯", "芳纶"],
        ),
        prof(
            "m8_p37", S33, "我",
            expected_mids=["m8_s33_m001", "m8_s33_m002", "m8_s33_m003", "m8_s33_m004", "m8_s33_m005", "m8_s33_m016"],
            forbidden_mids=["m8_s33_m006", "m8_s33_m007", "m8_s33_m008", "m8_s33_m009", "m8_s33_m010",
                            "m8_s33_m012", "m8_s33_m015", "m8_s33_m017", "m8_s31_m001", "m8_s32_m001"],
            req_facts=[["三亚"], ["南海沉船保护中心"], ["单簧管"], ["靛青"], ["乳胶"], ["微距", "防潮柜"]],
            forbidden_text=["临时作业证", "北海", "汕头", "惠州", "金华", "西宁"],
        ),
        prof(
            "m8_p38", S31, "乔木",
            expected_mids=[],
            forbidden_mids=["m8_s33_m007", "m8_s33_m008", "m8_s31_m001", "m8_s31_m006", "m8_s31_m008"],
            req_facts=[],
            forbidden_text=["汕头", "防寒服", "金华", "义乌", "湖州"],
        ),
    ]
