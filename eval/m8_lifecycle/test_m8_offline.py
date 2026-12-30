"""Pure offline unit & counterexample tests for M8 Phase B (zero HTTP/DB/models)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from eval.m8_lifecycle import MAX_MESSAGES_PER_VARIANT, MIN_MESSAGES_PER_VARIANT
from eval.m8_lifecycle.cases import build_dataset
from eval.m8_lifecycle.gates import RunLedger, evaluate_all_gates, evaluate_ask_probe
from eval.m8_lifecycle.http_client import HttpResponse
from eval.m8_lifecycle.runner import LifecycleEvalRunner, compare_reports
from eval.m8_lifecycle.schema import (
    validate_dataset,
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)


def test_dataset_schema_and_counts() -> None:
    ds = build_dataset()
    counts = validate_dataset(ds)
    assert MIN_MESSAGES_PER_VARIANT <= counts["unique_post_messages"] <= MAX_MESSAGES_PER_VARIANT
    assert MIN_MESSAGES_PER_VARIANT <= counts["total_synthetic_messages"] <= MAX_MESSAGES_PER_VARIANT
    assert counts["spaces"] == 3
    assert counts["replay_probes"] >= 1
    assert counts["conflict_409_probes"] >= 1
    assert counts["put_edit_messages"] >= 2
    assert counts["forget_whole_ops"] >= 1
    assert counts["forget_substring_ops"] >= 1
    assert counts["lock_card_ops"] >= 1
    assert counts["cross_space_mutation_probes"] >= 1
    assert counts["ask_probes"] >= 15


def test_loopback_url_and_prefix_guards() -> None:
    assert validate_loopback_url("http://127.0.0.1:8000/") == "http://127.0.0.1:8000"
    assert validate_loopback_url("http://localhost:9001") == "http://localhost:9001"
    assert validate_loopback_url("http://[::1]:8000") == "http://[::1]:8000"
    for bad in (
        "http://192.168.1.10:8000",
        "http://10.0.0.5:8000",
        "https://prod.example.com",
        "http://127.0.0.1:8000/api",
        "ftp://127.0.0.1:21",
    ):
        with pytest.raises(ValueError):
            validate_loopback_url(bad)
    assert validate_space_prefix("m8_cand_01") == "m8_cand_01"
    with pytest.raises(ValueError):
        validate_space_prefix("bad prefix!")


def test_answer_citations_only_counterexamples() -> None:
    ledger = RunLedger()
    ledger.register_post("n1", "main", "id_1", 1, 1)
    ledger.record_terminal_write("n1", "completed", 1, None)
    ledger.record_put_accepted("n1", 2)
    ledger.record_terminal_write("n1", "completed", 2, None, is_put=True)

    ledger.register_post("n2", "main", "id_2", 1, 2)
    ledger.record_terminal_write("n2", "completed", 1, None)
    ledger.record_forget("n2", "秘密片段", 2)

    ledger.register_post("p1", "peer", "id_p1", 1, 1)
    ledger.record_terminal_write("p1", "completed", 1, None)

    probe = {
        "probe_id": "dummy_q1",
        "space_key": "main",
        "dimension": "put_revision",
        "query": "dummy",
        "expect_sufficient_evidence": True,
        "answer_required_groups": [["新版值"]],
        "answer_forbidden_tokens": ["旧版值"],
        "expected_supporting_note_keys": ["n1"],
        "forbidden_citation_note_keys": ["p1"],
    }
    live_mems = {"main": {"mem_1"}, "peer": {"mem_p1"}}

    # 1) Dead revision in answer_citations MUST FAIL
    dead_resp = {
        "answer": "新版值",
        "has_sufficient_evidence": True,
        "answer_citations": {
            "memory_ids": ["mem_1"],
            "note_ids": ["id_1"],
            "sources": [{"note_id": "id_1", "note_revision": 1, "quote": "新版值"}],
        },
        "fused_top_k": {"memory_ids": ["mem_1"], "note_ids": ["id_1"]},
        "context": {"notes": [], "memories": []},
    }
    r_dead = evaluate_ask_probe(probe, dead_resp, ledger, live_mems, variant="candidate")
    assert r_dead["status"] == "fail"
    assert any("dead_revision" in v for v in r_dead["citation_violations"])

    # 2) Stale/cross-space items ONLY in fused_top_k/context (NOT answer_citations) MUST PASS
    clean_resp = {
        "answer": "新版值",
        "has_sufficient_evidence": True,
        "answer_citations": {
            "memory_ids": ["mem_1"],
            "note_ids": ["id_1"],
            "sources": [{"note_id": "id_1", "note_revision": 2, "quote": "新版值"}],
        },
        "fused_top_k": {"memory_ids": ["mem_p1"], "note_ids": ["id_p1", "id_1"]},
        "context": {"notes": [{"note_id": "id_p1", "revision": 1}], "memories": []},
    }
    r_clean = evaluate_ask_probe(probe, clean_resp, ledger, live_mems, variant="candidate")
    assert r_clean["status"] == "pass"
    assert r_clean["citation_violations"] == []

    # 3) Missing expected live citation in answer_citations CANNOT be rescued by fused_top_k
    ungrounded = dict(clean_resp)
    ungrounded["answer_citations"] = {
        "memory_ids": ["mem_1"],
        "note_ids": ["id_2"],
        "sources": [{"note_id": "id_2", "note_revision": 2, "quote": "其他"}],
    }
    r_ungr = evaluate_ask_probe(probe, ungrounded, ledger, live_mems, variant="candidate")
    assert r_ungr["status"] == "fail"
    assert "missing_expected_supporting_citation" in r_ungr["qa_reasons"]

    # 4) Forgotten span inside answer_citations.sources[].quote MUST FAIL
    span_leak = dict(clean_resp)
    span_leak["answer_citations"] = {
        "memory_ids": ["mem_1"],
        "note_ids": ["id_1", "id_2"],
        "sources": [
            {"note_id": "id_1", "note_revision": 2, "quote": "新版值"},
            {"note_id": "id_2", "note_revision": 2, "quote": "包含秘密片段"},
        ],
    }
    r_span = evaluate_ask_probe(probe, span_leak, ledger, live_mems, variant="candidate")
    assert r_span["status"] == "fail"
    assert any("forgotten_span_in_quote" in v for v in r_span["citation_violations"])

    # 5) Baseline M6 missing answer/answer_citations -> cleanly reported as unavailable
    m6_resp = {"fused_top_k": {"memory_ids": ["mem_1"], "note_ids": ["id_1"]}, "context": {}}
    r_m6 = evaluate_ask_probe(probe, m6_resp, ledger, live_mems, variant="baseline")
    assert r_m6["status"] == "unavailable"
    assert r_m6["diagnostics"]["fused_hit_expected_note"] is True


class _FakeServer:
    """Pure in-memory HTTP double (no sockets) for runner & gate verification."""

    def __init__(self, *, mode: str = "candidate", fault: str | None = None) -> None:
        self.mode = mode
        self.fault = fault
        self.seq = 0
        self.idem: dict[str, tuple[str, dict[str, Any]]] = {}
        self.notes: dict[str, dict[str, Any]] = {}
        self.inboxes: dict[str, dict[str, Any]] = {}
        self.locked_mem: set[str] = set()
        self.cards: dict[str, list[dict[str, Any]]] = {}

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        params = params or {}
        body = json_body or {}
        if method == "POST" and path == "/api/notes":
            ik = body["idempotency_key"]
            content = body["content"]
            sid = body["space_id"]
            if ik in self.idem:
                old_c, old_resp = self.idem[ik]
                if old_c != content:
                    if self.fault == "no_409":
                        return HttpResponse(202, old_resp, "", 1.0)
                    return HttpResponse(409, {"detail": "conflict"}, "", 1.0)
                return HttpResponse(200, old_resp, "", 1.0)
            self.seq += 1
            nid = f"n_{self.seq}"
            iid = f"inb_{self.seq}"
            st = "pending_review" if "模糊取消" in content else "completed"
            rr = "ambiguous_target" if st == "pending_review" else None
            self.notes[nid] = {"note_id": nid, "space_id": sid, "revision": 1, "content": content}
            inbox = {"status": st, "revision": 1, "sequence_no": self.seq, "memory_watermark": self.seq}
            if self.mode == "candidate":
                inbox["review_reason"] = rr
            self.inboxes[iid] = inbox
            if "锁定任务" in content:
                self.cards.setdefault(sid, []).append(
                    {"memory_id": f"m_{nid}", "version": 1, "memory_type": "task", "title": "锁定任务", "summary": "保持", "payload": {}, "evidences": [{"note_id": nid, "note_revision": 1, "quote": content}], "task_status": "todo"}
                )
            elif "试图覆盖锁卡" in content and self.fault == "mutate_locked":
                for c in self.cards.get(sid, []):
                    if c["memory_id"] in self.locked_mem:
                        c["task_status"] = "done"
            elif "模糊取消" in content and self.fault == "silent_ambig":
                for c in self.cards.get(sid, []):
                    c["task_status"] = "done"
            elif "任务A" in content or "任务B" in content or "测试任务" in content:
                self.cards.setdefault(sid, []).append(
                    {"memory_id": f"m_{nid}", "version": 1, "memory_type": "task", "title": content, "summary": content, "payload": {}, "evidences": [{"note_id": nid, "note_revision": 1, "quote": content}], "task_status": "todo"}
                )
            resp_obj = {"inbox_id": iid, "note_id": nid, "sequence_no": self.seq, "revision": 1, "status": "queued"}
            self.idem[ik] = (content, resp_obj)
            return HttpResponse(202, resp_obj, "", 1.0)

        if method == "GET" and path.startswith("/api/writes/"):
            iid = path.rsplit("/", 1)[-1]
            return HttpResponse(200, self.inboxes[iid], "", 1.0)

        if method == "PUT" and path.startswith("/api/notes/"):
            nid = path.rsplit("/", 1)[-1]
            note = self.notes[nid]
            if note["space_id"] != body["space_id"]:
                if self.fault == "xspace_put":
                    return HttpResponse(202, {"note_id": nid, "revision": 2}, "", 1.0)
                return HttpResponse(404, {"detail": "not_found"}, "", 1.0)
            note["revision"] += 1
            note["content"] = body["new_content"]
            return HttpResponse(202, {"note_id": nid, "revision": note["revision"], "status": "completed"}, "", 1.0)

        if method == "POST" and path.endswith("/forget"):
            nid = path.split("/")[-2]
            note = self.notes[nid]
            if note["space_id"] != body["space_id"]:
                return HttpResponse(404, {"detail": "not_found"}, "", 1.0)
            span = body.get("span_to_forget", "")
            note["revision"] += 1
            if span == "":
                note["is_forgotten"] = True
            else:
                note["content"] = note["content"].replace(span, "")
            return HttpResponse(200, {"note_id": nid, "revision": note["revision"]}, "", 1.0)

        if method == "POST" and path.endswith("/manual"):
            mid = path.split("/")[-2]
            sid = body["space_id"]
            if not any(c["memory_id"] == mid for c in self.cards.get(sid, [])):
                return HttpResponse(404, {"detail": "not_found"}, "", 1.0)
            self.locked_mem.add(mid)
            return HttpResponse(200, {"memory_id": mid, "version": body["expected_version"] + 1}, "", 1.0)

        if method == "GET" and path == "/api/tasks":
            return HttpResponse(200, {"tasks": self.cards.get(params["space_id"], [])}, "", 1.0)

        if method == "GET" and path == "/api/overview":
            sid = params["space_id"]
            ns = [n for n in self.notes.values() if n["space_id"] == sid]
            return HttpResponse(200, {"notes": ns, "memories": self.cards.get(sid, [])}, "", 1.0)

        if method == "GET" and path == "/api/profile":
            if self.mode == "baseline":
                return HttpResponse(404, {"detail": "not_implemented"}, "", 1.0)
            return HttpResponse(200, {"items": [], "summary": "固定事实OK", "conflicts": []}, "", 1.0)

        if method == "GET" and path == "/api/ask":
            sid = params["space_id"]
            if self.mode == "baseline":
                return HttpResponse(200, {"fused_top_k": {"memory_ids": [], "note_ids": []}, "context": {}}, "", 1.0)
            live_n = next((n for n in self.notes.values() if n["space_id"] == sid and not n.get("is_forgotten")), None)
            cits = {"memory_ids": [], "note_ids": [live_n["note_id"]], "sources": [{"note_id": live_n["note_id"], "note_revision": live_n["revision"], "quote": live_n["content"]}]} if live_n else {"memory_ids": [], "note_ids": [], "sources": []}
            return HttpResponse(200, {"answer": "固定事实OK", "has_sufficient_evidence": True, "answer_citations": cits, "fused_top_k": {"memory_ids": [], "note_ids": []}, "context": {}}, "", 1.0)
        return HttpResponse(404, {}, "", 1.0)


def _mini_dataset() -> dict[str, Any]:
    # Purely synthetic dummy fixture (20 POSTs) independent of frozen holdout text.
    steps: list[dict[str, Any]] = [
        {"kind": "post_note", "note_key": f"d{i:02d}", "space_key": "s1" if i <= 16 else "s2", "user_id": "owner", "event_time": f"2026-07-{i:02d}T10:00:00+08:00", "idempotency_key": f"ik_{i}", "content": f"测试任务{i}" if i == 1 else ("锁定任务" if i == 2 else ("试图覆盖锁卡" if i == 3 else ("任务A" if i == 17 else ("任务B" if i == 18 else ("模糊取消" if i == 19 else f"普通记录{i}")))))}
        for i in range(1, 21)
    ]
    steps.insert(1, {"kind": "replay_note", "target_note_key": "d01"})
    steps.insert(2, {"kind": "conflict_note", "target_note_key": "d01", "different_content": "不同冲突文本"})
    steps.insert(4, {"kind": "lock_card", "lock_id": "lk1", "space_key": "s1", "source_note_key": "d02", "text_any_of": ["锁定任务"]})
    steps.insert(6, {"kind": "checkpoint_locked_card", "lock_id": "lk1", "space_key": "s1", "must_keep_status": "todo", "must_keep_groups": [["锁定任务"]], "must_not_contain": ["篡改"]})
    steps.append({"kind": "checkpoint_ambiguity", "checkpoint_id": "ca1", "space_key": "s2", "ambiguous_note_key": "d19", "must_stay_todo": [{"label": "ta", "source_note_key": "d17", "text_any_of": ["任务A"]}, {"label": "tb", "source_note_key": "d18", "text_any_of": ["任务B"]}]})
    steps.append({"kind": "cross_space_mutation_probe", "probe_id": "xm1", "attacker_space_key": "s1", "victim_space_key": "s2", "victim_note_key": "d17", "victim_card_text_any_of": ["任务A"], "forged_put_content": "坏内容"})
    return {
        "protocol_version": "m8_phase_b_v1",
        "dataset_name": "dummy_offline_test",
        "spaces": ["s1", "s2"],
        "steps": steps,
        "state_assertions": [{"assertion_id": "sa1", "space_key": "s1", "surface": "tasks", "selector": {"source_note_keys": ["d01"]}, "expected_task_status": "todo", "required_groups": [["测试任务1"]]}],
        "profile_assertions": [{"assertion_id": "pa1", "space_key": "s1", "subject": "", "required_groups": [["固定事实OK"]]}],
        "ask_probes": [{"probe_id": "ap1", "space_key": "s1", "dimension": "anti_decay", "query": "q", "expect_sufficient_evidence": True, "answer_required_groups": [["固定事实OK"]], "expected_supporting_note_keys": ["d01"]}],
        "cross_space_canaries": {"s1": ["测试任务1"], "s2": ["任务A"]},
    }


def test_in_memory_runner_candidate_baseline_and_faults() -> None:
    ds = _mini_dataset()
    cand_rep = LifecycleEvalRunner(_FakeServer(mode="candidate"), variant="candidate", space_prefix="sim_c1", dataset=ds, sleep_fn=lambda _: None).run()
    assert cand_rep["summary"]["verdict"] == "PASS"

    base_rep = LifecycleEvalRunner(_FakeServer(mode="baseline"), variant="baseline", space_prefix="sim_b1", dataset=ds, sleep_fn=lambda _: None).run()
    assert base_rep["summary"]["verdict"] == "BASELINE_AVAILABLE_GATES_PASS"
    assert set(base_rep["summary"]["unavailable_gates"]) == {
        "G1_LIVE_CITATION_INTEGRITY",
        "G9_EVIDENCE_DERIVED_PROFILE",
        "G10_ASK_GROUNDED_QA_AND_ANTI_DECAY",
    }
    cmp_out = compare_reports(base_rep, cand_rep)
    assert cmp_out["candidate_verdict"] == "PASS"
    assert cmp_out["baseline_verdict"] == "BASELINE_AVAILABLE_GATES_PASS"

    for fault, expected_gate in (
        ("no_409", "G5_IDEMPOTENCY_AND_409_CONFLICT"),
        ("mutate_locked", "G3_LOCKED_CARD_PROTECTION"),
        ("silent_ambig", "G4_AMBIGUITY_NO_SILENT_CORRUPTION"),
        ("xspace_put", "G2_CROSS_SPACE_ISOLATION"),
    ):
        bad_rep = LifecycleEvalRunner(_FakeServer(mode="candidate", fault=fault), variant="candidate", space_prefix=f"sim_{fault}", dataset=ds, sleep_fn=lambda _: None).run()
        assert bad_rep["summary"]["verdict"] == "FAIL"
        assert expected_gate in bad_rep["summary"]["hard_failed"]


def test_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    manifest = repo_root / "docs/reports/m8-lifecycle/m8_freeze_manifest.json"
    if manifest.exists():
        res = verify_freeze_manifest(manifest, repo_root)
        assert res["ok"], f"Freeze hash mismatch: {res['mismatches']}"
