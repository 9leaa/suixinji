"""Offline unit tests for M8 Phase B Final suite (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final import MAX_WRITES_PER_VARIANT, MIN_WRITES_PER_VARIANT
from eval.m8_lifecycle_final.cases import build_dataset
from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE, validate_final_dataset
from eval.m8_lifecycle_final.runner import FinalEvalRunner
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest


def test_final_dataset_counts_harmless_and_disjoint_from_both_prior_suites() -> None:
    ds = build_dataset()
    counts = validate_final_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert counts["forget_whole_ops"] >= 1
    assert counts["forget_substring_ops"] >= 1
    assert counts["ask_probes"] >= 12

    for s in ds["steps"]:
        for field in ("content", "new_content", "different_content"):
            if s.get(field):
                assert not CREDENTIAL_WORDS_RE.search(s[field])

    canaries = ds["cross_space_canaries"]
    for s in ds["steps"]:
        txt = s.get("content") or s.get("new_content") or ""
        sk = s.get("space_key")
        if txt and sk:
            for osk, toks in canaries.items():
                if osk != sk:
                    for tok in toks:
                        assert tok not in txt

    repo_root = Path(__file__).resolve().parents[2]
    holdout_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
    holdout_canaries = {t for ts in canaries.values() for t in ts}
    for prior_rel in (
        "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json",
        "eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json",
    ):
        p = repo_root / prior_rel
        if p.exists():
            prior = json.loads(p.read_text(encoding="utf-8"))
            p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
            p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
            assert holdout_texts.isdisjoint(p_texts)
            assert holdout_canaries.isdisjoint(p_can)


class _FinalFakeServer:
    def __init__(self, *, mode: str = "candidate", reject_422_key: str | None = None) -> None:
        self.mode = mode
        self.reject_422_key = reject_422_key
        self.seq = 0
        self.idem: dict[str, tuple[str, dict[str, Any]]] = {}
        self.notes: dict[str, dict[str, Any]] = {}
        self.inboxes: dict[str, dict[str, Any]] = {}
        self.cards: dict[str, list[dict[str, Any]]] = {}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None, timeout: float = 30.0) -> HttpResponse:
        params, body = params or {}, json_body or {}
        if method == "POST" and path == "/api/notes":
            ik, content, sid = body["idempotency_key"], body["content"], body["space_id"]
            if self.reject_422_key and ik.endswith(self.reject_422_key):
                return HttpResponse(422, {"detail": "sensitive_blocked"}, "", 1.0)
            if ik in self.idem:
                return HttpResponse(409, {"detail": "conflict"}, "", 1.0) if self.idem[ik][0] != content else HttpResponse(200, self.idem[ik][1], "", 1.0)
            self.seq += 1
            nid, iid = f"fn_{self.seq}", f"fi_{self.seq}"
            self.notes[nid] = {"note_id": nid, "space_id": sid, "revision": 1, "content": content}
            inb: dict[str, Any] = {"status": "completed", "revision": 1, "sequence_no": self.seq, "memory_watermark": self.seq}
            if self.mode == "candidate":
                inb["review_reason"] = None
            self.inboxes[iid] = inb
            if "示例任务" in content:
                self.cards.setdefault(sid, []).append({"memory_id": f"fm_{nid}", "version": 1, "memory_type": "task", "title": content, "summary": content, "payload": {}, "evidences": [{"note_id": nid, "note_revision": 1, "quote": content}], "task_status": "todo"})
            resp = {"inbox_id": iid, "note_id": nid, "sequence_no": self.seq, "revision": 1, "status": "queued"}
            self.idem[ik] = (content, resp)
            return HttpResponse(202, resp, "", 1.0)
        if method == "GET" and path.startswith("/api/writes/"):
            return HttpResponse(200, self.inboxes[path.rsplit("/", 1)[-1]], "", 1.0)
        if method == "POST" and path.endswith("/forget"):
            nid = path.split("/")[-2]
            n = self.notes[nid]
            n["revision"] += 1
            if body.get("span_to_forget", "") == "":
                n["is_forgotten"] = True
            return HttpResponse(200, {"note_id": nid, "revision": n["revision"]}, "", 1.0)
        if method == "GET" and path == "/api/tasks":
            return HttpResponse(200, {"tasks": self.cards.get(params["space_id"], [])}, "", 1.0)
        if method == "GET" and path == "/api/overview":
            sid = params["space_id"]
            return HttpResponse(200, {"notes": [n for n in self.notes.values() if n["space_id"] == sid], "memories": self.cards.get(sid, [])}, "", 1.0)
        if method == "GET" and path == "/api/profile":
            if self.mode == "baseline":
                return HttpResponse(404, {"detail": "unavailable"}, "", 1.0)
            subj = params.get("subject", "")
            if subj == "甲某":
                return HttpResponse(200, {"subject": "甲某", "items": [], "summary": "甲某定居乙城", "conflicts": []}, "", 1.0)
            return HttpResponse(200, {"subject": "self", "items": [], "summary": "本人画像正常", "conflicts": []}, "", 1.0)
        if method == "GET" and path == "/api/ask":
            sid = params["space_id"]
            if self.mode == "baseline":
                return HttpResponse(200, {"fused_top_k": {"memory_ids": [], "note_ids": []}, "context": {}}, "", 1.0)
            n = next(x for x in self.notes.values() if x["space_id"] == sid and not x.get("is_forgotten"))
            cits = {"memory_ids": [], "note_ids": [n["note_id"]], "sources": [{"note_id": n["note_id"], "note_revision": n["revision"], "quote": n["content"]}]}
            return HttpResponse(200, {"answer": "本人画像正常", "has_sufficient_evidence": True, "answer_citations": cits, "fused_top_k": {"memory_ids": [], "note_ids": [n["note_id"]]}, "context": {}}, "", 1.0)
        return HttpResponse(404, {}, "", 1.0)


def _mini_final_ds() -> dict[str, Any]:
    steps = [
        {"kind": "post_note", "note_key": f"k{i:02d}", "space_key": "s1" if i <= 12 else "s2", "user_id": "owner", "event_time": f"2026-11-{i:02d}T10:00:00+08:00", "idempotency_key": f"fik_{i:02d}", "content": f"示例任务{i:02d}" if i == 1 else f"普通笔记{i:02d}", "expect_pending_review": "no"}
        for i in range(1, 15)
    ]
    steps.append({"kind": "forget_note", "target_note_key": "k02", "space_key": "s1", "span_to_forget": ""})
    return {
        "protocol_version": "m8_phase_b_final_v1",
        "dataset_name": "mini_final_sim",
        "spaces": ["s1", "s2"],
        "steps": steps,
        "state_assertions": [{"assertion_id": "sa1", "space_key": "s1", "surface": "tasks", "selector": {"source_note_keys": ["k01"]}, "expected_task_status": "todo", "required_groups": [["示例任务01"]]}],
        "profile_assertions": [
            {"assertion_id": "p_self", "space_key": "s1", "subject": "", "profile_scope": "self", "required_groups": [["本人画像正常"]]},
            {"assertion_id": "p_named", "space_key": "s1", "subject": "甲某", "profile_scope": "named_third_person", "required_groups": [["甲某定居乙城"]], "forbidden_tokens": ["丙站"]},
        ],
        "ask_probes": [{"probe_id": "q1", "space_key": "s1", "dimension": "anti_decay", "probe_role": "positive_recall", "query": "q", "expect_sufficient_evidence": True, "answer_required_groups": [["本人画像正常"]], "expected_supporting_note_keys": ["k01"]}],
        "cross_space_canaries": {"s1": ["示例任务01"], "s2": ["普通笔记13"]},
    }


def test_admission_failure_separated_from_actual_leaks_and_multi_subject_profile() -> None:
    ds = _mini_final_ds()
    # 1) Clean candidate PASS + both self and named_third_person profile breakdown
    ok_rep = FinalEvalRunner(_FinalFakeServer(mode="candidate"), variant="candidate", space_prefix="fsim_ok", dataset=ds, sleep_fn=lambda _: None).run()
    assert ok_rep["summary"]["verdict"] == "PASS"
    assert ok_rep["summary"]["outcome_counts"]["admission_failures"] == 0
    assert ok_rep["summary"]["outcome_counts"]["actual_leaks"] == 0
    g9 = next(g for g in ok_rep["summary"]["gates"] if g["gate_id"] == "G9_EVIDENCE_DERIVED_PROFILE")
    assert g9["details"]["scope_breakdown"]["self"] == {"passed": 1, "total": 1, "score": 1.0}
    assert g9["details"]["scope_breakdown"]["named_third_person"] == {"passed": 1, "total": 1, "score": 1.0}
    assert "s1:甲某" in g9["details"]["diagnostics"]

    # 2) HTTP 422 admission rejection on forget target -> categorized as admission_failures, ZERO actual_leaks!
    adm_rep = FinalEvalRunner(_FinalFakeServer(mode="candidate", reject_422_key="fik_02"), variant="candidate", space_prefix="fsim_422", dataset=ds, sleep_fn=lambda _: None).run()
    assert adm_rep["summary"]["outcome_counts"]["admission_failures"] == 1
    assert adm_rep["summary"]["outcome_counts"]["actual_leaks"] == 0
    g6 = next(g for g in adm_rep["summary"]["gates"] if g["gate_id"] == "G6_FORGET_COMPLIANCE")
    assert g6["status"] == "fail"
    assert g6["details"]["admission_blocked_forget_targets"] == ["k02"]

    # 3) Baseline unavailable handling
    base_rep = FinalEvalRunner(_FinalFakeServer(mode="baseline"), variant="baseline", space_prefix="fsim_b", dataset=ds, sleep_fn=lambda _: None).run()
    assert base_rep["summary"]["verdict"] == "BASELINE_AVAILABLE_GATES_PASS"


def test_final_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-lifecycle-final/m8_final_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
