"""Offline self-checks for m8_invariance: constructor smoke, quotes, pairs, disjointness, oracle."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any

from eval.m8_invariance.dataset_builder import DEFAULT_OUTPUT, build_invariance_dataset
from eval.m8_invariance.helpers import visible_text
from eval.m8_invariance.pair_metric import compare_pair_metrics, score_pairs_from_redacted
from eval.m8_invariance.pairs_spec import METAMORPHIC_TYPES, build_pair_specs
from eval.m8_system.run_eval import main as m8_cli_main
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import score_run
from eval.m8_system.scorer_profile import _canonical_subject

REPO_ROOT = Path(__file__).resolve().parents[2]
BEFORE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年(?:之前|以前)")
RANGE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年至((?:19|20)\d{2})年期间")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "").casefold())


def test_constructor_smoke_schema_and_unchanged_cli_validate() -> None:
    built = build_invariance_dataset()
    ds = load_dataset(DEFAULT_OUTPUT)
    assert ds == built
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 60 <= c["questions_total"] <= 100
    assert c["questions_total"] == 80 and c["spaces"] == 3 and c["profile_checks"] == 8
    assert m8_cli_main(["--validate-only", "--dataset", str(DEFAULT_OUTPUT)]) == 0


def test_live_literal_contiguous_quotes_and_unique_keys() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    for sp in ds["spaces"]:
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        keys = [m["canonical_key"] for m in sp["memories"]]
        assert len(keys) == len(set(keys))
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


def test_disjoint_from_all_seven_prior_suites_and_m5_m7() -> None:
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
        "eval/m8_consistency/dataset_m8_consistency_zh.json",
        "eval/m8_boundary/dataset_m8_boundary_zh.json",
        "eval/m8_generalization/dataset_m8_generalization_zh.json",
    ):
        prior = load_dataset(REPO_ROOT / rel)
        assert c_ids.isdisjoint(_ids(prior)), f"ID overlap with {rel}"
        assert c_texts.isdisjoint(_texts(prior)), f"Text overlap with {rel}"
        assert c_people.isdisjoint(_third_parties(prior)), f"Subject overlap with {rel}"

    for rel in (
        "eval/m5_extraction/dataset_m5_zh.json",
        "eval/m5_extraction/dataset_m6_holdout_zh.json",
        "eval/m5_extraction/dataset_m7_holdout_zh.json",
    ):
        mp = REPO_ROOT / rel
        if mp.exists():
            raw = mp.read_text(encoding="utf-8")
            assert all(t not in raw for t in c_texts)


def test_metamorphic_pairs_bijection_and_adversarial_asymmetry() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    qmap = {q["question_id"]: q for q in ds["questions"]}
    pairs = build_pair_specs()
    assert len(pairs) == 32
    seen_pids: set[str] = set()
    covered: list[str] = []
    for p in pairs:
        assert p["pair_type"] in METAMORPHIC_TYPES
        assert p["pair_id"] not in seen_pids
        seen_pids.add(p["pair_id"])
        assert p["a_qid"] != p["b_qid"]
        assert qmap[p["a_qid"]]["space_id"] == p["space_id"] == qmap[p["b_qid"]]["space_id"]
        assert qmap[p["a_qid"]]["question"] != qmap[p["b_qid"]]["question"]
        covered.extend([p["a_qid"], p["b_qid"]])
    assert len(covered) == len(set(covered)) == 64
    standalone = set(qmap) - set(covered)
    assert len(standalone) == 16

    # Adversarial check: passing ONLY side A of every pair yields 0% joint pass & 100% asymmetry
    only_a = []
    for p in pairs:
        only_a.append({"question_id": p["a_qid"], "qa_status": "available", "passed": True})
        only_a.append({"question_id": p["b_qid"], "qa_status": "available", "passed": False})
    for qid in sorted(standalone):
        only_a.append({"question_id": qid, "qa_status": "available", "passed": True})
    diag = score_pairs_from_redacted(only_a, pairs)
    assert diag["pair_joint_pass_rate"]["value"] == 0.0
    assert diag["single_side_asymmetry_rate"]["value"] == 1.0
    assert diag["standalone_balance_pass_rate"]["value"] == 1.0
    assert diag["counts"]["only_a"] == 32

    # Absent QA capability marked unavailable, not failed
    unavail = [{"question_id": qid, "qa_status": "unavailable", "passed": None} for qid in qmap]
    diag_u = score_pairs_from_redacted(unavail, pairs)
    assert diag_u["pair_joint_pass_rate"]["status"] == "unavailable"
    assert diag_u["standalone_balance_pass_rate"]["status"] == "unavailable"


def test_intervals_profiles_oracle_and_pair_compare() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    ref_now = datetime.fromisoformat(ds["as_of_reference"])
    smap = {s["space_id"]: s for s in ds["spaces"]}
    cited_by_mem = {
        s["space_id"]: {e["note_id"] for m in s["memories"] for e in m["evidences"]}
        | {e["note_id"] for v in s["memory_versions"] for e in v["evidences"]}
        for s in ds["spaces"]
    }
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
        groups = gold["evidence_groups"]
        mids = list(dict.fromkeys(mid for g in groups for mid in g["memory_ids"]))
        nids = list(dict.fromkeys(nid for g in groups for nid in g["note_ids"]))
        assert mids or nids
        for g in groups:
            if not g["memory_ids"]:
                for nid in g["note_ids"]:
                    assert nid not in cited_by_mem[q["space_id"]]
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

        ans_parts: list[str] = []
        for g in groups:
            if g["memory_ids"]:
                for mid in g["memory_ids"]:
                    if bm or rm:
                        for v in vmap.get(mid, ()):
                            if any(e["note_id"] in g["note_ids"] for e in v["evidences"]):
                                ans_parts.append(v["summary"])
                    else:
                        ans_parts.append(mmap[mid]["summary"])
            else:
                for nid in g["note_ids"]:
                    ans_parts.append(visible_text(nmap[nid]))

        ans_text = "。".join(ans_parts)
        ans_norm = _norm(ans_text)
        for fg in gold["required_fact_groups"]:
            assert any(_norm(t) in ans_norm for t in fg["any_of"]), f"{q['question_id']} unsupported {fg}"
        for forb in gold.get("forbidden_contradictions") or ():
            assert _norm(forb) not in ans_norm, f"{q['question_id']} forbidden {forb!r} in oracle"

        asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
            "has_sufficient_evidence": True, "answer": ans_text,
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
        computed_expected = {
            m["memory_id"]
            for m in sp["memories"]
            if m["status"] == "active"
            and m["assertion_kind"] == "stated"
            and m["memory_type"] in ("semantic", "preference")
            and _canonical_subject(m["payload"].get("subject")) == want_subj
            and any(not nmap[e["note_id"]].get("is_forgotten") for e in m["evidences"])
            and (not m["payload"].get("valid_until") or datetime.fromisoformat(m["payload"]["valid_until"]) > ref_now)
        }
        assert set(p["expected_memory_ids"]) == computed_expected, f"{p['profile_id']} expected mismatch"
        items = [
            {"memory_id": mid, "space_id": p["space_id"], "memory_type": mmap[mid]["memory_type"],
             "title": mmap[mid]["title"], "summary": mmap[mid]["summary"], "payload": mmap[mid]["payload"]}
            for mid in p["expected_memory_ids"]
        ]
        profs[p["profile_id"]] = {"latency_ms": 1.0, "response": {
            "subject": p["subject"], "items": items, "summary": "。".join(i["summary"] for i in items),
        }}

    sc = score_run(ds, asks, profs, top_k=5, include_per_case=True)
    assert sc["retrieval"]["recall_at_1"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["denominator"] == 58
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 22
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0
    assert sc["profile"]["exact_clean_rate"]["denominator"] == 8
    assert sc["errors"]["total_errors"] == 0

    diag = score_pairs_from_redacted(sc["per_question_redacted"])
    assert diag["pair_joint_pass_rate"]["value"] == 1.0
    assert diag["pair_joint_pass_rate"]["denominator"] == 32
    assert diag["standalone_balance_pass_rate"]["value"] == 1.0
    assert diag["standalone_balance_pass_rate"]["denominator"] == 16
    diff = compare_pair_metrics(diag, diag)
    assert diff["pair_joint_pass_rate"]["delta"] == 0.0
    assert diff["gained_pairs"] == [] and diff["lost_pairs"] == []


def test_pair_metric_cli_and_hash_builder_smoke(tmp_path: Path) -> None:
    import json
    from eval.m8_invariance.freeze import compute_hashes
    from eval.m8_invariance.pair_metric import main as pair_cli_main

    hashes = compute_hashes()
    assert len(hashes) == 16
    assert all(len(v["sha256"]) == 64 for v in hashes.values())

    ds = load_dataset(DEFAULT_OUTPUT)
    stub = {"scores": {"per_question_redacted": [
        {"question_id": q["question_id"], "qa_status": "available", "passed": True}
        for q in ds["questions"]
    ]}}
    a_path, b_path, out_path = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "cmp.json"
    a_path.write_text(json.dumps(stub), encoding="utf-8")
    b_path.write_text(json.dumps(stub), encoding="utf-8")
    assert pair_cli_main(["--compare", str(a_path), str(b_path), "--output", str(out_path)]) == 0
    res = json.loads(out_path.read_text(encoding="utf-8"))
    assert res["comparison"]["pair_joint_pass_rate"]["candidate"]["value"] == 1.0
    assert res["comparison"]["pair_joint_pass_rate"]["candidate"]["denominator"] == 32
    assert res["comparison"]["standalone_balance_pass_rate"]["candidate"]["denominator"] == 16

