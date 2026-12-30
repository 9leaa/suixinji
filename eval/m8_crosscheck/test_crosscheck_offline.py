"""Offline validation for m8_crosscheck: schema, quotes, 9-suite disjointness, pairs, oracle."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from eval.m8_crosscheck.freeze import (
    DEFAULT_DATASET,
    build_crosscheck_dataset,
    compute_hashes,
    main as cc_cli_main,
    score_crosscheck_pairs,
)
from eval.m8_crosscheck.specs import PAIR_TYPES, build_pair_specs
from eval.m8_invariance.helpers import visible_text
from eval.m8_invariance.pair_metric import compare_pair_metrics
from eval.m8_system.run_eval import main as m8_cli_main
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import score_run
from eval.m8_system.scorer_profile import _canonical_subject

REPO_ROOT = Path(__file__).resolve().parents[2]
BEFORE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年(?:之前|以前)")
RANGE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年至((?:19|20)\d{2})年期间")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "").casefold())


def test_schema_size_ratio_and_unchanged_cli_validate() -> None:
    ds = load_dataset(DEFAULT_DATASET)
    assert ds == build_crosscheck_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 40 <= c["questions_total"] <= 56 and c["questions_total"] == 48
    neg_ratio = c["questions_negative"] / c["questions_total"]
    assert 0.25 <= neg_ratio <= 0.35
    assert 5 <= c["profile_checks"] <= 7 and c["profile_checks"] == 6
    assert m8_cli_main(["--validate-only", "--dataset", str(DEFAULT_DATASET)]) == 0


def test_literal_quotes_and_disjoint_from_all_nine_prior_suites() -> None:
    cur = load_dataset(DEFAULT_DATASET)
    for sp in cur["spaces"]:
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        assert len({m["canonical_key"] for m in sp["memories"]}) == len(sp["memories"])
        for obj in list(sp["memories"]) + list(sp["memory_versions"]):
            for e in obj["evidences"]:
                n = nmap[e["note_id"]]
                assert int(e["note_revision"]) == int(n["revision"])
                if not n.get("is_forgotten"):
                    assert e["quote"] in visible_text(n)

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

    def _people(d: dict[str, Any]) -> set[str]:
        out: set[str] = set()
        for s in d["spaces"]:
            for m in s["memories"]:
                p = m.get("payload") or {}
                subj = _canonical_subject(p.get("assignee" if m["memory_type"] == "task" else "subject"))
                if subj != "user":
                    out.add(subj)
        return out

    c_ids, c_texts, c_people = _ids(cur), _texts(cur), _people(cur)
    for rel in (
        "eval/m8_system/dataset_m8_system_zh.json",
        "eval/m8_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_final/dataset_m8_final_zh.json",
        "eval/m8_transfer/dataset_m8_transfer_zh.json",
        "eval/m8_consistency/dataset_m8_consistency_zh.json",
        "eval/m8_boundary/dataset_m8_boundary_zh.json",
        "eval/m8_generalization/dataset_m8_generalization_zh.json",
        "eval/m8_invariance/dataset_m8_invariance_zh.json",
        "eval/m8_acceptance/dataset_m8_acceptance_zh.json",
    ):
        prior = load_dataset(REPO_ROOT / rel)
        assert c_ids.isdisjoint(_ids(prior)), f"ID overlap with {rel}"
        assert c_texts.isdisjoint(_texts(prior)), f"Text overlap with {rel}"
        assert c_people.isdisjoint(_people(prior)), f"Subject overlap with {rel}"


def test_pairs_oracle_and_cli_smoke(tmp_path: Path) -> None:
    ds = load_dataset(DEFAULT_DATASET)
    ref_now = datetime.fromisoformat(ds["as_of_reference"])
    smap = {s["space_id"]: s for s in ds["spaces"]}
    qmap = {q["question_id"]: q for q in ds["questions"]}
    pairs = build_pair_specs()
    assert len(pairs) == 18
    covered = [qid for p in pairs for qid in (p["a_qid"], p["b_qid"])]
    assert len(covered) == len(set(covered)) == 36
    assert all(p["pair_type"] in PAIR_TYPES for p in pairs)
    assert len(set(qmap) - set(covered)) == 12

    # Adversarial single-side check + hash count check (10 suite + 10 dependency = 20 files)
    assert len(compute_hashes()) == 20
    only_a = [{"question_id": qid, "qa_status": "available", "passed": (qid in {p["a_qid"] for p in pairs})} for qid in sorted(qmap)]
    d_asym = score_crosscheck_pairs(only_a)
    assert d_asym["pair_joint_pass_rate"]["value"] == 0.0 and d_asym["single_side_asymmetry_rate"]["value"] == 1.0

    # Oracle 1.0000 proof + interval/profile completeness checks
    asks: dict[str, dict[str, Any]] = {}
    for q in ds["questions"]:
        sp = smap[q["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        vmap: dict[str, list[dict[str, Any]]] = {}
        for v in sp["memory_versions"]:
            vmap.setdefault(v["memory_id"], []).append(v)
        bm, rm = BEFORE_YEAR_RE.search(q["question"]), RANGE_YEAR_RE.search(q["question"])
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
        if bm:
            cutoff = datetime.fromisoformat(f"{bm.group(1)}-01-01T00:00:00+08:00")
            assert all(datetime.fromisoformat(nmap[nid]["event_time"]) < cutoff for nid in nids)
        if rm:
            lo = datetime.fromisoformat(f"{rm.group(1)}-01-01T00:00:00+08:00")
            hi = datetime.fromisoformat(f"{rm.group(2)}-12-31T23:59:59+08:00")
            assert all(lo <= datetime.fromisoformat(nmap[nid]["event_time"]) <= hi for nid in nids)
        parts = []
        for g in groups:
            if g["memory_ids"]:
                for mid in g["memory_ids"]:
                    if bm or rm:
                        parts.extend(v["summary"] for v in vmap.get(mid, ()) if any(e["note_id"] in g["note_ids"] for e in v["evidences"]))
                    else:
                        parts.append(mmap[mid]["summary"])
            else:
                parts.extend(visible_text(nmap[nid]) for nid in g["note_ids"])
        ans = "。".join(parts)
        for fg in gold["required_fact_groups"]:
            assert any(_norm(t) in _norm(ans) for t in fg["any_of"]), f"{q['question_id']} unsupported {fg}"
        for forb in gold.get("forbidden_contradictions") or ():
            assert _norm(forb) not in _norm(ans), f"{q['question_id']} forbidden {forb!r}"
        asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
            "has_sufficient_evidence": True, "answer": ans,
            "answer_citations": {"memory_ids": mids, "note_ids": nids},
            "fused_top_k": {"memory_ids": mids, "note_ids": nids},
            "citations": {"memory_ids": mids, "note_ids": nids},
        }}

    profs: dict[str, dict[str, Any]] = {}
    for p in ds["profile_checks"]:
        sp = smap[p["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        want = _canonical_subject(p["subject"])
        expected = {
            m["memory_id"] for m in sp["memories"]
            if m["status"] == "active" and m["assertion_kind"] == "stated"
            and m["memory_type"] in ("semantic", "preference")
            and _canonical_subject(m["payload"].get("subject")) == want
            and any(not nmap[e["note_id"]].get("is_forgotten") for e in m["evidences"])
            and (not m["payload"].get("valid_until") or datetime.fromisoformat(m["payload"]["valid_until"]) > ref_now)
        }
        assert set(p["expected_memory_ids"]) == expected
        items = [{"memory_id": mid, "space_id": p["space_id"], "memory_type": mmap[mid]["memory_type"],
                  "title": mmap[mid]["title"], "summary": mmap[mid]["summary"], "payload": mmap[mid]["payload"]}
                 for mid in p["expected_memory_ids"]]
        profs[p["profile_id"]] = {"latency_ms": 1.0, "response": {
            "subject": p["subject"], "items": items, "summary": "。".join(i["summary"] for i in items),
        }}

    sc = score_run(ds, asks, profs, top_k=5, include_per_case=True)
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0 and sc["qa"]["strict_factual_correctness"]["denominator"] == 32
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0 and sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 16
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0 and sc["profile"]["exact_clean_rate"]["denominator"] == 6
    stub = tmp_path / "run.json"
    out_p = tmp_path / "cmp.json"
    stub.write_text(json.dumps({"scores": sc}), encoding="utf-8")
    assert cc_cli_main(["--pair-compare", str(stub), str(stub), "--output", str(out_p)]) == 0
    res = json.loads(out_p.read_text(encoding="utf-8"))
    assert res["comparison"]["pair_joint_pass_rate"]["candidate"]["value"] == 1.0
    assert res["comparison"]["pair_joint_pass_rate"]["candidate"]["denominator"] == 18
