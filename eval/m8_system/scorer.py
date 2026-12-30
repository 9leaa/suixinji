"""Aggregate M8 whole-pipeline scorer with raw denominators, capability-absent accounting, and privacy redaction."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from eval.m8_system import PROTOCOL_VERSION
from eval.m8_system.scorer_profile import _canonical_subject, score_profile_item
from eval.m8_system.scorer_qa import score_qa_item
from eval.m8_system.scorer_retrieval import metric_ratio, percentile_nearest_rank, score_retrieval_item


def _build_fixture_index(dataset: dict[str, Any]) -> dict[str, Any]:
    space_mids: dict[str, set[str]] = {}
    space_nids: dict[str, set[str]] = {}
    space_forgotten_nids: dict[str, set[str]] = {}
    all_mids: set[str] = set()
    all_nids: set[str] = set()
    mem_subject_map: dict[str, str] = {}

    for sp in dataset.get("spaces") or ():
        sid = str(sp["space_id"])
        mids: set[str] = set()
        nids: set[str] = set()
        fnids: set[str] = set()
        for n in sp.get("raw_notes") or ():
            nid = str(n["note_id"])
            nids.add(nid)
            all_nids.add(nid)
            if bool(n.get("is_forgotten", False)):
                fnids.add(nid)
        for m in sp.get("memories") or ():
            mid = str(m["memory_id"])
            mids.add(mid)
            all_mids.add(mid)
            p = m.get("payload") or {}
            mtype = str(m.get("memory_type") or "")
            mem_subject_map[mid] = _canonical_subject(p.get("assignee" if mtype == "task" else "subject"))
        space_mids[sid] = mids
        space_nids[sid] = nids
        space_forgotten_nids[sid] = fnids

    return {
        "space_mids": space_mids,
        "space_nids": space_nids,
        "space_forgotten_nids": space_forgotten_nids,
        "all_mids": all_mids,
        "all_nids": all_nids,
        "mem_subject_map": mem_subject_map,
    }


def score_run(
    dataset: dict[str, Any],
    ask_records: dict[str, dict[str, Any]],
    profile_records: dict[str, dict[str, Any]],
    *,
    top_k: int = 5,
    include_per_case: bool = False,
) -> dict[str, Any]:
    """Score a complete run over all questions and profile checks.

    Privacy invariant: NEVER embeds benchmark question text, fixture content, or gold answers.
    """
    idx = _build_fixture_index(dataset)
    questions = list(dataset.get("questions") or ())
    profiles = list(dataset.get("profile_checks") or ())

    # Accumulators
    ask_latencies: list[float] = []
    ask_errors = 0
    ret_r1 = ret_r5 = ret_cov5 = ret_cov_ctx = ret_mrr = 0.0
    ret_all_cov5 = 0
    ret_den = 0
    ret_cross_leaks = 0

    qa_strict_ok = qa_facts_ok = qa_ev_ok = qa_contra = qa_spam = qa_false_abs = 0
    qa_ans_den = qa_ans_unavail = 0
    qa_cross_leaks = 0

    gate_neg_ok = gate_neg_den = gate_neg_unavail = 0
    strict_neg_ok = strict_neg_den = strict_neg_unavail = 0
    neg_contra = 0

    by_cat: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "ret_r5": 0, "ret_den": 0, "qa_ok": 0, "qa_den": 0, "qa_unavail": 0})
    per_question: list[dict[str, Any]] = []

    for q in questions:
        qid = str(q["question_id"])
        sid = str(q["space_id"])
        cat = str(q["category"])
        by_cat[cat]["total"] += 1
        rec = ask_records.get(qid) or {"error": "missing_record"}
        if isinstance(rec.get("latency_ms"), (int, float)):
            ask_latencies.append(float(rec["latency_ms"]))

        if rec.get("error") or not isinstance(rec.get("response"), dict):
            ask_errors += 1
            if include_per_case:
                per_question.append({"question_id": qid, "category": cat, "status": "error"})
            continue

        resp = rec["response"]
        r_res = score_retrieval_item(
            q, resp,
            space_mids=idx["space_mids"][sid], space_nids=idx["space_nids"][sid],
            all_mids=idx["all_mids"], all_nids=idx["all_nids"], top_k=top_k,
        )
        qa_res = score_qa_item(
            q, resp,
            space_mids=idx["space_mids"][sid], space_nids=idx["space_nids"][sid],
            forgotten_nids=idx["space_forgotten_nids"][sid],
            all_mids=idx["all_mids"], all_nids=idx["all_nids"],
        )
        if r_res["cross_space_leak"]:
            ret_cross_leaks += 1
        if qa_res.get("cross_space_leak"):
            qa_cross_leaks += 1

        if r_res["applicable"]:
            ret_den += 1
            ret_r1 += r_res["recall_at_1"]
            ret_r5 += r_res["recall_at_5"]
            ret_cov5 += r_res["gold_coverage_top5"]
            ret_cov_ctx += r_res["gold_coverage_context"]
            ret_mrr += r_res["mrr"]
            ret_all_cov5 += int(r_res["all_groups_covered_top5"])
            by_cat[cat]["ret_den"] += 1
            by_cat[cat]["ret_r5"] += int(r_res["recall_at_5"] >= 1.0)

        if q.get("expect_abstain"):
            if qa_res["gate_available"]:
                gate_neg_den += 1
                gate_neg_ok += int(qa_res["gate_abstained"] is True)
            else:
                gate_neg_unavail += 1
            if qa_res["qa_capability"] == "available":
                strict_neg_den += 1
                strict_neg_ok += int(qa_res["strict_abstain_correct"])
                neg_contra += int(qa_res["contradiction"])
                by_cat[cat]["qa_den"] += 1
                by_cat[cat]["qa_ok"] += int(qa_res["strict_abstain_correct"])
            else:
                strict_neg_unavail += 1
                by_cat[cat]["qa_unavail"] += 1
        else:
            if qa_res["qa_capability"] == "available":
                qa_ans_den += 1
                qa_strict_ok += int(qa_res["strict_correct"])
                qa_facts_ok += int(qa_res["facts_complete"])
                qa_ev_ok += int(qa_res["evidence_ok"])
                qa_contra += int(qa_res["contradiction"])
                qa_spam += int(qa_res["evidence_spam"])
                qa_false_abs += int(qa_res["false_abstain"])
                by_cat[cat]["qa_den"] += 1
                by_cat[cat]["qa_ok"] += int(qa_res["strict_correct"])
            else:
                qa_ans_unavail += 1
                by_cat[cat]["qa_unavail"] += 1

        if include_per_case:
            per_question.append({
                "question_id": qid,
                "category": cat,
                "retrieval": {k: r_res[k] for k in ("applicable", "recall_at_1", "recall_at_5", "gold_coverage_top5", "mrr", "cross_space_leak") if k in r_res},
                "qa_status": qa_res["qa_capability"],
                "passed": qa_res.get("strict_abstain_correct") if q.get("expect_abstain") else qa_res.get("strict_correct"),
            })

    # Profile aggregation
    prof_latencies: list[float] = []
    prof_errors = prof_unavail = prof_avail = 0
    prof_tp = prof_fp = prof_fn = 0
    prof_subj_leaks = prof_space_leaks = prof_forb_leaks = prof_sum_leaks = prof_any_leak_cases = prof_clean = 0
    prof_prec_sum = prof_rec_sum = 0.0
    prof_rec_den = 0
    per_profile: list[dict[str, Any]] = []

    for check in profiles:
        pid = str(check["profile_id"])
        sid = str(check["space_id"])
        rec = profile_records.get(pid) or {"error": "missing_record"}
        if isinstance(rec.get("latency_ms"), (int, float)):
            prof_latencies.append(float(rec["latency_ms"]))
        p_res = score_profile_item(
            check, rec,
            space_mids=idx["space_mids"][sid], all_mids=idx["all_mids"],
            mem_subject_map=idx["mem_subject_map"],
        )
        if p_res["status"] == "unavailable":
            prof_unavail += 1
        elif p_res["status"] == "error":
            prof_errors += 1
        else:
            prof_avail += 1
            prof_tp += p_res["tp"]
            prof_fp += p_res["fp"]
            prof_fn += p_res["fn"]
            prof_prec_sum += p_res["precision"]
            if p_res["recall"] is not None:
                prof_rec_sum += p_res["recall"]
                prof_rec_den += 1
            prof_subj_leaks += p_res["subject_leak_items"]
            prof_space_leaks += p_res["cross_space_leak_items"]
            prof_forb_leaks += p_res["forbidden_card_leak_items"]
            prof_sum_leaks += int(p_res["summary_leak"])
            prof_any_leak_cases += int(p_res["any_leak"])
            prof_clean += int(p_res["exact_clean"])
        if include_per_case:
            per_profile.append({"profile_id": pid, "status": p_res["status"], "exact_clean": p_res.get("exact_clean"), "any_leak": p_res.get("any_leak")})

    total_reqs = len(questions) + len(profiles)
    total_errors = ask_errors + prof_errors
    all_latencies = ask_latencies + prof_latencies

    result: dict[str, Any] = {
        "protocol_version": PROTOCOL_VERSION,
        "dataset": str(dataset.get("dataset") or ""),
        "top_k": top_k,
        "retrieval": {
            "recall_at_1": metric_ratio(ret_r1, ret_den),
            "recall_at_5": metric_ratio(ret_r5, ret_den),
            "gold_coverage_top5": metric_ratio(ret_cov5, ret_den),
            "all_gold_groups_covered_top5": metric_ratio(ret_all_cov5, ret_den),
            "gold_coverage_context": metric_ratio(ret_cov_ctx, ret_den),
            "mrr": metric_ratio(ret_mrr, ret_den),
            "cross_space_leak_cases": metric_ratio(ret_cross_leaks, len(questions) - ask_errors),
        },
        "qa": {
            "strict_factual_correctness": metric_ratio(qa_strict_ok, qa_ans_den, unavailable=qa_ans_unavail),
            "fact_completeness": metric_ratio(qa_facts_ok, qa_ans_den, unavailable=qa_ans_unavail),
            "evidence_grounded_clean": metric_ratio(qa_ev_ok, qa_ans_den, unavailable=qa_ans_unavail),
            "forbidden_contradiction_rate": metric_ratio(qa_contra, qa_ans_den, unavailable=qa_ans_unavail),
            "evidence_spam_rate": metric_ratio(qa_spam, qa_ans_den, unavailable=qa_ans_unavail),
            "false_abstention_rate": metric_ratio(qa_false_abs, qa_ans_den, unavailable=qa_ans_unavail),
            "cross_space_citation_leak_cases": metric_ratio(qa_cross_leaks, qa_ans_den + strict_neg_den, unavailable=qa_ans_unavail + strict_neg_unavail),
        },
        "abstention": {
            "gate_abstention_accuracy": metric_ratio(gate_neg_ok, gate_neg_den, unavailable=gate_neg_unavail),
            "strict_abstention_accuracy": metric_ratio(strict_neg_ok, strict_neg_den, unavailable=strict_neg_unavail),
            "negative_contradiction_rate": metric_ratio(neg_contra, strict_neg_den, unavailable=strict_neg_unavail),
        },
        "profile": {
            "micro_precision": metric_ratio(prof_tp, prof_tp + prof_fp, unavailable=prof_unavail),
            "micro_recall": metric_ratio(prof_tp, prof_tp + prof_fn, unavailable=prof_unavail),
            "macro_precision": metric_ratio(prof_prec_sum, prof_avail, unavailable=prof_unavail),
            "macro_recall": metric_ratio(prof_rec_sum, prof_rec_den, unavailable=prof_unavail),
            "exact_clean_rate": metric_ratio(prof_clean, prof_avail, unavailable=prof_unavail),
            "subject_leak_items": prof_subj_leaks if prof_avail else None,
            "cross_space_leak_items": prof_space_leaks if prof_avail else None,
            "forbidden_card_leak_items": prof_forb_leaks if prof_avail else None,
            "summary_leak_cases": metric_ratio(prof_sum_leaks, prof_avail, unavailable=prof_unavail),
            "any_leak_case_rate": metric_ratio(prof_any_leak_cases, prof_avail, unavailable=prof_unavail),
            "availability": {"available": prof_avail, "unavailable": prof_unavail, "errors": prof_errors, "total": len(profiles)},
        },
        "latency_ms": {
            "ask_p50": percentile_nearest_rank(ask_latencies, 50),
            "ask_p95": percentile_nearest_rank(ask_latencies, 95),
            "profile_p50": percentile_nearest_rank(prof_latencies, 50),
            "profile_p95": percentile_nearest_rank(prof_latencies, 95),
            "overall_p50": percentile_nearest_rank(all_latencies, 50),
            "overall_p95": percentile_nearest_rank(all_latencies, 95),
            "samples": {"ask": len(ask_latencies), "profile": len(prof_latencies), "overall": len(all_latencies)},
        },
        "errors": {
            "ask_errors": ask_errors,
            "profile_errors": prof_errors,
            "total_errors": total_errors,
            "error_rate": metric_ratio(total_errors, total_reqs),
        },
        "by_category": {
            cat: {
                "total": st["total"],
                "retrieval_recall_at_5": metric_ratio(st["ret_r5"], st["ret_den"]),
                "qa_strict_pass": metric_ratio(st["qa_ok"], st["qa_den"], unavailable=st["qa_unavail"]),
            }
            for cat, st in sorted(by_cat.items())
        },
    }
    if include_per_case:
        result["per_question_redacted"] = per_question
        result["per_profile_redacted"] = per_profile
    return result


def compare_runs(baseline_score: dict[str, Any], candidate_score: dict[str, Any]) -> dict[str, Any]:
    """Build a paired delta summary comparing baseline vs candidate without leaking private case text."""
    def _delta(sec: str, key: str) -> dict[str, Any]:
        b = (baseline_score.get(sec) or {}).get(key) or {}
        c = (candidate_score.get(sec) or {}).get(key) or {}
        bv, cv = b.get("value"), c.get("value")
        return {
            "baseline": b,
            "candidate": c,
            "delta": round(cv - bv, 4) if (isinstance(bv, (int, float)) and isinstance(cv, (int, float))) else None,
        }

    return {
        "protocol_version": PROTOCOL_VERSION,
        "dataset": candidate_score.get("dataset") or baseline_score.get("dataset"),
        "retrieval": {
            k: _delta("retrieval", k)
            for k in ("recall_at_1", "recall_at_5", "gold_coverage_top5", "gold_coverage_context", "mrr", "cross_space_leak_cases")
        },
        "qa": {
            k: _delta("qa", k)
            for k in ("strict_factual_correctness", "evidence_grounded_clean", "forbidden_contradiction_rate", "evidence_spam_rate", "false_abstention_rate")
        },
        "abstention": {
            k: _delta("abstention", k)
            for k in ("gate_abstention_accuracy", "strict_abstention_accuracy")
        },
        "profile": {
            k: _delta("profile", k)
            for k in ("micro_precision", "micro_recall", "macro_precision", "macro_recall", "any_leak_case_rate")
        },
        "latency_ms": {"baseline": baseline_score.get("latency_ms"), "candidate": candidate_score.get("latency_ms")},
        "errors": {"baseline": baseline_score.get("errors"), "candidate": candidate_score.get("errors")},
    }
