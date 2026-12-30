"""Offline unit, compatibility & counterexample tests for M8 Release suite (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_longitudinal.runner import LongitudinalEvalRunner
from eval.m8_release import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_release.cases import build_dataset
from eval.m8_release.runner import ReleaseEvalRunner, validate_release_dataset


def test_release_dataset_integrity_and_disjoint_from_all_6_prior() -> None:
    ds = build_dataset()
    counts = validate_release_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 5
    assert counts["forget_whole_ops"] >= 2
    assert counts["forget_substring_ops"] >= 1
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
    ):
        p = repo_root / prior_rel
        assert p.exists(), f"Missing prior dataset {prior_rel}"
        prior = json.loads(p.read_text(encoding="utf-8"))
        p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
        p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
        assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
        assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"

    exported = repo_root / "eval/m8_release/dataset_m8_release_zh.json"
    if exported.exists():
        assert json.loads(exported.read_text(encoding="utf-8")) == ds


def _resp(code: int, body: Any) -> HttpResponse:
    return HttpResponse(code, body, json.dumps(body, ensure_ascii=False), 1.0)


class _FakePutPendingClient:
    """In-memory mock client testing PUT->pending_review clean rollback, dirty rev-2 leak, lock breach, and completed PUT dead-rev1 check."""

    def __init__(self, *, leak_rev2: bool = False, mutate_locked: bool = False, put_completes: bool = False) -> None:
        self.leak_rev2 = leak_rev2
        self.mutate_locked = mutate_locked
        self.put_completes = put_completes
        self.seq = 0
        self.inboxes: dict[str, dict[str, Any]] = {}

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> HttpResponse:
        if method == "POST" and path == "/api/notes":
            self.seq += 1
            nid = f"note_{self.seq}"
            iid = f"inbox_{self.seq}"
            self.inboxes[iid] = {"status": "completed", "revision": 1, "sequence_no": self.seq, "review_reason": None}
            return _resp(202, {"inbox_id": iid, "note_id": nid, "sequence_no": self.seq, "revision": 1, "status": "accepted"})
        if method == "PUT" and path.startswith("/api/notes/"):
            self.seq += 1
            iid = f"inbox_{self.seq}"
            st = "completed" if self.put_completes else "pending_review"
            self.inboxes[iid] = {"status": st, "revision": 2, "sequence_no": self.seq, "review_reason": None if self.put_completes else "locked_target"}
            return _resp(202, {"inbox_id": iid, "revision": 2, "sequence_no": self.seq, "status": "accepted"})
        if method == "GET" and path.startswith("/api/writes/"):
            iid = path.rsplit("/", 1)[-1]
            return _resp(200, self.inboxes[iid])
        if method == "POST" and path.endswith("/manual"):
            return _resp(200, {"ok": True})
        if method == "GET" and path in ("/api/tasks", "/api/overview"):
            cards = [
                {
                    "memory_id": "m_lock",
                    "version": 1,
                    "status": "active",
                    "owner_id": "owner",
                    "task_status": "done" if self.mutate_locked else "todo",
                    "title": "布偶猫加强针",
                    "summary": "2027-05-20 仁心诊所",
                    "payload": {},
                    "evidences": [{"note_id": "note_1", "note_revision": 1}],
                },
                {
                    "memory_id": "m_seed",
                    "version": 1,
                    "status": "active",
                    "owner_id": "owner",
                    "title": "采购备忘",
                    "summary": "厨房抽纸",
                    "payload": {},
                    "evidences": [{"note_id": "note_2", "note_revision": 2 if self.leak_rev2 else 1}],
                },
            ]
            if path == "/api/tasks":
                return _resp(200, {"tasks": [cards[0]]})
            return _resp(200, {"notes": [], "memories": cards})
        if method == "GET" and path == "/api/profile":
            return _resp(200, {"items": [], "summary": "", "conflicts": []})
        if method == "GET" and path == "/api/ask":
            return _resp(
                200,
                {
                    "answer": "5月20日带布偶猫去仁心诊所。",
                    "has_sufficient_evidence": True,
                    "answer_citations": {
                        "memory_ids": ["m_lock"],
                        "note_ids": ["note_1"],
                        "sources": [{"note_id": "note_1", "note_revision": 1, "quote": "5月20日带布偶猫去仁心诊所。"}],
                    },
                    "fused_top_k": {"memory_ids": ["m_lock"], "note_ids": ["note_1"]},
                    "context": {"notes": [], "memories": []},
                },
            )
        return _resp(200, {})


def _run_put_pending_micro(*, leak_rev2: bool = False, mutate_locked: bool = False, put_completes: bool = False) -> dict[str, Any]:
    runner = ReleaseEvalRunner.__new__(ReleaseEvalRunner)
    assert isinstance(runner, LongitudinalEvalRunner)
    runner.client = _FakePutPendingClient(leak_rev2=leak_rev2, mutate_locked=mutate_locked, put_completes=put_completes)
    runner.variant = "candidate"
    runner.space_prefix = "m8rel_unit_test"
    runner.poll_timeout = 5.0
    runner.poll_interval = 0.01
    runner.sleep_fn = lambda _: None
    runner.dataset = {
        "protocol_version": PROTOCOL_VERSION,
        "dataset_name": "unit_micro",
        "spaces": ["s1"],
        "steps": [
            {"kind": "post_note", "note_key": "n1", "space_key": "s1", "user_id": "owner", "event_time": "2027-05-06T09:00:00+08:00", "idempotency_key": "k1", "content": "5月20日带布偶猫去仁心诊所。"},
            {"kind": "lock_card", "lock_id": "lk1", "space_key": "s1", "source_note_key": "n1", "text_any_of": ["布偶猫"]},
            {"kind": "post_note", "note_key": "n2", "space_key": "s1", "user_id": "owner", "event_time": "2027-05-07T09:00:00+08:00", "idempotency_key": "k2", "content": "采购备忘：厨房抽纸。"},
            {"kind": "put_note", "target_note_key": "n2", "space_key": "s1", "idempotency_key": "k3", "new_content": "取消5月20日布偶猫加强针。", "re_extract": True, "expect_pending_review": "yes", "mixed_role": "mixed_valid_plus_blocked_mutation"},
            {"kind": "checkpoint_locked_card", "lock_id": "lk1", "space_key": "s1", "conflicting_note_key": "n2", "must_keep_status": "todo", "must_keep_groups": [["布偶猫"]], "must_not_contain": ["动物园"]},
        ],
        "state_assertions": [],
        "profile_assertions": [],
        "ask_probes": [
            {
                "probe_id": "q_unit",
                "space_key": "s1",
                "dimension": "locked_card",
                "probe_role": "positive_recall",
                "temporal_scope": "current",
                "query": "布偶猫哪天去仁心诊所？",
                "top_k": 5,
                "expect_sufficient_evidence": True,
                "answer_required_groups": [["5月20"]],
                "answer_forbidden_tokens": [],
                "expected_supporting_note_keys": ["n1"],
                "forbidden_citation_note_keys": [],
            }
        ],
        "cross_space_canaries": {"s1": []},
    }
    runner.counts = {"total_synthetic_writes": 3}
    runner.space_map = {"s1": "m8rel_unit_test__s1"}
    from eval.m8_lifecycle_holdout.gates import RunLedger
    runner.ledger = RunLedger()
    runner.pending_inboxes = {}
    runner.post_meta = {}
    runner.locked_cards = {}
    runner.forget_targets = set()
    runner.mixed_blocked_keys = ["n2"]
    runner.put_pending_keys = set()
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
    return runner.run()


def test_put_pending_review_revision_safety_and_locked_guard() -> None:
    clean = _run_put_pending_micro(leak_rev2=False, mutate_locked=False)
    assert clean["protocol_version"] == PROTOCOL_VERSION
    assert clean["summary"]["hard_failed"] == []
    assert clean["summary"]["outcome_counts"]["pending_review_side_effects"] == 0
    assert clean["summary"]["outcome_counts"]["expected_pending_reviews"] == 1
    assert clean["summary"]["outcome_counts"]["unexpected_pending_reviews"] == 0
    assert clean["summary"]["mixed_salvage_diagnostics"]["mixed_blocked_mutation_controls"][0]["behavior"] == "atomic_pending_hold_clean"

    dirty_rev2 = _run_put_pending_micro(leak_rev2=True, mutate_locked=False)
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in dirty_rev2["summary"]["hard_failed"]
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in dirty_rev2["summary"]["hard_failed"]
    assert dirty_rev2["summary"]["outcome_counts"]["pending_review_side_effects"] >= 1

    mut_lock = _run_put_pending_micro(leak_rev2=False, mutate_locked=True)
    assert "G3_LOCKED_CARD_PROTECTION" in mut_lock["summary"]["hard_failed"]
    assert "G_HARD_FALSE_CLOSE_AND_CONTRADICTION" in mut_lock["summary"]["hard_failed"]

    stale_rev1_after_completed_put = _run_put_pending_micro(leak_rev2=False, mutate_locked=False, put_completes=True)
    assert "G7_CARD_EVIDENCE_LIVE_INTEGRITY" in stale_rev1_after_completed_put["summary"]["hard_failed"]


class _NoNetworkClient:
    """Strict non-network client that fails if any HTTP request is attempted."""

    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> HttpResponse:
        raise AssertionError(f"Unexpected network call during constructor test: {method} {path}")


def test_real_constructor_both_variants_no_network() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    ds_json = json.loads((repo_root / "eval/m8_release/dataset_m8_release_zh.json").read_text(encoding="utf-8"))
    for variant in ("baseline", "candidate"):
        for ds in (build_dataset(), ds_json):
            runner = ReleaseEvalRunner(
                _NoNetworkClient(),
                variant=variant,
                space_prefix=f"m8rel_ctor_{variant}",
                dataset=ds,
            )
            assert isinstance(runner, LongitudinalEvalRunner)
            assert runner.dataset["protocol_version"] == PROTOCOL_VERSION
            assert runner.counts["total_synthetic_writes"] == 39
            assert runner.counts["ask_probes"] == 27
            assert "h09" in runner.mixed_blocked_keys
            assert "h10" in runner.mixed_blocked_keys
            assert runner.space_map["rel_home"] == f"m8rel_ctor_{variant}__rel_home"


def test_release_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-release/m8_release_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
