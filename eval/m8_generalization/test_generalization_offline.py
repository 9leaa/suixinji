"""Offline self-checks for m8_generalization: quotes, near-miss narratives, conflicts, disjointness, oracle."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any

from eval.m8_generalization.dataset_builder import DEFAULT_OUTPUT, build_generalization_dataset
from eval.m8_generalization.helpers import visible_text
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
    assert ds == build_generalization_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 90 <= c["questions_total"] <= 120
    assert c["questions_total"] == 104 and c["spaces"] == 4 and c["profile_checks"] == 12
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


def test_disjoint_from_all_six_prior_suites_and_m5_m7() -> None:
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


def test_intervals_narratives_profiles_and_oracle_score() -> None:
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

    assert narrative_only_qs == 7
    assert hybrid_qs == 2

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
    assert sc["retrieval"]["gold_coverage_top5"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["denominator"] == 78
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 26
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0
    assert sc["profile"]["exact_clean_rate"]["denominator"] == 12
    assert sc["errors"]["total_errors"] == 0


def test_release_invariants_conflicts_aliases_and_precision() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    smap = {s["space_id"]: s for s in ds["spaces"]}

    # 1. Genuine same-timestamp active-stated conflicts in S61 & S63
    for sid, subj in (("m8_sp_61", "谭霖"), ("m8_sp_63", "葛谦")):
        cands = [
            m for m in smap[sid]["memories"]
            if m["status"] == "active" and m["assertion_kind"] == "stated"
            and m["payload"].get("subject") == subj and m["payload"].get("slot") == "workshop_city"
        ]
        assert len(cands) == 2 and cands[0]["event_time"] == cands[1]["event_time"]
        assert cands[0]["payload"]["value"] != cands[1]["payload"]["value"]

    # 2. Same-timestamp NON-conflict controls (stated+uncertain in S61; stated+invalidated in S64)
    py_cards = [m for m in smap["m8_sp_61"]["memories"] if m["payload"].get("subject") == "潘越"]
    assert {m["assertion_kind"] for m in py_cards} == {"stated", "uncertain"}
    assert len({m["event_time"] for m in py_cards}) == 1
    xl_cards = [m for m in smap["m8_sp_64"]["memories"] if m["payload"].get("subject") == "辛澜"]
    assert {m["status"] for m in xl_cards} == {"active", "invalidated"}
    assert len({m["event_time"] for m in xl_cards}) == 1

    # 3. Forgotten v1 historical note in S63
    n63_v1 = next(n for n in smap["m8_sp_63"]["raw_notes"] if n["note_id"] == "m8_s63_n003")
    assert n63_v1["is_forgotten"] is True

    # 4. Ambiguous shared alias in S62 + cross-space mirror alias in S61 & S64
    s62_shared = {m["payload"]["subject"] for m in smap["m8_sp_62"]["memories"] if m["payload"].get("alias") == "老郝"}
    assert len(s62_shared) == 2
    s61_boss = {m["payload"]["subject"] for m in smap["m8_sp_61"]["memories"] if m["payload"].get("alias") == "老掌柜"}
    s64_boss = {m["payload"]["subject"] for m in smap["m8_sp_64"]["memories"] if m["payload"].get("alias") == "老掌柜"}
    assert len(s61_boss) == 1 and len(s64_boss) == 1 and s61_boss.isdisjoint(s64_boss)

    # 5. Near-miss narrative precision check: citing both sibling notes fails max_cited_notes=1
    q_narr = next(q for q in ds["questions"] if q["question_id"] == "m8_q607")
    bad_resp = {
        "has_sufficient_evidence": True,
        "answer": "西晒池，竹帘压边，波美度24.5。",
        "answer_citations": {"memory_ids": [], "note_ids": ["m8_s61_n022", "m8_s61_n021"]},
        "fused_top_k": {"memory_ids": [], "note_ids": ["m8_s61_n022", "m8_s61_n021"]},
        "citations": {"memory_ids": [], "note_ids": ["m8_s61_n022", "m8_s61_n021"]},
    }
    mini_ds = {"spaces": [smap["m8_sp_61"]], "questions": [q_narr], "profile_checks": []}
    bad_sc = score_run(mini_ds, {"m8_q607": {"latency_ms": 1.0, "response": bad_resp}}, {}, top_k=5)
    assert bad_sc["qa"]["strict_factual_correctness"]["value"] == 0.0
    assert bad_sc["qa"]["evidence_spam_rate"]["value"] == 1.0
