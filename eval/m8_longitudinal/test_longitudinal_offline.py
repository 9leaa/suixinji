"""Offline unit & counterexample tests for M8 Longitudinal suite (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import RunLedger, normalize_text
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_longitudinal import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
)
from eval.m8_longitudinal.cases import build_dataset
from eval.m8_longitudinal.grading import (
    evaluate_longitudinal_gates,
    evaluate_longitudinal_state_assertion,
    validate_longitudinal_dataset,
)


def test_longitudinal_dataset_integrity_and_disjoint_from_all_5_prior() -> None:
    ds = build_dataset()
    counts = validate_longitudinal_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 5
    assert counts["forget_whole_ops"] >= 2
    assert counts["forget_substring_ops"] >= 1
    assert counts["put_edit_writes"] >= 3

    for s in ds["steps"]:
        for fld in ("content", "new_content", "different_content"):
            if s.get(fld):
                assert not CREDENTIAL_WORDS_RE.search(s[fld])

    canaries = ds["cross_space_canaries"]
    for s in ds["steps"]:
        txt = s.get("content") or s.get("new_content") or ""
        sk = s.get("space_key")
        if txt and sk:
            for osk, toks in canaries.items():
                if osk != sk:
                    for tok in toks:
                        assert tok not in txt, f"Canary collision {osk}->{sk}"

    for p in ds["ask_probes"]:
        nq = normalize_text(p["query"])
        req_aliases = [normalize_text(a) for g in (p.get("answer_required_groups") or []) for a in g]
        for ct in p.get("contradiction_tokens") or []:
            nct = normalize_text(ct)
            assert nct not in nq, f"Contradiction inside query: {p['probe_id']}"
            for ra in req_aliases:
                assert nct not in ra, f"Contradiction inside required alias: {p['probe_id']}"

    repo_root = Path(__file__).resolve().parents[2]
    my_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
    my_can = {t for ts in canaries.values() for t in ts}
    for prior_rel in (
        "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json",
        "eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_lifecycle_final/dataset_m8_final_zh.json",
        "eval/m8_transition/dataset_m8_transition_zh.json",
        "eval/m8_resilience/dataset_m8_resilience_zh.json",
    ):
        p = repo_root / prior_rel
        if p.exists():
            prior = json.loads(p.read_text(encoding="utf-8"))
            p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
            p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
            assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
            assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"


def test_provenance_strict_joint_live_cards() -> None:
    ledger = RunLedger()
    ledger.register_post("n1", "s1", "id_n1", 1, 1)
    ledger.record_terminal_write("n1", "completed", 1, None)
    ledger.record_put_accepted("n1", 2)
    ledger.record_terminal_write("n1", "completed", 2, None, is_put=True)

    assertion = {
        "assertion_id": "st_joint",
        "space_key": "s1",
        "joint_live_cards": True,
        "selector": {"source_note_keys": ["n1"]},
        "required_groups": [["甲城"], ["乙方向"]],
        "forbidden_tokens": ["旧城"],
    }
    good_cards = [
        {"memory_id": "m1", "status": "active", "owner_id": "owner", "title": "居住", "summary": "甲城", "payload": {}, "evidences": [{"note_id": "id_n1", "note_revision": 2}]},
        {"memory_id": "m2", "status": "active", "owner_id": "owner", "title": "职责", "summary": "乙方向", "payload": {}, "evidences": [{"note_id": "id_n1", "note_revision": 2}]},
    ]
    r_ok = evaluate_longitudinal_state_assertion(assertion, good_cards, ledger)
    assert r_ok["passed"] is True
    assert r_ok["verified_live_cards"] == 2

    # Dead revision rejected strictly!
    dead_cards = [
        good_cards[0],
        {**good_cards[1], "evidences": [{"note_id": "id_n1", "note_revision": 1}]},
    ]
    r_dead = evaluate_longitudinal_state_assertion(assertion, dead_cards, ledger)
    assert r_dead["passed"] is False
    assert any("provenance_rejected" in x for x in r_dead["reasons"])

    # Wrong owner rejected strictly!
    wrong_owner = [good_cards[0], {**good_cards[1], "owner_id": "stranger"}]
    r_owner = evaluate_longitudinal_state_assertion(assertion, wrong_owner, ledger)
    assert r_owner["passed"] is False
    assert any("provenance_rejected" in x for x in r_owner["reasons"])

    # Inactive card rejected strictly!
    inactive = [good_cards[0], {**good_cards[1], "status": "superseded"}]
    r_inact = evaluate_longitudinal_state_assertion(assertion, inactive, ledger)
    assert r_inact["passed"] is False


def test_longitudinal_diagnostics_false_vs_omitted_holds_and_temporal() -> None:
    ledger = RunLedger()
    ledger.register_post("h_exp", "s1", "id_1", 1, 1, expect_pending_review="yes")
    ledger.record_terminal_write("h_exp", "pending_review", 1, "ambiguous")
    ledger.register_post("h_unexp", "s1", "id_2", 1, 2, expect_pending_review="no")
    ledger.record_terminal_write("h_unexp", "pending_review", 1, "unverified")

    run_state = {
        "ask_results": [
            {"probe_id": "q_cur_ok", "dimension": "other", "probe_role": "positive_recall", "temporal_scope": "current", "status": "pass", "outcome": "pass", "qa_passed": True, "qa_reasons": [], "citation_violations": [], "actual_leaks": [], "direct_contradictions": [], "is_partial_answer": False, "diagnostics": {}},
            {"probe_id": "q_cur_omit", "dimension": "other", "probe_role": "positive_recall", "temporal_scope": "current", "status": "fail", "outcome": "partial_answer", "qa_passed": False, "qa_reasons": ["answer_missing_groups:1"], "citation_violations": [], "actual_leaks": [], "direct_contradictions": [], "is_partial_answer": True, "diagnostics": {}},
            {"probe_id": "q_hist_false", "dimension": "plan_vs_experience", "probe_role": "positive_recall", "temporal_scope": "historical_or_plan", "status": "fail", "outcome": "contradiction", "qa_passed": False, "qa_reasons": ["direct_contradiction"], "citation_violations": [], "actual_leaks": [], "direct_contradictions": ["q_hist_false:direct_contradiction"], "is_partial_answer": False, "diagnostics": {}},
        ],
        "state_results": [],
        "profile_results": [],
        "profile_endpoint_status": "available",
        "damaging_false_closes": [],
        "pending_review_side_effects": [],
    }
    ev = evaluate_longitudinal_gates(run_state, ledger, variant="candidate")
    ld = ev["longitudinal_diagnostics"]
    assert ld["false_claims"]["count"] == 1
    assert ld["omitted_claims"]["count"] == 1
    assert ld["holds_summary"] == {"total_holds": 2, "expected_holds": 1, "unexpected_holds": 1, "dirty_holds_with_side_effects": 0}
    assert ld["current_vs_historical"]["current"] == {"passed": 1, "partial": 1, "total": 2, "strict_rate": 0.5}
    assert ld["current_vs_historical"]["historical_or_plan"] == {"passed": 0, "partial": 0, "total": 1, "strict_rate": 0.0}


def test_longitudinal_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-longitudinal/m8_longitudinal_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
