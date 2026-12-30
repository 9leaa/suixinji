"""Offline audits for M8 blind holdout: gold support, strict temporal bounds, zero overlap, oracle proof."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Any

from eval.m8_holdout.dataset_builder import DEFAULT_OUTPUT, build_holdout_dataset
from eval.m8_system.run_eval import main as m8_cli_main
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import score_run
from eval.m8_system.scorer_profile import _canonical_subject

REPO_ROOT = Path(__file__).resolve().parents[2]
BEFORE_YEAR_RE = re.compile(r"((?:19|20)\d{2})年(?:之前|以前)")


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s or "").casefold())


def _visible_note(n: dict[str, Any]) -> str:
    if n.get("is_forgotten"):
        return ""
    txt = str(n.get("content") or "")
    for sp in n.get("forgotten_spans") or ():
        txt = txt.replace(str(sp), "[REDACTED]")
    return txt


def test_schema_bounds_and_unchanged_cli_validate() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    assert ds == build_holdout_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    assert rep["ok"], rep["errors"]
    c = rep["counts"]
    assert 48 <= c["questions_total"] <= 56
    assert c["profile_checks"] >= 6
    assert c["spaces"] >= 2
    assert m8_cli_main(["--validate-only", "--dataset", str(DEFAULT_OUTPUT)]) == 0


def test_zero_overlap_with_phase_a_and_m5_m7() -> None:
    hold = load_dataset(DEFAULT_OUTPUT)
    phase_a = load_dataset(REPO_ROOT / "eval/m8_system/dataset_m8_system_zh.json")

    def _ids(d: dict[str, Any]) -> set[str]:
        return (
            {s["space_id"] for s in d["spaces"]}
            | {n["note_id"] for s in d["spaces"] for n in s["raw_notes"]}
            | {m["memory_id"] for s in d["spaces"] for m in s["memories"]}
            | {q["question_id"] for q in d["questions"]}
            | {p["profile_id"] for p in d["profile_checks"]}
        )

    assert _ids(hold).isdisjoint(_ids(phase_a))

    def _texts(d: dict[str, Any]) -> set[str]:
        return {n["content"] for s in d["spaces"] for n in s["raw_notes"]} | {q["question"] for q in d["questions"]}

    assert _texts(hold).isdisjoint(_texts(phase_a))

    def _third_parties(d: dict[str, Any]) -> set[str]:
        out: set[str] = set()
        for s in d["spaces"]:
            for m in s["memories"]:
                p = m.get("payload") or {}
                subj = _canonical_subject(p.get("assignee" if m["memory_type"] == "task" else "subject"))
                if subj != "user":
                    out.add(subj)
        return out

    assert _third_parties(hold).isdisjoint(_third_parties(phase_a))

    hold_texts = _texts(hold)
    for m_path in (
        REPO_ROOT / "eval/m5_extraction/dataset_m5_zh.json",
        REPO_ROOT / "eval/m5_extraction/dataset_m6_holdout_zh.json",
        REPO_ROOT / "eval/m5_extraction/dataset_m7_holdout_zh.json",
    ):
        if m_path.exists():
            raw = m_path.read_text(encoding="utf-8")
            assert all(t not in raw for t in hold_texts)


def test_every_gold_supported_and_strict_before_year_bounds() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    ref_now = datetime.fromisoformat(ds["as_of_reference"])
    smap = {s["space_id"]: s for s in ds["spaces"]}

    for q in ds["questions"]:
        sp = smap[q["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        vmap: dict[str, list[dict[str, Any]]] = {}
        for v in sp["memory_versions"]:
            vmap.setdefault(v["memory_id"], []).append(v)

        before_m = BEFORE_YEAR_RE.search(q["question"])
        if q["expect_abstain"]:
            if before_m:
                cutoff = datetime.fromisoformat(f"{before_m.group(1)}-01-01T00:00:00+08:00")
                # Ensure no non-forgotten note in this space predates the strict cutoff
                assert all(datetime.fromisoformat(n["event_time"]) >= cutoff for n in sp["raw_notes"] if not n.get("is_forgotten"))
            continue

        gold = q["gold"]
        gold_nids = [nid for g in gold["evidence_groups"] for nid in (g.get("note_ids") or ())]
        gold_mids = [mid for g in gold["evidence_groups"] for mid in (g.get("memory_ids") or ())]
        assert gold_nids and gold_mids

        # Strict exclusive 'before year Y' check: every gold note must have event_time < Y-01-01
        if before_m:
            cutoff = datetime.fromisoformat(f"{before_m.group(1)}-01-01T00:00:00+08:00")
            for nid in gold_nids:
                ev_dt = datetime.fromisoformat(nmap[nid]["event_time"])
                assert ev_dt < cutoff, f"{q['question_id']} gold note {nid} violates strict < {cutoff}"

        # Every required_fact_group must be grounded in the gold notes / gold memories / versions
        blob_parts = [_visible_note(nmap[nid]) for nid in gold_nids]
        for mid in gold_mids:
            m = mmap[mid]
            blob_parts.extend([m["title"], m["summary"]])
            for v in vmap.get(mid, ()):
                blob_parts.extend([v["title"], v["summary"]])
        blob = _norm(" ".join(blob_parts))
        for fg in gold["required_fact_groups"]:
            assert any(_norm(tok) in blob for tok in fg["any_of"]), f"{q['question_id']} unsupported fact group {fg}"

        # Gold notes themselves must not trigger forbidden_contradictions
        note_blob = _norm(" ".join(_visible_note(nmap[nid]) for nid in gold_nids))
        for forb in gold.get("forbidden_contradictions") or ():
            assert _norm(forb) not in note_blob, f"{q['question_id']} forbidden token {forb!r} inside gold notes"

    # Profile gold integrity: active, stated, live evidence, non-expired, matching subject
    for p in ds["profile_checks"]:
        sp = smap[p["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        want_subj = _canonical_subject(p["subject"])
        exp_texts: list[str] = []
        for mid in p["expected_memory_ids"]:
            m = mmap[mid]
            assert m["status"] == "active"
            assert m["assertion_kind"] == "stated"
            assert m["memory_type"] in ("semantic", "preference")
            assert _canonical_subject(m["payload"].get("subject")) == want_subj
            assert any(not nmap[e["note_id"]].get("is_forgotten") for e in m["evidences"])
            vu = m["payload"].get("valid_until")
            if vu:
                assert datetime.fromisoformat(vu) > ref_now
            exp_texts.extend([m["title"], m["summary"]])
        pblob = _norm(" ".join(exp_texts))
        for fg in p.get("required_summary_groups") or ():
            assert any(_norm(tok) in pblob for tok in fg["any_of"]), f"{p['profile_id']} unsupported summary fact"


def test_oracle_achieves_perfect_score_under_unchanged_scorer() -> None:
    ds = load_dataset(DEFAULT_OUTPUT)
    smap = {s["space_id"]: s for s in ds["spaces"]}
    asks: dict[str, dict[str, Any]] = {}
    for q in ds["questions"]:
        sp = smap[q["space_id"]]
        nmap = {n["note_id"]: n for n in sp["raw_notes"]}
        if q["expect_abstain"]:
            asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
                "has_sufficient_evidence": False, "answer": "现有记录不足，无法确认。",
                "answer_citations": {"memory_ids": [], "note_ids": []},
                "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []},
            }}
        else:
            mids = list(dict.fromkeys(mid for g in q["gold"]["evidence_groups"] for mid in g["memory_ids"]))
            nids = list(dict.fromkeys(nid for g in q["gold"]["evidence_groups"] for nid in g["note_ids"]))
            ans = "。".join(_visible_note(nmap[nid]) for nid in nids)
            asks[q["question_id"]] = {"latency_ms": 1.0, "response": {
                "has_sufficient_evidence": True, "answer": ans,
                "answer_citations": {"memory_ids": mids, "note_ids": nids},
                "fused_top_k": {"memory_ids": mids, "note_ids": nids},
                "citations": {"memory_ids": mids, "note_ids": nids},
            }}
    profs: dict[str, dict[str, Any]] = {}
    for p in ds["profile_checks"]:
        sp = smap[p["space_id"]]
        mmap = {m["memory_id"]: m for m in sp["memories"]}
        items = [{"memory_id": mid, "space_id": p["space_id"], "memory_type": mmap[mid]["memory_type"],
                  "title": mmap[mid]["title"], "summary": mmap[mid]["summary"], "payload": mmap[mid]["payload"]}
                 for mid in p["expected_memory_ids"]]
        profs[p["profile_id"]] = {"latency_ms": 1.0, "response": {
            "subject": p["subject"], "items": items, "summary": "。".join(i["summary"] for i in items),
        }}
    sc = score_run(ds, asks, profs, top_k=5)
    assert sc["retrieval"]["recall_at_1"]["value"] == 1.0
    assert sc["retrieval"]["gold_coverage_top5"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert sc["qa"]["strict_factual_correctness"]["denominator"] == 42
    assert sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert sc["abstention"]["strict_abstention_accuracy"]["denominator"] == 12
    assert sc["profile"]["exact_clean_rate"]["value"] == 1.0
    assert sc["profile"]["exact_clean_rate"]["denominator"] == 9
    assert sc["errors"]["total_errors"] == 0
