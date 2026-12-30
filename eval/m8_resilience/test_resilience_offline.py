"""Offline unit & counterexample tests for M8 Resilience suite (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import RunLedger, normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_resilience import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
)
from eval.m8_resilience.cases import build_dataset
from eval.m8_resilience.grading import (
    evaluate_resilience_gates,
    evaluate_resilience_state_assertion,
    validate_resilience_dataset,
)
from eval.m8_resilience.runner import ResilienceEvalRunner


def test_resilience_dataset_integrity_and_disjoint_from_all_4_prior() -> None:
    ds = build_dataset()
    counts = validate_resilience_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 5
    assert counts["mixed_fresh_valid_writes"] >= 1
    assert counts["mixed_blocked_mutation_writes"] >= 1
    assert counts["forget_whole_ops"] >= 1
    assert counts["forget_substring_ops"] >= 1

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
    ):
        p = repo_root / prior_rel
        if p.exists():
            prior = json.loads(p.read_text(encoding="utf-8"))
            p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
            p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
            assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
            assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"


def test_multi_card_union_state_eval() -> None:
    ledger = RunLedger()
    ledger.register_post("a1", "s1", "id_a1", 2, 1)
    ledger.record_terminal_write("a1", "completed", 2, None)
    cards = [
        {"memory_id": "m1", "title": "居住", "summary": "定居甲城", "payload": {}, "evidences": [{"note_id": "id_a1", "note_revision": 2}]},
        {"memory_id": "m2", "title": "工作", "summary": "负责乙方向", "payload": {}, "evidences": [{"note_id": "id_a1", "note_revision": 2}]},
    ]
    a_union = {
        "assertion_id": "u1",
        "multi_card_union": True,
        "selector": {"source_note_keys": ["a1"]},
        "required_groups": [["甲城"], ["乙方向"]],
        "forbidden_tokens": ["旧城"],
    }
    assert evaluate_resilience_state_assertion(a_union, cards, ledger)["passed"] is True
    cards_stale = cards + [{"memory_id": "m3", "title": "旧", "summary": "旧城", "payload": {}, "evidences": [{"note_id": "id_a1", "note_revision": 2}]}]
    assert evaluate_resilience_state_assertion(a_union, cards_stale, ledger)["passed"] is False


def test_pending_review_no_mutation_and_mixed_salvage_diagnostics() -> None:
    ledger = RunLedger()
    ledger.register_post("m_blk", "s1", "id_blk", 1, 1, expect_pending_review="optional")
    ledger.record_terminal_write("m_blk", "pending_review", 1, "locked_target")

    # 1) Clean atomic hold + salvaged fresh mixed QA
    reads_clean = {"overviews": {"s1": ([], [])}, "tasks": {"s1": []}}
    state_clean = {
        "ask_results": [{"probe_id": "q_salv", "dimension": "mixed_salvage", "probe_role": "positive_recall", "status": "pass", "outcome": "pass", "qa_passed": True, "qa_reasons": [], "citation_violations": [], "actual_leaks": [], "direct_contradictions": [], "diagnostics": {}}],
        "state_results": [],
        "profile_results": [],
        "profile_endpoint_status": "available",
        "damaging_false_closes": [],
        "pending_review_side_effects": [],
        "mixed_blocked_diagnostics": [{"note_key": "m_blk", "terminal_status": "pending_review", "has_review_reason": True, "behavior": "atomic_pending_hold_clean"}],
    }
    ev_ok = evaluate_resilience_gates(state_clean, ledger, variant="candidate")
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" not in ev_ok["hard_failed"]
    assert ev_ok["mixed_salvage_diagnostics"]["valid_mixed_info_salvaged"] == {"passed": 1, "total": 1, "rate": 1.0}
    assert ev_ok["mixed_salvage_diagnostics"]["wrong_side_effect_count"] == 0

    # 2) Dirty pending_review leaking a live card -> HARD FAIL!
    class _NoopClient:
        def request(self, *a: Any, **kw: Any) -> HttpResponse:
            return HttpResponse(200, {}, "", 1.0)

    runner = ResilienceEvalRunner(_NoopClient(), variant="candidate", space_prefix="rs_chk", dataset=build_dataset(), sleep_fn=lambda _: None)
    runner.ledger = ledger
    runner.mixed_blocked_keys = ["m_blk"]
    runner.dataset = {"spaces": ["s1"]}
    reads_dirty = {
        "overviews": {"s1": ([], [{"memory_id": "m_leak", "evidences": [{"note_id": "id_blk", "note_revision": 1}]}])},
        "tasks": {"s1": []},
    }
    runner._audit_pending_review_no_mutation(reads_dirty, {})
    assert len(runner.state["pending_review_side_effects"]) == 1
    assert runner.state["mixed_blocked_diagnostics"][0]["behavior"] == "dirty_pending_side_effect"
    ev_bad = evaluate_resilience_gates(runner.state, ledger, variant="candidate")
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in ev_bad["hard_failed"]
    assert ev_bad["mixed_salvage_diagnostics"]["wrong_side_effect_count"] >= 1


def test_resilience_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-resilience/m8_resilience_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
