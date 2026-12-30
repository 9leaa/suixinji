"""Final holdout unseen Chinese person profile checks (m8_p21..m8_p28) across 3 spaces."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof

S21, S22, S23 = "m8_sp_21", "m8_sp_22", "m8_sp_23"


def build_final_profiles() -> list[dict[str, Any]]:
    return [
        prof(
            "m8_p21", S21, "我",
            expected_mids=["m8_s21_m001", "m8_s21_m002", "m8_s21_m003", "m8_s21_m004", "m8_s21_m005", "m8_s21_m017"],
            forbidden_mids=["m8_s21_m006", "m8_s21_m007", "m8_s21_m008", "m8_s21_m009", "m8_s21_m010",
                            "m8_s21_m014", "m8_s21_m015", "m8_s21_m016", "m8_s21_m018", "m8_s22_m001", "m8_s23_m001"],
            req_facts=[["长春"], ["北林种质库"], ["青苔"], ["长白山"], ["手账"], ["西门车棚"]],
            forbidden_text=["9642", "黑A804", "延吉", "秋季临时科考证", "吉林市", "呼和浩特", "太原", "嘉兴"],
        ),
        prof(
            "m8_p22", S21, "宋宁",
            expected_mids=["m8_s21_m006", "m8_s21_m007"],
            forbidden_mids=["m8_s21_m008", "m8_s21_m009", "m8_s21_m001", "m8_s22_m004", "m8_s22_m005"],
            req_facts=[["吉林"], ["羊毛抓绒"]],
            forbidden_text=["呼和浩特", "奶茶", "洛阳", "打坐", "咖啡因"],
        ),
        prof(
            "m8_p23", S21, "宋宁远",
            expected_mids=["m8_s21_m008", "m8_s21_m009"],
            forbidden_mids=["m8_s21_m006", "m8_s21_m007", "m8_s21_m001"],
            req_facts=[["呼和浩特"], ["蒙古奶茶"]],
            forbidden_text=["吉林", "抓绒", "化纤"],
        ),
        prof(
            "m8_p24", S22, "宋宁",
            expected_mids=["m8_s22_m004", "m8_s22_m005"],
            forbidden_mids=["m8_s21_m006", "m8_s21_m007", "m8_s22_m001", "m8_s22_m006", "m8_s22_m008"],
            req_facts=[["洛阳"], ["打坐"]],
            forbidden_text=["吉林", "冻存", "呼和浩特", "大同", "石家庄"],
        ),
        prof(
            "m8_p25", S22, "程风",
            expected_mids=["m8_s22_m006", "m8_s22_m007"],
            forbidden_mids=["m8_s22_m008", "m8_s22_m009", "m8_s22_m001"],
            req_facts=[["大同"], ["松烟墨", "宣纸"]],
            forbidden_text=["石家庄", "低紫外", "勒克斯"],
        ),
        prof(
            "m8_p26", S22, "程风云",
            expected_mids=["m8_s22_m008", "m8_s22_m009"],
            forbidden_mids=["m8_s22_m006", "m8_s22_m007", "m8_s22_m001"],
            req_facts=[["石家庄"], ["低紫外", "暖白光"]],
            forbidden_text=["大同", "宣纸", "松烟墨", "光学扫描"],
        ),
        prof(
            "m8_p27", S23, "我",
            expected_mids=["m8_s23_m001", "m8_s23_m002", "m8_s23_m003", "m8_s23_m004", "m8_s23_m005", "m8_s23_m016"],
            forbidden_mids=["m8_s23_m006", "m8_s23_m007", "m8_s23_m008", "m8_s23_m009",
                            "m8_s23_m011", "m8_s23_m014", "m8_s23_m017", "m8_s21_m001", "m8_s22_m001"],
            req_facts=[["嘉兴"], ["浙北微电网"], ["皮划艇"], ["芝麻"], ["青霉素"], ["铁柜", "分析仪"]],
            forbidden_text=["高压试验临时准入证", "绍兴", "扬州", "长春", "太原"],
        ),
        prof(
            "m8_p28", S21, "孟清",
            expected_mids=[],
            forbidden_mids=["m8_s23_m006", "m8_s23_m007", "m8_s21_m001", "m8_s21_m006", "m8_s21_m008"],
            req_facts=[],
            forbidden_text=["绍兴", "城际铁路", "长春", "吉林", "呼和浩特"],
        ),
    ]
