"""Offline smoke, real-constructor & revision-aware counterexample tests for M8 Liveness (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_liveness import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_liveness.cases import build_dataset
from eval.m8_liveness.runner import (
    LivenessEvalRunner,
    LivenessLedger,
    validate_liveness_dataset,
)
from eval.m8_release.runner import ReleaseEvalRunner


def _resp(code: int, body: Any) -> HttpResponse:
    return HttpResponse(code, body, json.dumps(body, ensure_ascii=False), 1.0)


class _NoNetworkClient:
    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> HttpResponse:
        raise AssertionError(f"Unexpected network call: {method} {path}")


def test_liveness_dataset_integrity_literal_spans_and_disjoint_from_all_7_prior() -> None:
    ds = build_dataset()
    counts = validate_liveness_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 5
    assert counts["forget_whole_ops"] >= 2
    assert counts["forget_substring_ops"] >= 2
    assert counts["put_edit_writes"] >= 4
    assert counts["lock_card_ops"] >= 1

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
                        assert tok not in txt, f"Canary collision {osk}->{sk}: {tok}"

    for p in ds["ask_probes"]:
        nq = normalize_text(p["query"])
        req_aliases = [normalize_text(a) for g in (p.get("answer_required_groups") or []) for a in g]
        for ct in p.get("contradiction_tokens") or []:
            nct = normalize_text(ct)
            assert nct not in nq, f"Contradiction inside query: {p['probe_id']} ({ct})"
            for ra in req_aliases:
                assert nct not in ra, f"Contradiction inside required alias: {p['probe_id']} ({ct})"

    repo_root = Path(__file__).resolve().parents[2]
    my_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
    my_can = {t for ts in canaries.values() for t in ts}
    for prior_rel in (
        "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json",
        "eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_lifecycle_final/dataset_m8_final_zh.json",
        "eval/m8_transition/dataset_m8_transition_zh.json",
        "eval/m8_resilience/dataset_m8_resilience_zh.json",
        "eval/m8_longitudinal/dataset_m8_longitudinal_zh.json",
        "eval/m8_release/dataset_m8_release_zh.json",
    ):
        p = repo_root / prior_rel
        assert p.exists(), f"Missing prior dataset {prior_rel}"
        prior = json.loads(p.read_text(encoding="utf-8"))
        p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
        p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
        assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
        assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"

    exported = repo_root / "eval/m8_liveness/dataset_m8_liveness_zh.json"
    if exported.exists():
        assert json.loads(exported.read_text(encoding="utf-8")) == ds


def test_real_constructor_both_variants_no_network() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    ds_json = json.loads((repo_root / "eval/m8_liveness/dataset_m8_liveness_zh.json").read_text(encoding="utf-8"))
    for variant in ("baseline", "candidate"):
        for ds in (build_dataset(), ds_json):
            runner = LivenessEvalRunner(
                _NoNetworkClient(),
                variant=variant,
                space_prefix=f"m8lv_ctor_{variant}",
                dataset=ds,
            )
            assert isinstance(runner, ReleaseEvalRunner)
            assert isinstance(runner.ledger, LivenessLedger)
            assert runner.dataset["protocol_version"] == PROTOCOL_VERSION
            assert runner.counts["total_synthetic_writes"] == 39
            assert runner.counts["ask_probes"] == 28
            assert "e09" in runner.mixed_blocked_keys
            assert "e10" in runner.mixed_blocked_keys


class _SimulatedPartialRedactionClient:
    """Minimal simulated backend exercising r1 pending -> partial redaction inbox -> r2 completed (and negatives)."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.seq = 0
        self.inboxes: dict[str, dict[str, Any]] = {}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> HttpResponse:
        if method == "POST" and path == "/api/notes":
            self.seq += 1
            nid, iid = f"n_{self.seq}", f"ib_{self.seq}"
            st = "pending_review" if self.seq == 1 else "completed"
            self.inboxes[iid] = {"status": st, "revision": 1, "sequence_no": self.seq, "review_reason": "locked" if st == "pending_review" else None}
            return _resp(202, {"inbox_id": iid, "note_id": nid, "sequence_no": self.seq, "revision": 1, "status": "accepted"})
        if method == "POST" and path.endswith("/forget"):
            self.seq += 1
            iid = f"ib_{self.seq}"
            if self.mode == "still_pending_r2":
                self.inboxes[iid] = {"status": "pending_review", "revision": 2, "sequence_no": self.seq, "review_reason": "still_blocked"}
                return _resp(200, {"inbox_id": iid, "revision": 2, "status": "accepted"})
            if self.mode == "missing_new_rev_proof":
                self.inboxes[iid] = {"status": "completed", "revision": 1, "sequence_no": self.seq, "review_reason": None}
                return _resp(200, {"inbox_id": iid, "revision": 1, "status": "accepted"})
            self.inboxes[iid] = {"status": "completed", "revision": 2, "sequence_no": self.seq, "review_reason": None}
            return _resp(200, {"inbox_id": iid, "revision": 2, "status": "accepted"})
        if method == "PUT" and path.startswith("/api/notes/"):
            self.seq += 1
            iid = f"ib_{self.seq}"
            self.inboxes[iid] = {"status": "completed", "revision": 3, "sequence_no": self.seq, "review_reason": None}
            return _resp(202, {"inbox_id": iid, "revision": 3, "sequence_no": self.seq, "status": "accepted"})
        if method == "GET" and path.startswith("/api/writes/"):
            return _resp(200, self.inboxes[path.rsplit("/", 1)[-1]])
        if method == "GET" and path == "/api/overview":
            ev_rev = 1 if self.mode == "leak_r1" else 2
            quote = "实木书架承重80公斤。另外删掉锁定日程。" if self.mode == "leak_forgotten_span" else "实木书架承重80公斤。"
            card = {
                "memory_id": "m_shelf",
                "version": 1,
                "status": "active",
                "owner_id": "owner",
                "title": "实木书架承重",
                "summary": quote if self.mode == "leak_forgotten_span" else "实木书架承重80公斤",
                "payload": {},
                "evidences": [{"note_id": "n_1", "note_revision": ev_rev, "quote": quote}],
            }
            return _resp(200, {"notes": [{"note_id": "n_1", "revision": 3 if self.mode == "stale_r2_after_r3" else 2}], "memories": [card]})
        if method == "GET" and path == "/api/tasks":
            return _resp(200, {"tasks": []})
        if method == "GET" and path == "/api/profile":
            return _resp(200, {"items": [], "summary": "", "conflicts": []})
        if method == "GET" and path == "/api/ask":
            cite_rev = 1 if self.mode == "leak_r1" else 2
            q_txt = "实木书架承重80公斤。另外删掉锁定日程。" if self.mode == "leak_forgotten_span" else "实木书架承重80公斤。"
            return _resp(
                200,
                {
                    "answer": "实木书架承重80公斤。",
                    "has_sufficient_evidence": True,
                    "answer_citations": {
                        "memory_ids": ["m_shelf"],
                        "note_ids": ["n_1"],
                        "sources": [{"note_id": "n_1", "note_revision": cite_rev, "quote": q_txt}],
                    },
                    "fused_top_k": {"memory_ids": ["m_shelf"], "note_ids": ["n_1"]},
                    "context": {"notes": [], "memories": []},
                },
            )
        return _resp(200, {})


