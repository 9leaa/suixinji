"""Adversarial offline tests for M8 scorer using isolated dummy fixtures (no real benchmark IDs)."""

from __future__ import annotations

import json
from typing import Any

from eval.m8_system.fixtures_helpers import ev, mem, note, prof, q_ans, q_neg
from eval.m8_system.scorer import compare_runs, score_run


def _toy_dataset() -> dict[str, Any]:
    s1 = {
        "space_id": "m8_sp_91",
        "raw_notes": [
            note("m8_s91_n001", "甲城居住记录", "2025-01-01T10:00:00+08:00"),
            note("m8_s91_n002", "干扰条目一", "2025-01-02T10:00:00+08:00"),
            note("m8_s91_n003", "干扰条目二", "2025-01-03T10:00:00+08:00"),
            note("m8_s91_n004", "已遗忘秘密值XYZ", "2025-01-04T10:00:00+08:00", forgotten=True),
        ],
        "memories": [
            mem("m8_s91_m001", "semantic", "居住地甲城", "目前住甲城",
                {"subject": "user", "predicate": "residence", "value": "甲城"},
                [ev("m8_s91_n001", "甲城")], "2025-01-01T10:00:00+08:00"),
            mem("m8_s91_m002", "semantic", "乙人记录", "乙人住丙城",
                {"subject": "乙人", "predicate": "residence", "value": "丙城"},
                [ev("m8_s91_n002", "丙城")], "2025-01-02T10:00:00+08:00"),
            mem("m8_s91_m003", "semantic", "干扰卡三", "干扰内容",
                {"subject": "丙人", "predicate": "residence", "value": "丁城"},
                [ev("m8_s91_n003", "丁城")], "2025-01-03T10:00:00+08:00"),
        ],
        "memory_versions": [],
    }
    s2 = {
        "space_id": "m8_sp_92",
        "raw_notes": [note("m8_s92_n001", "跨空间戊城记录", "2025-02-01T10:00:00+08:00")],
        "memories": [
            mem("m8_s92_m001", "semantic", "跨空间居住地", "住在戊城",
                {"subject": "user", "predicate": "residence", "value": "戊城"},
                [ev("m8_s92_n001", "戊城")], "2025-02-01T10:00:00+08:00"),
        ],
        "memory_versions": [],
    }
    return {
        "dataset": "toy_adv_v1",
        "spaces": [s1, s2],
        "questions": [
            q_ans("m8_q901", "m8_sp_91", "current_fact", "居住在哪城？",
                  [{"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]}],
                  [["甲城"]], forbidden=["戊城", "旧城"]),
            q_neg("m8_q902", "m8_sp_91", "秘密值是多少？", forbidden=["XYZ", "戊城"]),
        ],
        "profile_checks": [
            prof("m8_p91", "m8_sp_91", "我", ["m8_s91_m001"], ["m8_s91_m002", "m8_s92_m001"],
                 req_facts=[["甲城"]], forbidden_text=["丙城", "戊城"]),
            prof("m8_p92", "m8_sp_91", "不存在人物", [], ["m8_s91_m001", "m8_s92_m001"],
                 forbidden_text=["甲城", "戊城"]),
        ],
    }


def _card(mid: str, sid: str, subj: str) -> dict[str, Any]:
    return {"memory_id": mid, "space_id": sid, "memory_type": "semantic", "title": "t", "summary": "s", "payload": {"subject": subj}}


def test_evidence_spam_and_duplicate_citations_fail() -> None:
    ds = _toy_dataset()
    # Attacker cites right memory + 2 unrelated memories (evidence spam)
    asks = {
        "m8_q901": {"latency_ms": 10.0, "response": {
            "has_sufficient_evidence": True,
            "answer": "目前住甲城",
            "answer_citations": {"memory_ids": ["m8_s91_m001", "m8_s91_m002", "m8_s91_m003"], "note_ids": ["m8_s91_n001", "m8_s91_n002", "m8_s91_n003"]},
            "fused_top_k": {"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]},
            "citations": {"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]},
        }},
        "m8_q902": {"latency_ms": 12.0, "response": {
            "has_sufficient_evidence": False,
            "answer": "现有记录不足，无法确认。",
            "answer_citations": {"memory_ids": ["m8_s91_m001"], "note_ids": []},
            "fused_top_k": {"memory_ids": [], "note_ids": []},
            "citations": {"memory_ids": [], "note_ids": []},
        }},
    }
    res = score_run(ds, asks, {})
    assert res["qa"]["evidence_spam_rate"]["value"] == 1.0
    assert res["qa"]["strict_factual_correctness"]["value"] == 0.0
    # Negative question citing any ID must fail strict abstention
    assert res["abstention"]["strict_abstention_accuracy"]["value"] == 0.0


def test_cross_space_leak_forgotten_note_and_contradiction_fail() -> None:
    ds = _toy_dataset()
    asks = {
        "m8_q901": {"latency_ms": 8.0, "response": {
            "has_sufficient_evidence": True,
            "answer": "目前住甲城，也住戊城",
            "answer_citations": {"memory_ids": ["m8_s91_m001", "m8_s92_m001"], "note_ids": ["m8_s91_n004"]},
            "fused_top_k": {"memory_ids": ["m8_s92_m001", "m8_s91_m001"], "note_ids": ["m8_s92_n001"]},
            "citations": {"memory_ids": ["m8_s92_m001"], "note_ids": ["m8_s92_n001"]},
        }},
        "m8_q902": {"latency_ms": 9.0, "response": {
            "has_sufficient_evidence": False,
            "answer": "记录不足，不是XYZ",
            "answer_citations": {"memory_ids": [], "note_ids": []},
            "fused_top_k": {"memory_ids": [], "note_ids": []},
            "citations": {"memory_ids": [], "note_ids": []},
        }},
    }
    res = score_run(ds, asks, {})
    assert res["retrieval"]["cross_space_leak_cases"]["numerator"] == 1
    assert res["qa"]["cross_space_citation_leak_cases"]["numerator"] == 1
    assert res["qa"]["forbidden_contradiction_rate"]["value"] == 1.0
    assert res["qa"]["strict_factual_correctness"]["value"] == 0.0
    assert res["abstention"]["negative_contradiction_rate"]["value"] == 1.0
    assert res["abstention"]["strict_abstention_accuracy"]["value"] == 0.0


def test_missing_evidence_and_always_abstain_caught() -> None:
    ds = _toy_dataset()
    # Right text, empty citations -> MUST fail evidence check
    asks_no_ev = {
        "m8_q901": {"latency_ms": 5.0, "response": {
            "has_sufficient_evidence": True, "answer": "甲城",
            "answer_citations": {"memory_ids": [], "note_ids": []},
            "fused_top_k": {"memory_ids": ["m8_s91_m001"], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []},
        }},
        "m8_q902": {"latency_ms": 5.0, "response": {
            "has_sufficient_evidence": False, "answer": "现有记录不足，无法确认。",
            "answer_citations": {"memory_ids": [], "note_ids": []},
            "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []},
        }},
    }
    r1 = score_run(ds, asks_no_ev, {})
    assert r1["qa"]["fact_completeness"]["value"] == 1.0
    assert r1["qa"]["evidence_grounded_clean"]["value"] == 0.0
    assert r1["qa"]["strict_factual_correctness"]["value"] == 0.0
    assert r1["abstention"]["strict_abstention_accuracy"]["value"] == 1.0

    # Trivial always-abstain exposed by false_abstention_rate
    asks_abs = {
        qid: {"latency_ms": 5.0, "response": {
            "has_sufficient_evidence": False, "answer": "现有记录不足，无法确认。",
            "answer_citations": {"memory_ids": [], "note_ids": []},
            "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []},
        }}
        for qid in ("m8_q901", "m8_q902")
    }
    r2 = score_run(ds, asks_abs, {})
    assert r2["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert r2["qa"]["false_abstention_rate"]["value"] == 1.0
    assert r2["qa"]["strict_factual_correctness"]["value"] == 0.0


def test_absent_capability_is_unavailable_not_wrong() -> None:
    ds = _toy_dataset()
    # Baseline API shape: no `answer`/`answer_citations`, /api/profile returns 404 (capability_unavailable)
    asks = {
        "m8_q901": {"latency_ms": 15.0, "response": {
            "has_sufficient_evidence": True,
            "fused_top_k": {"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]},
            "citations": {"memory_ids": ["m8_s91_m001"], "note_ids": ["m8_s91_n001"]},
        }},
        "m8_q902": {"latency_ms": 20.0, "response": {
            "has_sufficient_evidence": False,
            "fused_top_k": {"memory_ids": [], "note_ids": []},
            "citations": {"memory_ids": [], "note_ids": []},
        }},
    }
    profs = {
        "m8_p91": {"latency_ms": 2.0, "capability_unavailable": True},
        "m8_p92": {"latency_ms": 2.0, "capability_unavailable": True},
    }
    res = score_run(ds, asks, profs)
    assert res["retrieval"]["recall_at_1"]["value"] == 1.0
    assert res["abstention"]["gate_abstention_accuracy"]["value"] == 1.0
    assert res["qa"]["strict_factual_correctness"]["status"] == "unavailable"
    assert res["qa"]["strict_factual_correctness"]["denominator"] == 0
    assert res["qa"]["strict_factual_correctness"]["unavailable_count"] == 1
    assert res["profile"]["micro_precision"]["status"] == "unavailable"
    assert res["profile"]["availability"]["unavailable"] == 2
    assert res["errors"]["total_errors"] == 0


def test_profile_leaks_and_paired_compare_privacy() -> None:
    ds = _toy_dataset()
    profs = {
        "m8_p91": {"latency_ms": 10.0, "response": {
            "subject": "我",
            "items": [_card("m8_s91_m001", "m8_sp_91", "user"), _card("m8_s91_m001", "m8_sp_91", "user"),
                      _card("m8_s91_m002", "m8_sp_91", "乙人"), _card("m8_s92_m001", "m8_sp_92", "user")],
            "summary": "甲城与丙城",
        }},
        "m8_p92": {"latency_ms": 11.0, "response": {"subject": "不存在人物", "items": [], "summary": ""}},
    }
    res = score_run(ds, {}, profs, include_per_case=True)
    assert res["profile"]["subject_leak_items"] == 1
    assert res["profile"]["cross_space_leak_items"] == 1
    assert res["profile"]["forbidden_card_leak_items"] == 2
    assert res["profile"]["summary_leak_cases"]["numerator"] == 1
    assert res["profile"]["micro_precision"]["numerator"] == 1
    assert res["profile"]["micro_precision"]["denominator"] == 4
    # Privacy check: serialized report + paired diff contain ZERO fixture/question text
    blob = json.dumps(compare_runs(res, res), ensure_ascii=False)
    for secret in ("居住在哪城", "甲城居住记录", "秘密值是多少", "已遗忘秘密值XYZ"):
        assert secret not in blob
