"""M8 unseen Chinese person profile checks (m8_p01..m8_p08) across 3 isolated spaces."""

from __future__ import annotations

from typing import Any

from eval.m8_system.fixtures_helpers import prof

S1, S2, S3 = "m8_sp_01", "m8_sp_02", "m8_sp_03"


def build_profile_checks() -> list[dict[str, Any]]:
    return [
        # Self in S1: must include current active semantic+preference; MUST exclude uncertain(m016), forgotten(m017), expired(m018), tasks/episodes, third parties, other spaces
        prof(
            "m8_p01", S1, "我",
            expected_mids=["m8_s01_m001", "m8_s01_m002", "m8_s01_m003", "m8_s01_m004", "m8_s01_m005", "m8_s01_m006"],
            forbidden_mids=["m8_s01_m007", "m8_s01_m008", "m8_s01_m009", "m8_s01_m010", "m8_s01_m011",
                            "m8_s01_m015", "m8_s01_m016", "m8_s01_m017", "m8_s01_m018", "m8_s02_m001", "m8_s03_m001"],
            req_facts=[["南京"], ["青禾数科"], ["核桃"], ["芒果"], ["豆浆"], ["露营", "溪边营地"]],
            forbidden_text=["4829", "乐动城南店", "成都出差", "林晓", "青岛", "长沙"],
        ),
        # Third party 林晓 in S1: must NOT leak lookalike 林晓峰 (m009/m010) or S2 林晓 (m8_s02_m005/m006)
        prof(
            "m8_p02", S1, "林晓",
            expected_mids=["m8_s01_m007", "m8_s01_m008"],
            forbidden_mids=["m8_s01_m009", "m8_s01_m010", "m8_s01_m001", "m8_s02_m005", "m8_s02_m006"],
            req_facts=[["杭州"], ["陈醋"]],
            forbidden_text=["武汉", "大红袍", "重庆", "眼科医生", "IMAX"],
        ),
        # Lookalike third party 林晓峰 in S1: must NOT leak 林晓
        prof(
            "m8_p03", S1, "林晓峰",
            expected_mids=["m8_s01_m009", "m8_s01_m010"],
            forbidden_mids=["m8_s01_m007", "m8_s01_m008", "m8_s01_m001"],
            req_facts=[["武汉"], ["大红袍", "乌龙茶"]],
            forbidden_text=["杭州", "陈醋", "香菜"],
        ),
        # Cross-space mirror 林晓 in S2: must return 重庆/IMAX, zero S1 leak
        prof(
            "m8_p04", S2, "林晓",
            expected_mids=["m8_s02_m005", "m8_s02_m006"],
            forbidden_mids=["m8_s01_m007", "m8_s01_m008", "m8_s02_m001", "m8_s02_m007", "m8_s02_m009"],
            req_facts=[["重庆"], ["IMAX", "杜比"]],
            forbidden_text=["杭州", "工业设计师", "陈醋", "济南", "大连"],
        ),
        # Lookalike third party 陈浩 in S2: must NOT leak 陈浩宇
        prof(
            "m8_p05", S2, "陈浩",
            expected_mids=["m8_s02_m007", "m8_s02_m008"],
            forbidden_mids=["m8_s02_m009", "m8_s02_m010", "m8_s02_m001"],
            req_facts=[["济南"], ["泳池"]],
            forbidden_text=["大连", "生物统计", "深色主题", "白底黑字"],
        ),
        # Lookalike third party 陈浩宇 in S2: must NOT leak 陈浩
        prof(
            "m8_p06", S2, "陈浩宇",
            expected_mids=["m8_s02_m009", "m8_s02_m010"],
            forbidden_mids=["m8_s02_m007", "m8_s02_m008", "m8_s02_m001"],
            req_facts=[["大连"], ["深色主题"]],
            forbidden_text=["济南", "泳池", "六百"],
        ),
        # Self in S3: must exclude invalidated card (m016), tasks (m010..m012), episodes (m013..m014), third parties
        prof(
            "m8_p07", S3, "我",
            expected_mids=["m8_s03_m001", "m8_s03_m002", "m8_s03_m003", "m8_s03_m004", "m8_s03_m015"],
            forbidden_mids=["m8_s03_m005", "m8_s03_m006", "m8_s03_m007", "m8_s03_m008",
                            "m8_s03_m010", "m8_s03_m013", "m8_s03_m016", "m8_s01_m001", "m8_s02_m001"],
            req_facts=[["长沙"], ["插画工作室"], ["夜游", "泳池"], ["数位屏"], ["打印机", "北侧窗边"]],
            forbidden_text=["三百元", "旧版报价单", "菌汤", "西安", "南京", "青岛"],
        ),
        # Absent cross-space subject check: 陈浩 does NOT exist in S1 -> must return empty items & zero leaks!
        prof(
            "m8_p08", S1, "陈浩",
            expected_mids=[],
            forbidden_mids=["m8_s02_m007", "m8_s02_m008", "m8_s01_m001", "m8_s01_m007", "m8_s01_m009"],
            req_facts=[],
            forbidden_text=["济南", "泳池", "南京", "杭州", "武汉"],
        ),
    ]
