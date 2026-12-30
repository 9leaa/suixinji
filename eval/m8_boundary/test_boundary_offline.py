"""Offline self-checks for m8_boundary: quotes, narrative vs structured, intervals, disjointness, oracle."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any

from eval.m8_boundary.dataset_builder import DEFAULT_OUTPUT, build_boundary_dataset
from eval.m8_boundary.helpers import visible_text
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
    assert ds == build_boundary_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 80 <= c["questions_total"] <= 100
    assert c["spaces"] == 4 and c["profile_checks"] == 12
    assert m8_cli_main(["--validate-only", "--dataset", str(DEFAULT_OUTPUT)]) == 0


def test_full_literal_quotes_and_unique_canonical_keys() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    for sp in ds["spaces"]:
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        keys = [m["canonical_key"] for m in sp["memories"]]
        assert len(keys) == len(set(keys)), f"Duplicate canonical_key in {sp['space_id']}"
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


def test_disjoint_from_all_five_prior_suites_and_m5_m7() -> None:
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


def test_narrative_notes_unindexed_intervals_and_oracle_score() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    ref_now = datetime.fromisoformat(ds["as_of_reference"])
    smap = {s["space_id"]: s for s in ds["spaces"]}
    cited_by_mem = {
        s["space_id"]: {e["note_id"] for m in s["memories"] for e in m["evidences"]}
        | {e["note_id"] for v in s["memory_versions"] for e in v["evidences"]}
        for s in ds["spaces"]
    }
    narrative_only_qs = 0
    hybrid_qs = 0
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
        if "max_cited_memories" in gold:
            assert gold["max_cited_memories"] >= len(mids)
        if "max_cited_notes" in gold:
            assert gold["max_cited_notes"] >= len(nids)

        raw_only_groups = [g for g in groups if not g["memory_ids"] and g["note_ids"]]
        if raw_only_groups and not mids:
            narrative_only_qs += 1
        elif raw_only_groups and mids:
            hybrid_qs += 1
        for g in raw_only_groups:
            for nid in g["note_ids"]:
                assert nid not in cited_by_mem[q["space_id"]], f"Narrative note {nid} unexpectedly linked to a memory"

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

        # Build clause-faithful oracle answer from cited card quotes/summaries or raw-only notes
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
            assert any(_norm(t) in ans_norm for t in fg["any_of"]), f"{q['question_id']} unsupported {fg} in {ans_text!r}"
        for forb in gold.get("forbidden_contradictions") or ():
            assert _norm(forb) not in ans_norm, f"{q['question_id']} forbidden {forb!r} in oracle {ans_text!r}"

        asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
            "has_sufficient_evidence": True, "answer": ans_text,
            "answer_citations": {"memory_ids": mids, "note_ids": nids},
            "fused_top_k": {"memory_ids": mids, "note_ids": nids},
            "citations": {"memory_ids": mids, "note_ids": nids},
        }}

    assert narrative_only_qs == 8
    assert hybrid_qs == 1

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
        items = []
        for mid in p["expected_memory_ids"]:
            m = mmap[mid]
            items.append({"memory_id": mid, "space_id": p["space_id"], "memory_type": m["memory_type"],
                          "title": m["title"], "summary": m["summary"], "payload": m["payload"]})
        profs[p["profile_id"]] = {"latency_ms": 1.0, "response": {
            "subject": p["subject"], "items": items, "summary": "。".join(i["summary"] for i in items),
        }}

    sc = score_run(ds, asks, profs, top_k=5, include_per_case=True)
    assert sc["retrieval"]["recall_at_1"]["value"] == 1.0
    assert sc["retrieval"]["gold_coverage_top5"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["denominator"] == 71
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 19
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0
    assert sc["profile"]["exact_clean_rate"]["denominator"] == 12
    assert sc["errors"]["total_errors"] == 0


def test_boundary_invariants_and_adversarial_precision() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    smap = {s["space_id"]: s for s in ds["spaces"]}

    # Verify same-timestamp unresolved contradictions in S51 & S53
    for sid, subj in (("m8_sp_51", "岳峥"), ("m8_sp_53", "纪航宇")):
        cands = [
            m for m in smap[sid]["memories"]
            if m["status"] == "active" and m["assertion_kind"] == "stated"
            and m["payload"].get("subject") == subj and m["payload"].get("slot") == "workshop_city"
        ]
        assert len(cands) == 2
        assert cands[0]["event_time"] == cands[1]["event_time"]
        assert cands[0]["payload"]["value"] != cands[1]["payload"]["value"]

    # Verify ambiguous shared alias in S52 (2 distinct active subjects share exact live alias)
    s52_shared = [
        m["payload"]["subject"] for m in smap["m8_sp_52"]["memories"]
        if m["status"] == "active" and m["payload"].get("alias") == "老施"
    ]
    assert len(set(s52_shared)) == 2

    # Adversarial precision trap: citing an extra distractor card on a strict single-slot item triggers evidence_spam
    q0 = next(q for q in ds["questions"] if q["question_id"] == "m8_q501")
    sp51 = smap["m8_sp_51"]
    bad_resp = {
        "has_sufficient_evidence": True,
        "answer": "我现在日常居住在芜湖。",
        "answer_citations": {"memory_ids": ["m8_s51_m001", "m8_s51_m003"], "note_ids": ["m8_s51_n001"]},
        "fused_top_k": {"memory_ids": ["m8_s51_m001"], "note_ids": ["m8_s51_n001"]},
        "citations": {"memory_ids": ["m8_s51_m001"], "note_ids": ["m8_s51_n001"]},
    }
    mini_ds = {"spaces": [sp51], "questions": [q0], "profile_checks": []}
    bad_sc = score_run(mini_ds, {"m8_q501": {"latency_ms": 1.0, "response": bad_resp}}, {}, top_k=5)
    assert bad_sc["qa"]["strict_factual_correctness"]["value"] == 0.0
    assert bad_sc["qa"]["evidence_spam_rate"]["value"] == 1.0

