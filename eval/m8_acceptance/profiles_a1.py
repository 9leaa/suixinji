"""Six person profile checks across Spaces 81-83 (m8_p93..m8_p98)."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof


def build_profiles_a1() -> list[dict[str, Any]]:
    return [
        prof("m8_p93", "m8_sp_81", "user",
             ["m8_s81_m001", "m8_s81_m002", "m8_s81_m003", "m8_s81_m004", "m8_s81_m005", "m8_s81_m018"],
             ["m8_s81_m006", "m8_s81_m007", "m8_s81_m008", "m8_s81_m009", "m8_s81_m019"],
             req_facts=[["儋州"], ["文昌红树林生态站"], ["琼海"], ["熟桐油"], ["柿子漆"]],
             forbidden_text=["防盐雾罩", "西港竹料行", "段昭明"]),
        prof("m8_p94", "m8_sp_81", "倪清",
             ["m8_s81_m013", "m8_s81_m014"],
             ["m8_s81_m015", "m8_s81_m001", "m8_s81_m009"],
             req_facts=[["东方"], ["万宁竹艺合作社"], ["伞骨削坯"]],
             forbidden_text=["清姐", "琼海", "文昌红树林生态站"]),
        prof("m8_p95", "m8_sp_82", "user",
             ["m8_s82_m001", "m8_s82_m002", "m8_s82_m003", "m8_s82_m004", "m8_s82_m005", "m8_s82_m017"],
             ["m8_s82_m006", "m8_s82_m007", "m8_s82_m008", "m8_s82_m015", "m8_s82_m016", "m8_s82_m018"],
             req_facts=[["通辽"], ["乌海光学极光观测所"], ["鄂尔多斯"], ["细青石磨棒"], ["高碳钢平口凿"]],
             forbidden_text=["鄂尔多斯文化馆", "A-03", "老西郊砚石矿场", "防尘布套"]),
        prof("m8_p96", "m8_sp_82", "柳依",
             ["m8_s82_m011"],
             ["m8_s82_m012", "m8_s82_m009", "m8_s82_m010", "m8_s82_m001"],
             req_facts=[["巴彦淖尔"], ["极光滤光片校色"]],
             forbidden_text=["乌兰察布", "呼伦贝尔"]),
        prof("m8_p97", "m8_sp_83", "钱舒",
             ["m8_s83_m013"],
             ["m8_s83_m014", "m8_s83_m001", "m8_s83_m009"],
             req_facts=[["山南"]],
             forbidden_text=["玉树", "那曲"]),
        prof("m8_p98", "m8_sp_83", "段昭",
             [],
             ["m8_s81_m009", "m8_s81_m010", "m8_s83_m001", "m8_s83_m009"],
             req_facts=[],
             forbidden_text=["万宁", "涡度相关仪巡校", "日喀则"]),
    ]