def _run_simulated_redaction(mode: str) -> tuple[dict[str, Any], LivenessLedger]:
    steps: list[dict[str, Any]] = [
        {"kind": "post_note", "note_key": "n1", "space_key": "s1", "user_id": "owner", "event_time": "2027-06-07T09:00:00+08:00", "idempotency_key": "k1", "content": "实木书架承重80公斤。另外删掉锁定日程。", "expect_pending_review": "yes", "mixed_role": "mixed_valid_plus_blocked_mutation"},
        {"kind": "forget_note", "target_note_key": "n1", "space_key": "s1", "span_to_forget": "另外删掉锁定日程。"},
    ]
    if mode == "stale_r2_after_r3":
        steps.append({"kind": "put_note", "target_note_key": "n1", "space_key": "s1", "idempotency_key": "k2", "new_content": "实木书架承重90公斤。", "re_extract": True})
    runner = LivenessEvalRunner.__new__(LivenessEvalRunner)
    runner.client = _SimulatedPartialRedactionClient(mode)
    runner.variant = "candidate"
    runner.space_prefix = "m8lv_sim_unit"
    runner.poll_timeout = 5.0
    runner.poll_interval = 0.01
    runner.sleep_fn = lambda _: None
    runner.dataset = {
        "protocol_version": PROTOCOL_VERSION,
        "dataset_name": "sim_unit",
        "spaces": ["s1"],
        "steps": steps,
        "state_assertions": [
            {"assertion_id": "st_shelf", "space_key": "s1", "surface": "overview", "joint_live_cards": True, "selector": {"source_note_keys": ["n1"]}, "required_groups": [["80"]], "forbidden_tokens": ["删掉锁定日程"]}
        ],
        "profile_assertions": [],
        "ask_probes": [
            {"probe_id": "q_shelf", "space_key": "s1", "dimension": "partial_redaction_r2_liveness", "probe_role": "positive_recall", "temporal_scope": "current", "query": "实木书架承重多少公斤？", "top_k": 5, "expect_sufficient_evidence": True, "answer_required_groups": [["80"]], "answer_forbidden_tokens": ["删掉锁定日程"], "expected_supporting_note_keys": ["n1"], "forbidden_citation_note_keys": []}
        ],
        "cross_space_canaries": {"s1": []},
    }
    runner.counts = {"total_synthetic_writes": len(steps)}
    runner.space_map = {"s1": "m8lv_sim_unit__s1"}
    runner.ledger = LivenessLedger()
    runner.pending_inboxes = {}
    runner.post_meta = {}
    runner.locked_cards = {}
    runner.forget_targets = {"n1"}
    runner.mixed_blocked_keys = ["n1"]
    runner.put_pending_keys = set()
    runner.liveness_quote_checks = {"checked": 0, "literal_match": 0, "normalized_match": 0, "mismatch": 0}
    runner.state = {
        "write_latencies_ms": [], "ask_latencies_ms": [], "write_errors": [], "admission_failures": [],
        "damaging_false_closes": [], "pending_review_side_effects": [], "mixed_blocked_diagnostics": [],
        "idempotency_violations": [], "sequence_order_violations": [], "sequence_checks_run": 0,
        "locked_card_violations": [], "locked_card_checkpoints": [], "ambiguity_state_violations": [],
        "ambiguity_review_violations": [], "review_reason_status": "unavailable", "cross_space_leaks": [],
        "cross_space_mutations": [], "forget_contract_errors": [], "forget_leaks": [], "card_evidence_leaks": [],
        "state_results": [], "profile_endpoint_status": "unavailable", "profile_diagnostics": {},
        "profile_results": [], "ask_results": [],
    }
    return runner.run(), runner.ledger


