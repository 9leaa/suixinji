"""Offline self-checks for m8_consistency: quotes, intervals, disjointness, 48-pair diagnostic, oracle."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any

from eval.m8_consistency.dataset_builder import DEFAULT_OUTPUT, build_consistency_dataset
from eval.m8_consistency.helpers import visible_text
from eval.m8_consistency.pair_diagnostic import compare_pair_diagnostics, score_pairs_from_redacted
from eval.m8_consistency.pairs_spec import PAIR_TYPES, build_pair_specs
from eval.m8_system.run_eval import main as m8_cli_main
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import score_run
from eval.m8_system.scorer_profile import _canonical_subject

REPO_ROOT = Path(__file__).resolve().parents[2]
BEFORE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年(?:之前|以前)")
RANGE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年至((?:19|20)\d{2})年期间")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "").casefold())


def test_schema_size_and_unchanged_cli_validate() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    assert ds == build_consistency_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 75 <= c["questions_total"] <= 100
    assert c["spaces"] == 4 and c["profile_checks"] >= 6
    assert m8_cli_main(["--validate-only", "--dataset", str(DEFAULT_OUTPUT)]) == 0


def test_full_literal_quotes_and_live_revisions() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    for sp in ds["spaces"]:
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        for m in sp["memories"]:
            assert m["evidences"]
            for e in m["evidences"]:
                n = nmap[e["note_id"]]
                assert int(e["note_revision"]) == int(n["revision"])
                q = str(e.get("quote") or "")
                assert q.strip()
                if not n.get("is_forgotten"):
                    assert q in visible_text(n), f"{m['memory_id']} non-substring quote"
        for v in sp["memory_versions"]:
            assert v["evidences"]
            for e in v["evidences"]:
                n = nmap[e["note_id"]]
                assert int(e["note_revision"]) == int(n["revision"])
                q = str(e.get("quote") or "")
                assert q.strip()
                if not n.get("is_forgotten"):
                    assert q in visible_text(n), f"{v['memory_id']} v{v['version']} non-substring quote"


def test_disjoint_from_all_four_prior_suites() -> None:
    cur = load_dataset(DEFAULT_OUTPUT)

    def _ids(d: dict[str, Any]) -> set[str]:
        return (
            {s["space_id"] for s in d["spaces"]}
            | {n["note_id"] for s in d["spaces"] for n in s["raw_notes"]}
            | {m["memory_id"] for s in d["spaces"] for m in s["memories"]}
            | {q["question_id"] for q in d["questions"]}
            | {p["profile_id"] for p in d["profile_checks"]}
        )

    def _texts(d: dict[str, Any]) -> set[str]:
        return {n["content"] for s in d["spaces"] for n in s["raw_notes"]} | {q["question"] for q in d["questions"]}

    def _third_parties(d: dict[str, Any]) -> set[str]:
        out: set[str] = set()
        for s in d["spaces"]:
            for m in s["memories"]:
                p = m.get("payload") or {}
                subj = _canonical_subject(p.get("assignee" if m["memory_type"] == "task" else "subject"))
                if subj != "user":
                    out.add(subj)
        return out

    c_ids, c_texts, c_people = _ids(cur), _texts(cur), _third_parties(cur)
    for rel in (
        "eval/m8_system/dataset_m8_system_zh.json",
        "eval/m8_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_final/dataset_m8_final_zh.json",
        "eval/m8_transfer/dataset_m8_transfer_zh.json",
    ):
        prior = load_dataset(REPO_ROOT / rel)
        assert c_ids.isdisjoint(_ids(prior)), f"ID overlap with {rel}"
        assert c_texts.isdisjoint(_texts(prior)), f"Text overlap with {rel}"
        assert c_people.isdisjoint(_third_parties(prior)), f"Subject overlap with {rel}"

    for rel in ("eval/m5_extraction/dataset_m5_zh.json", "eval/m5_extraction/dataset_m6_holdout_zh.json", "eval/m5_extraction/dataset_m7_holdout_zh.json"):
        mp = REPO_ROOT / rel
        if mp.exists():
            raw = mp.read_text(encoding="utf-8")
            assert all(t not in raw for t in c_texts)


def test_pairs_bijection_and_adversarial_asymmetry() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    all_qids = {q["question_id"] for q in ds["questions"]}
    pairs = build_pair_specs()
    assert len(pairs) == 48
    seen_pids: set[str] = set()
    covered_qids: list[str] = []
    for p in pairs:
        assert p["pair_type"] in PAIR_TYPES
        assert p["pair_id"] not in seen_pids
        seen_pids.add(p["pair_id"])
        assert p["a_qid"] != p["b_qid"]
        covered_qids.extend([p["a_qid"], p["b_qid"]])
    assert len(covered_qids) == len(set(covered_qids)) == len(all_qids)
    assert set(covered_qids) == all_qids

    # Adversarial check: passing ONLY side A of every pair yields 0% joint pass & 100% asymmetry
    only_a_redacted = []
    for p in pairs:
        only_a_redacted.append({"question_id": p["a_qid"], "qa_status": "available", "passed": True})
        only_a_redacted.append({"question_id": p["b_qid"], "qa_status": "available", "passed": False})
    diag_asym = score_pairs_from_redacted(only_a_redacted, pairs)
    assert diag_asym["pair_joint_pass_rate"]["value"] == 0.0
    assert diag_asym["single_side_asymmetry_rate"]["value"] == 1.0
    assert diag_asym["counts"]["only_a"] == 48

    # Absent QA capability marked unavailable, not fail
    unavail = [{"question_id": qid, "qa_status": "unavailable", "passed": None} for qid in all_qids]
    diag_un = score_pairs_from_redacted(unavail, pairs)
    assert diag_un["pair_joint_pass_rate"]["status"] == "unavailable"
    assert diag_un["counts"]["unavailable"] == 48


def test_intervals_gold_support_oracle_and_pair_compare() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    ref_now = datetime.fromisoformat(ds["as_of_reference"])
    smap = {s["space_id"]: s for s in ds["spaces"]}
    asks: dict[str, dict[str, Any]] = {}

    for q in ds["questions"]:
        sp = smap[q["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        vmap: dict[str, list[dict[str, Any]]] = {}
        for v in sp["memory_versions"]:
            vmap.setdefault(v["memory_id"], []).append(v)

        bm = BEFORE_YEAR_RE.search(q["question"])
        rm = RANGE_YEAR_RE.search(q["question"])
        if q["expect_abstain"]:
            if bm:
                cutoff = datetime.fromisoformat(f"{bm.group(1)}-01-01T00:00:00+08:00")
                assert all(datetime.fromisoformat(n["event_time"]) >= cutoff for n in sp["raw_notes"] if not n.get("is_forgotten"))
            asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
                "has_sufficient_evidence": False, "answer": "现有记录不足，无法确认。",
                "answer_citations": {"memory_ids": [], "note_ids": []},
                "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []},
            }}
            continue

        gold = q["gold"]
        mids = list(dict.fromkeys(mid for g in gold["evidence_groups"] for mid in g["memory_ids"]))
        nids = list(dict.fromkeys(nid for g in gold["evidence_groups"] for nid in g["note_ids"]))
        assert mids and nids
        if bm:
            cutoff = datetime.fromisoformat(f"{bm.group(1)}-01-01T00:00:00+08:00")
            for nid in nids:
                assert datetime.fromisoformat(nmap[nid]["event_time"]) < cutoff
        if rm:
            lo = datetime.fromisoformat(f"{rm.group(1)}-01-01T00:00:00+08:00")
            hi = datetime.fromisoformat(f"{rm.group(2)}-12-31T23:59:59+08:00")
            for nid in nids:
                assert lo <= datetime.fromisoformat(nmap[nid]["event_time"]) <= hi
            for mid in mids:
                assert datetime.fromisoformat(mmap[mid]["event_time"]) > hi

        note_blob = _norm(" ".join(visible_text(nmap[nid]) for nid in nids))
        parts = [visible_text(nmap[nid]) for nid in nids]
        for mid in mids:
            parts.extend([mmap[mid]["title"], mmap[mid]["summary"]])
            for v in vmap.get(mid, ()):
                parts.extend([v["title"], v["summary"]])
        full_blob = _norm(" ".join(parts))
        for fg in gold["required_fact_groups"]:
            assert any(_norm(t) in full_blob for t in fg["any_of"]), f"{q['question_id']} unsupported {fg}"
        for forb in gold.get("forbidden_contradictions") or ():
            assert _norm(forb) not in note_blob, f"{q['question_id']} forbidden token in gold notes"

        asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
            "has_sufficient_evidence": True, "answer": "。".join(visible_text(nmap[nid]) for nid in nids),
            "answer_citations": {"memory_ids": mids, "note_ids": nids},
            "fused_top_k": {"memory_ids": mids, "note_ids": nids},
            "citations": {"memory_ids": mids, "note_ids": nids},
        }}

    profs: dict[str, dict[str, Any]] = {}
    for p in ds["profile_checks"]:
        sp = smap[p["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        want_subj = _canonical_subject(p["subject"])
        items = []
        for mid in p["expected_memory_ids"]:
            m = mmap[mid]
            assert m["status"] == "active" and m["assertion_kind"] == "stated"
            assert m["memory_type"] in ("semantic", "preference")
            assert _canonical_subject(m["payload"].get("subject")) == want_subj
            assert any(not nmap[e["note_id"]].get("is_forgotten") for e in m["evidences"])
            if m["payload"].get("valid_until"):
                assert datetime.fromisoformat(m["payload"]["valid_until"]) > ref_now
            items.append({"memory_id": mid, "space_id": p["space_id"], "memory_type": m["memory_type"],
                          "title": m["title"], "summary": m["summary"], "payload": m["payload"]})
        profs[p["profile_id"]] = {"latency_ms": 1.0, "response": {
            "subject": p["subject"], "items": items, "summary": "。".join(i["summary"] for i in items),
        }}

    sc = score_run(ds, asks, profs, top_k=5, include_per_case=True)
    assert sc["retrieval"]["recall_at_1"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["denominator"] == 78
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 18
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0
    assert sc["profile"]["exact_clean_rate"]["denominator"] == 12
    assert sc["errors"]["total_errors"] == 0

    diag = score_pairs_from_redacted(sc["per_question_redacted"])
    assert diag["pair_joint_pass_rate"]["value"] == 1.0
    assert diag["pair_joint_pass_rate"]["denominator"] == 48
    diff = compare_pair_diagnostics(diag, diag)
    assert diff["pair_joint_pass_rate"]["delta"] == 0.0
