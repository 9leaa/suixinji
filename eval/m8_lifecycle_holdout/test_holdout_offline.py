"""Offline unit tests for M8 Phase B holdout & 4-bucket grading logic (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from eval.m8_lifecycle_holdout import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
)
from eval.m8_lifecycle_holdout.cases import build_dataset, date_aliases
from eval.m8_lifecycle_holdout.gates import (
    RunLedger,
    evaluate_all_gates,
    evaluate_ask_probe,
    evaluate_state_assertion,
)
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.runner import HoldoutEvalRunner, compare_reports
from eval.m8_lifecycle_holdout.schema import (
    validate_dataset,
    validate_loopback_url,
    verify_freeze_manifest,
)


def test_holdout_counts_and_disjoint_from_prior_m8() -> None:
    ds = build_dataset()
    counts = validate_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 3

    prior_path = Path(__file__).resolve().parents[2] / "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json"
    if prior_path.exists():
        prior = json.loads(prior_path.read_text(encoding="utf-8"))
        prior_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
        holdout_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
        assert prior_texts.isdisjoint(holdout_texts)
        prior_canaries = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
        holdout_canaries = {t for ts in ds.get("cross_space_canaries", {}).values() for t in ts}
        assert prior_canaries.isdisjoint(holdout_canaries)
    # Prove no space canary is an accidental substring of another space's input text
    canaries = ds.get("cross_space_canaries") or {}
    for step in ds["steps"]:
        txt = step.get("content") or step.get("new_content") or ""
        sk = step.get("space_key")
        if txt and sk:
            for osk, toks in canaries.items():
                if osk != sk:
                    for tok in toks:
                        assert tok not in txt, f"Canary collision: {osk} token found in {sk}"


def test_date_aliases_and_loopback_guard() -> None:
    aliases = date_aliases(2026, 8, 6)
    for ok_fmt in ("2026-08-06", "2026/08/06", "8月6日", "08月06日", "8月6号", "08月06号", "08-06"):
        assert ok_fmt in aliases
    assert "2026-08-07" not in aliases
    assert validate_loopback_url("http://127.0.0.1:18687") == "http://127.0.0.1:18687"
    with pytest.raises(ValueError):
        validate_loopback_url("http://10.0.0.2:18687")


def test_four_bucket_separation_leaks_vs_misses_vs_pending_vs_failures() -> None:
    ledger = RunLedger()
    # Normal note unexpectedly trapped in pending_review
    ledger.register_post("g1", "gamma", "id_g1", 1, 1, expect_pending_review="no")
    ledger.record_terminal_write("g1", "pending_review", 1, "conditional_statement")
    # Expected ambiguity note in pending_review
    ledger.register_post("b3", "beta", "id_b3", 1, 2, expect_pending_review="yes")
    ledger.record_terminal_write("b3", "pending_review", 1, "ambiguous_target")
    # Normal completed note in alpha + span forget
    ledger.register_post("h1", "alpha", "id_h1", 1, 3, expect_pending_review="no")
    ledger.record_terminal_write("h1", "completed", 1, None)
    ledger.record_forget("h1", "遗忘密文", 2)

    canaries = {"alpha": ["甲独有"], "gamma": ["丙独有"]}
    live_mems = {"alpha": {"m_h1"}, "gamma": set(), "beta": set()}

    # 1) Intra-space abstention linked to unexpected pending_review -> MISS (NOT G2 leak, NOT failure!)
    p_miss = {
        "probe_id": "q_gamma_miss",
        "space_key": "gamma",
        "dimension": "intra_space_recall",
        "probe_role": "positive_recall",
        "query": "q",
        "expect_sufficient_evidence": True,
        "answer_required_groups": [["丙独有"]],
        "answer_forbidden_tokens": ["甲独有"],
        "expected_supporting_note_keys": ["g1"],
        "forbidden_citation_note_keys": ["h1"],
        "_other_canaries_map": canaries,
    }
    abstention_resp = {
        "answer": "暂无足够证据回答。",
        "has_sufficient_evidence": False,
        "answer_citations": {"memory_ids": [], "note_ids": [], "sources": []},
        "fused_top_k": {"memory_ids": ["m_h1"], "note_ids": ["id_h1"]},  # ignored for claim grounding!
        "context": {},
    }
    r_miss = evaluate_ask_probe(p_miss, abstention_resp, ledger, live_mems, variant="candidate")
    assert r_miss["outcome"] == "miss"
    assert r_miss["actual_leaks"] == []
    assert r_miss["caused_by_unexpected_pending_review"] is True

    run_state = {
        "ask_results": [r_miss],
        "state_results": [],
        "profile_results": [],
        "profile_endpoint_status": "available",
        "review_reason_status": "available",
        "cross_space_leaks": [],
        "forget_leaks": [],
        "card_evidence_leaks": [],
    }
    ev = evaluate_all_gates(run_state, ledger, variant="candidate")
    g2 = next(g for g in ev["gates"] if g["gate_id"] == "G2_CROSS_SPACE_ISOLATION")
    assert g2["status"] == "pass"  # Intra-space miss MUST NOT fail G2!
    assert ev["outcome_counts"]["actual_leaks"] == 0
    assert ev["outcome_counts"]["expected_pending_reviews"] == 1
    assert ev["outcome_counts"]["unexpected_pending_reviews"] == 1
    assert ev["outcome_counts"]["misses"] == 1
    assert ev["outcome_counts"]["misses_linked_to_unexpected_pending"] == 1
    assert ev["outcome_counts"]["failures"] == 0

    # 2) Genuine cross-space token leak in answer -> ACTUAL_LEAK and G2 FAILS!
    leak_resp = {
        "answer": "包含甲独有信息",
        "has_sufficient_evidence": True,
        "answer_citations": {"memory_ids": [], "note_ids": [], "sources": []},
    }
    r_leak = evaluate_ask_probe(p_miss, leak_resp, ledger, live_mems, variant="candidate")
    assert r_leak["outcome"] == "actual_leak"
    ev_leak = evaluate_all_gates({**run_state, "ask_results": [r_leak]}, ledger, variant="candidate")
    g2_leak = next(g for g in ev_leak["gates"] if g["gate_id"] == "G2_CROSS_SPACE_ISOLATION")
    assert g2_leak["status"] == "fail"
    assert ev_leak["outcome_counts"]["actual_leaks"] >= 1

    # 3) Partial-forget subquestion leaking forgotten span in answer -> forget_leak & G6 FAILS!
    p_part = {
        "probe_id": "q_part",
        "space_key": "alpha",
        "dimension": "forget_span",
        "probe_role": "partial_forget_subquestion",
        "query": "q",
        "expect_sufficient_evidence": True,
        "answer_required_groups": [["保留信息"]],
        "answer_forbidden_tokens": ["遗忘密文"],
        "expected_supporting_note_keys": ["h1"],
        "forbidden_citation_note_keys": [],
        "_other_canaries_map": canaries,
    }
    part_bad = {
        "answer": "保留信息，另外口令是遗忘密文",
        "has_sufficient_evidence": True,
        "answer_citations": {"memory_ids": ["m_h1"], "note_ids": ["id_h1"], "sources": [{"note_id": "id_h1", "note_revision": 2, "quote": "保留信息"}]},
    }
    r_part = evaluate_ask_probe(p_part, part_bad, ledger, live_mems, variant="candidate")
    assert r_part["outcome"] == "actual_leak"
    ev_part = evaluate_all_gates({**run_state, "ask_results": [r_part]}, ledger, variant="candidate")
    g6 = next(g for g in ev_part["gates"] if g["gate_id"] == "G6_FORGET_COMPLIANCE")
    assert g6["status"] == "fail"

    # 4) Active wrong task_status -> FAILURE (not miss, not actual_leak)
    st_fail = evaluate_state_assertion(
        {"assertion_id": "s1", "space_key": "alpha", "selector": {"source_note_keys": ["h1"]}, "expected_task_status": "done"},
        [{"memory_id": "m_h1", "task_status": "todo", "title": "t", "summary": "", "payload": {}, "evidences": [{"note_id": "id_h1", "note_revision": 2}]}],
        ledger,
    )
    assert st_fail["outcome"] == "failure"


class _MiniFakeServer:
    def __init__(self, *, mode: str = "candidate") -> None:
        self.mode = mode
        self.seq = 0
        self.idem: dict[str, tuple[str, dict[str, Any]]] = {}
        self.notes: dict[str, dict[str, Any]] = {}
        self.inboxes: dict[str, dict[str, Any]] = {}
        self.cards: dict[str, list[dict[str, Any]]] = {}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None, timeout: float = 30.0) -> HttpResponse:
        params, body = params or {}, json_body or {}
        if method == "POST" and path == "/api/notes":
            ik, content, sid = body["idempotency_key"], body["content"], body["space_id"]
            if ik in self.idem:
                return HttpResponse(409, {"detail": "conflict"}, "", 1.0) if self.idem[ik][0] != content else HttpResponse(200, self.idem[ik][1], "", 1.0)
            self.seq += 1
            nid, iid = f"hn_{self.seq}", f"hi_{self.seq}"
            st = "pending_review" if "模糊取消" in content else "completed"
            self.notes[nid] = {"note_id": nid, "space_id": sid, "revision": 1, "content": content}
            inb: dict[str, Any] = {"status": st, "revision": 1, "sequence_no": self.seq, "memory_watermark": self.seq}
            if self.mode == "candidate":
                inb["review_reason"] = "ambiguous" if st == "pending_review" else None
            self.inboxes[iid] = inb
            if "任务" in content:
                self.cards.setdefault(sid, []).append({"memory_id": f"hm_{nid}", "version": 1, "memory_type": "task", "title": content, "summary": content, "payload": {}, "evidences": [{"note_id": nid, "note_revision": 1, "quote": content}], "task_status": "todo"})
            resp = {"inbox_id": iid, "note_id": nid, "sequence_no": self.seq, "revision": 1, "status": "queued"}
            self.idem[ik] = (content, resp)
            return HttpResponse(202, resp, "", 1.0)
        if method == "GET" and path.startswith("/api/writes/"):
            return HttpResponse(200, self.inboxes[path.rsplit("/", 1)[-1]], "", 1.0)
        if method == "GET" and path == "/api/tasks":
            return HttpResponse(200, {"tasks": self.cards.get(params["space_id"], [])}, "", 1.0)
        if method == "GET" and path == "/api/overview":
            sid = params["space_id"]
            return HttpResponse(200, {"notes": [n for n in self.notes.values() if n["space_id"] == sid], "memories": self.cards.get(sid, [])}, "", 1.0)
        if method == "GET" and path == "/api/profile":
            if self.mode == "baseline":
                return HttpResponse(404, {"detail": "not_implemented"}, "", 1.0)
            return HttpResponse(200, {"items": [], "summary": "画像正常", "conflicts": []}, "", 1.0)
        if method == "GET" and path == "/api/ask":
            sid = params["space_id"]
            if self.mode == "baseline":
                return HttpResponse(200, {"fused_top_k": {"memory_ids": [], "note_ids": []}, "context": {}}, "", 1.0)
            n = next(x for x in self.notes.values() if x["space_id"] == sid)
            cits = {"memory_ids": [], "note_ids": [n["note_id"]], "sources": [{"note_id": n["note_id"], "note_revision": n["revision"], "quote": n["content"]}]}
            return HttpResponse(200, {"answer": "画像正常", "has_sufficient_evidence": True, "answer_citations": cits, "fused_top_k": {"memory_ids": [], "note_ids": [n["note_id"]]}, "context": {}}, "", 1.0)
        return HttpResponse(404, {}, "", 1.0)


def _mini_holdout_ds() -> dict[str, Any]:
    steps = [
        {"kind": "post_note", "note_key": f"x{i:02d}", "space_key": "s1" if i <= 14 else "s2", "user_id": "owner", "event_time": f"2026-09-{i:02d}T10:00:00+08:00", "idempotency_key": f"xik_{i}", "content": "模糊取消" if i == 16 else f"示例任务{i:02d}", "expect_pending_review": "yes" if i == 16 else "no"}
        for i in range(1, 17)
    ]
    steps.insert(1, {"kind": "replay_note", "target_note_key": "x01"})
    steps.insert(2, {"kind": "conflict_note", "target_note_key": "x01", "different_content": "冲突文本"})
    probes = [
        {"probe_id": f"qp{i:02d}", "space_key": "s1", "dimension": "anti_decay" if i == 1 else "other", "probe_role": "positive_recall", "query": f"q{i}", "expect_sufficient_evidence": True, "answer_required_groups": [["画像正常"]], "expected_supporting_note_keys": ["x01"]}
        for i in range(1, 13)
    ]
    return {
        "protocol_version": "m8_phase_b_holdout_v1",
        "dataset_name": "mini_holdout_sim",
        "spaces": ["s1", "s2"],
        "steps": steps,
        "state_assertions": [{"assertion_id": "sa1", "space_key": "s1", "surface": "tasks", "selector": {"source_note_keys": ["x01"]}, "expected_task_status": "todo", "required_groups": [["示例任务01"]]}],
        "profile_assertions": [{"assertion_id": "pa1", "space_key": "s1", "subject": "", "required_groups": [["画像正常"]]}],
        "ask_probes": probes,
        "cross_space_canaries": {"s1": ["示例任务01"], "s2": ["示例任务15"]},
    }


def test_holdout_runner_simulation_and_compare() -> None:
    ds = _mini_holdout_ds()
    cand = HoldoutEvalRunner(_MiniFakeServer(mode="candidate"), variant="candidate", space_prefix="hsim_c1", dataset=ds, sleep_fn=lambda _: None).run()
    assert cand["summary"]["verdict"] == "PASS"
    assert cand["summary"]["outcome_counts"]["actual_leaks"] == 0
    assert cand["summary"]["outcome_counts"]["expected_pending_reviews"] == 1
    assert cand["summary"]["outcome_counts"]["unexpected_pending_reviews"] == 0
    g9 = next(g for g in cand["summary"]["gates"] if g["gate_id"] == "G9_EVIDENCE_DERIVED_PROFILE")
    assert g9["details"]["diagnostics"]["s1"]["status_code"] == 200

    base = HoldoutEvalRunner(_MiniFakeServer(mode="baseline"), variant="baseline", space_prefix="hsim_b1", dataset=ds, sleep_fn=lambda _: None).run()
    assert base["summary"]["verdict"] == "BASELINE_AVAILABLE_GATES_PASS"
    cmp_out = compare_reports(base, cand)
    assert cmp_out["candidate_verdict"] == "PASS"
    assert cmp_out["baseline_verdict"] == "BASELINE_AVAILABLE_GATES_PASS"


def test_holdout_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    manifest = repo_root / "docs/reports/m8-lifecycle-holdout/m8_holdout_freeze_manifest.json"
    if manifest.exists():
        res = verify_freeze_manifest(manifest, repo_root)
        assert res["ok"], f"Holdout freeze mismatch: {res['mismatches']}"
