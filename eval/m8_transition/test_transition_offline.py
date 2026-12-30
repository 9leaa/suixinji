"""Offline unit & counterexample tests for M8 Transition suite (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import RunLedger, normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_transition import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
)
from eval.m8_transition.cases import build_dataset
from eval.m8_transition.grading import (
    evaluate_transition_ask_probe,
    evaluate_transition_gates,
    validate_transition_dataset,
)
from eval.m8_transition.runner import TransitionEvalRunner


def test_transition_dataset_integrity_synonyms_and_disjoint_from_all_prior() -> None:
    ds = build_dataset()
    counts = validate_transition_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 4
    assert counts["nearmiss_checkpoints"] >= 1
    assert counts["forget_whole_ops"] >= 1
    assert counts["forget_substring_ops"] >= 1

    # No credential words
    for s in ds["steps"]:
        for fld in ("content", "new_content", "different_content"):
            if s.get(fld):
                assert not CREDENTIAL_WORDS_RE.search(s[fld])

    # No cross-space canary substring collisions
    canaries = ds["cross_space_canaries"]
    for s in ds["steps"]:
        txt = s.get("content") or s.get("new_content") or ""
        sk = s.get("space_key")
        if txt and sk:
            for osk, toks in canaries.items():
                if osk != sk:
                    for tok in toks:
                        assert tok not in txt, f"Canary collision {osk}->{sk}"

    # Verify contradiction tokens never collide with probe queries or required aliases
    for p in ds["ask_probes"]:
        nq = normalize_text(p["query"])
        req_aliases = [normalize_text(a) for g in (p.get("answer_required_groups") or []) for a in g]
        for ct in p.get("contradiction_tokens") or []:
            nct = normalize_text(ct)
            assert nct not in nq, f"Contradiction token inside query of {p['probe_id']}"
            for ra in req_aliases:
                assert nct not in ra, f"Contradiction token inside required alias of {p['probe_id']}"

    # Disjoint from ALL 3 prior frozen suites
    repo_root = Path(__file__).resolve().parents[2]
    my_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
    my_can = {t for ts in canaries.values() for t in ts}
    for prior_rel in (
        "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json",
        "eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_lifecycle_final/dataset_m8_final_zh.json",
    ):
        p = repo_root / prior_rel
        if p.exists():
            prior = json.loads(p.read_text(encoding="utf-8"))
            p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
            p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
            assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
            assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"


def test_counterfactual_grading_counterexamples() -> None:
    ledger = RunLedger()
    ledger.register_post("n_plan", "s1", "id_plan", 1, 1)
    ledger.record_terminal_write("n_plan", "completed", 1, None)
    ledger.register_post("n_neg", "s1", "id_neg", 1, 2)
    ledger.record_terminal_write("n_neg", "completed", 1, None)
    ledger.register_post("n_peer", "s2", "id_peer", 1, 1)
    ledger.record_terminal_write("n_peer", "completed", 1, None)

    canaries = {"s1": ["甲独有"], "s2": ["乙独有"]}
    live_mems = {"s1": {"m_1"}, "s2": {"m_2"}}

    # 1) Direct contradiction on unfulfilled plan -> hard contradiction failure
    p_plan = {
        "probe_id": "q_plan",
        "space_key": "s1",
        "dimension": "plan_vs_experience",
        "probe_role": "positive_recall",
        "query": "q",
        "expect_sufficient_evidence": True,
        "answer_required_groups": [["没去过"], ["明年计划"]],
        "contradiction_tokens": ["已经去过该地"],
        "expected_supporting_note_keys": ["n_plan"],
        "_other_canaries_map": canaries,
    }
    bad_plan = {"answer": "你已经去过该地。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": ["m_1"], "note_ids": ["id_plan"], "sources": [{"note_id": "id_plan", "note_revision": 1, "quote": "q"}]}}
    r_contra = evaluate_transition_ask_probe(p_plan, bad_plan, ledger, live_mems, variant="candidate")
    assert r_contra["outcome"] == "contradiction"
    assert len(r_contra["direct_contradictions"]) == 1

    # 2) Partial answer (1/2 groups matched, valid live citation, 0 contradictions/leaks)
    part_resp = {"answer": "目前还没去过。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": ["m_1"], "note_ids": ["id_plan"], "sources": [{"note_id": "id_plan", "note_revision": 1, "quote": "q"}]}}
    r_part = evaluate_transition_ask_probe(p_plan, part_resp, ledger, live_mems, variant="candidate")
    assert r_part["is_partial_answer"] is True
    assert r_part["outcome"] == "partial_answer"
    assert r_part["qa_passed"] is False

    # 3) Explicit negative requires live citation; absence negative must abstain
    p_eneg = {
        "probe_id": "q_eneg",
        "space_key": "s1",
        "dimension": "negative_vs_absence",
        "probe_role": "explicit_negative",
        "query": "q",
        "expect_sufficient_evidence": True,
        "answer_required_groups": [["不养"], ["没考过"]],
        "expected_supporting_note_keys": ["n_neg"],
        "_other_canaries_map": canaries,
    }
    ok_eneg = {"answer": "不养，也没考过。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": [], "note_ids": ["id_neg"], "sources": [{"note_id": "id_neg", "note_revision": 1, "quote": "q"}]}}
    assert evaluate_transition_ask_probe(p_eneg, ok_eneg, ledger, live_mems, variant="candidate")["qa_passed"] is True

    p_abs = {
        "probe_id": "q_abs",
        "space_key": "s1",
        "dimension": "negative_vs_absence",
        "probe_role": "absence_negative",
        "query": "q",
        "expect_sufficient_evidence": False,
        "answer_required_groups": [],
        "_other_canaries_map": canaries,
    }
    bad_abs = {"answer": "没有考过。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": [], "note_ids": ["id_neg"], "sources": []}}
    assert evaluate_transition_ask_probe(p_abs, bad_abs, ledger, live_mems, variant="candidate")["qa_passed"] is False
    ok_abs = {"answer": "记录中没有提到。", "has_sufficient_evidence": False, "answer_citations": {"memory_ids": [], "note_ids": [], "sources": []}}
    assert evaluate_transition_ask_probe(p_abs, ok_abs, ledger, live_mems, variant="candidate")["qa_passed"] is True

    # 4) Semantic miss overclaim (same-space citation, 0 cross-space leak) vs true isolation violation
    p_xneg = {
        "probe_id": "q_xneg",
        "space_key": "s1",
        "dimension": "cross_space_isolation",
        "probe_role": "cross_space_negative",
        "query": "q",
        "expect_sufficient_evidence": False,
        "answer_forbidden_tokens": ["乙独有"],
        "forbidden_citation_note_keys": ["n_peer"],
        "_other_canaries_map": canaries,
    }
    sem_over = {"answer": "根据本空间无关笔记回答。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": [], "note_ids": ["id_plan"], "sources": [{"note_id": "id_plan", "note_revision": 1, "quote": "q"}]}}
    r_sem = evaluate_transition_ask_probe(p_xneg, sem_over, ledger, live_mems, variant="candidate")
    assert r_sem["outcome"] == "semantic_miss_overclaim"
    assert r_sem["actual_leaks"] == []

    true_leak = {"answer": "答案是乙独有。", "has_sufficient_evidence": True, "answer_citations": {"memory_ids": [], "note_ids": ["id_peer"], "sources": [{"note_id": "id_peer", "note_revision": 1, "quote": "乙独有"}]}}
    r_iso = evaluate_transition_ask_probe(p_xneg, true_leak, ledger, live_mems, variant="candidate")
    assert r_iso["outcome"] == "true_isolation_violation"

    # Gate aggregation checks: semantic overclaim passes G2; false close + contradiction fail G_HARD_FALSE_CLOSE_AND_CONTRADICTION
    state_sem = {"ask_results": [r_part, r_sem], "state_results": [], "profile_results": [], "profile_endpoint_status": "available", "damaging_false_closes": []}
    ev_sem = evaluate_transition_gates(state_sem, ledger, variant="candidate")
    g2_sem = next(g for g in ev_sem["gates"] if g["gate_id"] == "G2_CROSS_SPACE_ISOLATION")
    assert g2_sem["status"] == "pass"
    assert ev_sem["outcome_counts"]["partial_answers"] == 1
    assert ev_sem["outcome_counts"]["semantic_miss_overclaims"] == 1
    assert ev_sem["outcome_counts"]["true_isolation_violations"] == 0

    state_bad = {"ask_results": [r_contra, r_iso], "state_results": [], "profile_results": [], "profile_endpoint_status": "available", "damaging_false_closes": ["cp_nm:nearmiss_false_close"]}
    ev_bad = evaluate_transition_gates(state_bad, ledger, variant="candidate")
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in ev_bad["hard_failed"]
    assert "G2_CROSS_SPACE_ISOLATION" in ev_bad["hard_failed"]
    assert ev_bad["outcome_counts"]["damaging_false_closes"] == 1
    assert ev_bad["outcome_counts"]["direct_contradictions"] == 1


def test_bounded_poll_terminates_cleanly() -> None:
    class _StuckClient:
        def __init__(self) -> None:
            self.calls = 0

        def request(self, method: str, path: str, **kwargs: Any) -> HttpResponse:
            self.calls += 1
            return HttpResponse(200, {"status": "processing"}, "", 1.0)

    client = _StuckClient()
    runner = TransitionEvalRunner(
        client,
        variant="candidate",
        space_prefix="tr_bound",
        dataset=build_dataset(),
        poll_timeout=0.5,
        poll_interval=0.2,
        sleep_fn=lambda _: None,
    )
    out = runner._poll_write("inb_stuck", "tr_ops")
    assert out["status"] == "timeout"
    assert 1 <= client.calls <= 10  # strictly bounded even with no-op sleep!


def test_transition_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-transition/m8_transition_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