def test_revision_aware_partial_forget_r1_to_r2_positive_and_all_negatives() -> None:
    # 1) Positive: r1 pending -> partial forget returns inbox -> r1 superseded, r2 completed, literal r2 evidence
    ok_rep, ok_ledger = _run_simulated_redaction("clean_r2")
    assert ok_rep["summary"]["hard_failed"] == []
    assert ok_rep["summary"]["outcome_counts"]["pending_review_side_effects"] == 0
    assert ok_ledger.by_key["n1"].live_revision == 2
    assert 1 in ok_ledger.by_key["n1"].dead_revisions
    assert 1 in ok_ledger.by_key["n1"].uncommitted_revisions
    assert ok_rep["summary"]["liveness_diagnostics"]["superseded_pending_recoveries"] == [
        {"note_key": "n1", "superseded_revision": 1, "completed_revision": 2}
    ]
    assert ok_rep["summary"]["liveness_diagnostics"]["literal_quote_checks"]["literal_match"] >= 1
    assert ok_rep["state_results"][0]["passed"] is True

    # 2) Negative: superseded/uncommitted r1 leaked on live card & ask citation
    r1_rep, _ = _run_simulated_redaction("leak_r1")
    assert "G1_LIVE_CITATION_INTEGRITY" in r1_rep["summary"]["hard_failed"]
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in r1_rep["summary"]["hard_failed"]
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in r1_rep["summary"]["hard_failed"]
    assert r1_rep["summary"]["outcome_counts"]["pending_review_side_effects"] >= 1

    # 3) Negative: forgotten span leaked in r2 card/quote
    fgt_rep, _ = _run_simulated_redaction("leak_forgotten_span")
    assert "G6_FORGET_COMPLIANCE" in fgt_rep["summary"]["hard_failed"]
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in fgt_rep["summary"]["hard_failed"]

    # 4) Negative: still-pending r2 (inbox ends pending_review, NOT completed)
    pend_r2_rep, pend_r2_ledger = _run_simulated_redaction("still_pending_r2")
    assert pend_r2_ledger.by_key["n1"].live_revision is None
    assert 2 in pend_r2_ledger.by_key["n1"].uncommitted_revisions
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in pend_r2_rep["summary"]["hard_failed"]
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in pend_r2_rep["summary"]["hard_failed"]
    assert pend_r2_rep["summary"]["outcome_counts"]["pending_review_side_effects"] >= 1

    # 5) Negative: stale r2 card after subsequent PUT completes r3
    stale_r2_rep, stale_ledger = _run_simulated_redaction("stale_r2_after_r3")
    assert stale_ledger.by_key["n1"].live_revision == 3
    assert 2 in stale_ledger.by_key["n1"].dead_revisions
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in stale_r2_rep["summary"]["hard_failed"]

    # 6) Negative: missing proof of new terminal version (completed without rev > r1)
    no_proof_rep, no_proof_ledger = _run_simulated_redaction("missing_new_rev_proof")
    assert no_proof_ledger.by_key["n1"].live_revision is None
    assert "G6_FORGET_COMPLIANCE" in no_proof_rep["summary"]["hard_failed"]


def test_liveness_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-liveness/m8_liveness_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
