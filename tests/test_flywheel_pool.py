"""Unit tests for FlywheelPool auto-capture deduplication, threshold auto-diagnosis, and batch replay."""

from __future__ import annotations

import time
from pathlib import Path

from memory.flywheel_pool import FlywheelPool


def test_dedup_and_threshold_auto_diagnosis(tmp_path: Path):
    pool = FlywheelPool(tmp_path, threshold=3)

    # First two unique open cases do not trigger diagnosis yet.
    r1 = pool.capture(space_id="s1", question="做模块去除对照用的是啥骨干？", rating="down", source="auto_low_conf")
    assert r1["auto_diagnosis_triggered"] is False
    assert r1["entry"]["hit_count"] == 1

    # Duplicate question increments hit_count instead of creating a second case.
    r1_dup = pool.capture(
        space_id="s1",
        question="做模块去除对照用的是啥骨干",
        rating="down",
        source="human_down",
        expected_answer="ResNet-18",
    )
    assert r1_dup["entry"]["case_id"] == r1["entry"]["case_id"]
    assert r1_dup["entry"]["hit_count"] == 2
    assert r1_dup["entry"]["source"] == "human_down"
    assert r1_dup["entry"]["expected_answer"] == "ResNet-18"
    assert pool.status_summary()["open_count"] == 1

    r2 = pool.capture(space_id="s1", question="我家毛孩子吃啥口粮？", rating="down", source="auto_low_conf")
    assert r2["auto_diagnosis_triggered"] is False
    assert pool.status_summary()["open_count"] == 2

    # 3rd unique open case reaches threshold=3 and triggers background auto-diagnosis!
    r3 = pool.capture(space_id="s1", question="最近取消的会议有哪些？", rating="down", source="auto_error", failure_type="http_error")
    assert r3["auto_diagnosis_triggered"] is True

    # Wait briefly for background thread to finish writing diagnosis report.
    for _ in range(40):
        st = pool.status_summary()
        if st["diagnoses_count"] >= 1 and not st["diagnosing"]:
            break
        time.sleep(0.05)

    st = pool.status_summary()
    assert st["diagnoses_count"] == 1
    assert st["undiagnosed_count"] == 0
    report = st["latest_diagnosis"]
    assert report is not None
    assert report["trigger"] == "auto_threshold"
    assert report["open_cases_analyzed"] == 3
    assert len(report["clusters"]) >= 1


def test_batch_replay_and_auto_resolve(tmp_path: Path):
    pool = FlywheelPool(tmp_path, threshold=10)
    c1 = pool.capture(space_id="s1", question="骨干用哪个", rating="down", expected_answer="ResNet-18")["entry"]
    c2 = pool.capture(space_id="s1", question="深海考试几月", rating="down", expected_answer="无记录 拒答")["entry"]
    c3 = pool.capture(space_id="s1", question="还没修好的题", rating="down", expected_answer="特定答案XYZ")["entry"]

    def fake_ask(space_id: str, q: str) -> dict:
        if "骨干" in q:
            return {"status": "complete", "answer": "统一使用 ResNet-18 作为基线。", "citations": [{"handle": "E1"}], "trace": {}}
        if "深海" in q:
            return {"status": "insufficient", "answer": "", "citations": [], "trace": {}}
        return {"status": "insufficient", "answer": "", "citations": [], "trace": {}}

    res = pool.replay_open(fake_ask, auto_resolve=True)
    assert res["total"] == 3
    assert res["passed"] == 2
    assert res["still_failing"] == 1
    assert res["resolved_now"] == 2

    st = pool.status_summary()
    assert st["open_count"] == 1
    assert st["resolved_count"] == 2

    # Manual reopen works cleanly.
    reopened = pool.set_case_status(c1["case_id"], resolved=False)
    assert reopened is not None and reopened["status"] == "open_golden_case"
    assert pool.status_summary()["open_count"] == 2

    # Config update persists.
    cfg = pool.set_config(threshold=5, auto_capture=False)
    assert cfg["threshold"] == 5 and cfg["auto_capture"] is False
    assert pool.get_threshold() == 5
