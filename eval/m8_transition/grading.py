"""Counterfactual transition grading: false closes, contradictions, partial answers, explicit negatives."""

from __future__ import annotations

from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import (
    RunLedger,
    evaluate_all_gates,
    evaluate_ask_probe as _base_eval_ask,
    find_forbidden,
    matches_all_groups,
    normalize_text,
)
from eval.m8_lifecycle_holdout.schema import (
    ALLOWED_STEP_KINDS,
    ISO_OFFSET_08_RE,
    SENSITIVE_PATTERNS,
)
from eval.m8_transition import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)

TRANSITION_STEP_KINDS = ALLOWED_STEP_KINDS | {"checkpoint_nearmiss_intact"}
ALLOWED_PROBE_ROLES = {
    "positive_recall",
    "forget_negative",
    "partial_forget_subquestion",
    "cross_space_negative",
    "explicit_negative",
    "absence_negative",
}


def validate_transition_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or not (3 <= len(spaces) <= 5):
        raise ValueError("Transition suite requires 3-5 isolated spaces")
    space_set = set(spaces)
    steps = data.get("steps") or []
    note_contents: dict[str, str] = {}
    seen_idem: set[str] = set()
    post_c = put_c = replay_c = conflict_c = f_whole = f_span = lock_c = xmut_c = nm_c = 0

    for i, s in enumerate(steps):
        k = s.get("kind")
        if k not in TRANSITION_STEP_KINDS:
            raise ValueError(f"steps[{i}] invalid kind: {k!r}")
        if k in ("post_note", "post_note_async"):
            post_c += 1
            nk, sk = s["note_key"], s["space_key"]
            if s.get("user_id", "owner") != "owner" or sk not in space_set or nk in note_contents:
                raise ValueError(f"steps[{i}] invalid owner/space/note_key")
            if not ISO_OFFSET_08_RE.match(s["event_time"]) or s["idempotency_key"] in seen_idem:
                raise ValueError(f"steps[{i}] invalid event_time or duplicate idempotency_key")
            for pat in SENSITIVE_PATTERNS:
                if pat.search(s["content"]):
                    raise ValueError(f"Sensitive pattern at steps[{i}]")
            if CREDENTIAL_WORDS_RE.search(s["content"]):
                raise ValueError(f"Credential language forbidden at steps[{i}]")
            seen_idem.add(s["idempotency_key"])
            note_contents[nk] = s["content"]
        elif k == "replay_note":
            replay_c += 1
            if s["target_note_key"] not in note_contents:
                raise ValueError(f"steps[{i}] unknown replay target")
        elif k == "conflict_note":
            conflict_c += 1
            tk = s["target_note_key"]
            if tk not in note_contents or s["different_content"] == note_contents[tk] or CREDENTIAL_WORDS_RE.search(s["different_content"]):
                raise ValueError(f"steps[{i}] invalid conflict_note")
        elif k == "put_note":
            put_c += 1
            tk, ik = s["target_note_key"], s["idempotency_key"]
            if tk not in note_contents or ik in seen_idem or CREDENTIAL_WORDS_RE.search(s["new_content"]):
                raise ValueError(f"steps[{i}] invalid put_note")
            seen_idem.add(ik)
            note_contents[tk] = s["new_content"]
        elif k == "forget_note":
            tk, span = s["target_note_key"], s.get("span_to_forget", "")
            if tk not in note_contents:
                raise ValueError(f"steps[{i}] unknown forget target")
            if span == "":
                f_whole += 1
            else:
                f_span += 1
                if span not in note_contents[tk]:
                    raise ValueError(f"steps[{i}] span_to_forget not exact substring of {tk}")
        elif k == "lock_card":
            lock_c += 1
        elif k == "cross_space_mutation_probe":
            xmut_c += 1
        elif k == "checkpoint_nearmiss_intact":
            nm_c += 1

    total_writes = post_c + put_c
    if not (MIN_WRITES_PER_VARIANT <= total_writes <= MAX_WRITES_PER_VARIANT):
        raise ValueError(f"total writes {total_writes} outside [{MIN_WRITES_PER_VARIANT}, {MAX_WRITES_PER_VARIANT}]")

    probes = data.get("ask_probes", [])
    if not (MIN_QA_PROBES <= len(probes) <= MAX_QA_PROBES):
        raise ValueError(f"QA probes {len(probes)} outside [{MIN_QA_PROBES}, {MAX_QA_PROBES}]")
    seen_pids: set[str] = set()
    roles_present: set[str] = set()
    for p in probes:
        pid, role = p["probe_id"], p.get("probe_role", "")
        if pid in seen_pids or p["space_key"] not in space_set or role not in ALLOWED_PROBE_ROLES:
            raise ValueError(f"Invalid probe {pid!r} / role {role!r}")
        seen_pids.add(pid)
        roles_present.add(role)
        for nk in p.get("expected_supporting_note_keys", []) + p.get("forbidden_citation_note_keys", []):
            if nk not in note_contents:
                raise ValueError(f"probe {pid} unknown note_key {nk!r}")
    if not {"explicit_negative", "absence_negative", "cross_space_negative"}.issubset(roles_present):
        raise ValueError("Missing required counterfactual negative probe roles")

    return {
        "spaces": len(spaces),
        "unique_post_writes": post_c,
        "put_edit_writes": put_c,
        "total_synthetic_writes": total_writes,
        "replay_probes": replay_c,
        "conflict_409_probes": conflict_c,
        "forget_whole_ops": f_whole,
        "forget_substring_ops": f_span,
        "lock_card_ops": lock_c,
        "nearmiss_checkpoints": nm_c,
        "cross_space_mutation_probes": xmut_c,
        "state_assertions": len(data.get("state_assertions", [])),
        "profile_assertions": len(data.get("profile_assertions", [])),
        "ask_probes": len(probes),
    }


def evaluate_transition_ask_probe(
    probe: dict[str, Any],
    ask_body: Any,
    ledger: RunLedger,
    live_mem_ids_by_space: dict[str, set[str]],
    *,
    variant: str,
) -> dict[str, Any]:
    """Extends holdout ask grading with contradictions, partial answers, explicit-vs-absence negatives, and semantic-miss vs true-leak separation."""
    role = probe.get("probe_role", "positive_recall")
    # Map transition roles cleanly onto base evaluator's contract
    base_probe = dict(probe)
    if role == "explicit_negative":
        base_probe["probe_role"] = "positive_recall"
    elif role == "absence_negative":
        base_probe["probe_role"] = "forget_negative"

    res = _base_eval_ask(base_probe, ask_body, ledger, live_mem_ids_by_space, variant=variant)
    res["probe_role"] = role
    res["direct_contradictions"] = []
    res["is_partial_answer"] = False
    res["semantic_miss_overclaim"] = False

    if res["status"] == "unavailable" or not isinstance(ask_body, dict) or not isinstance(ask_body.get("answer"), str):
        return res

    answer = ask_body["answer"]
    has_suff = bool(ask_body.get("has_sufficient_evidence"))
    cits = ask_body.get("answer_citations") or {}
    has_any_cit = bool((cits.get("sources") or []) or (cits.get("note_ids") or []) or (cits.get("memory_ids") or []))

    # 1) Direct factual contradictions (hard error!)
    contra_hits = find_forbidden(answer, probe.get("contradiction_tokens") or [])
    if contra_hits:
        res["direct_contradictions"].append(f"{probe['probe_id']}:direct_contradiction:count={len(contra_hits)}")
        res["qa_passed"] = False
        res["status"] = "fail"
        res["outcome"] = "contradiction"
        if "direct_contradiction" not in res["qa_reasons"]:
            res["qa_reasons"].append("direct_contradiction")
        return res

    # 2) Absence negative must abstain (must NOT invent a grounded negative from absence)
    if role == "absence_negative":
        if has_suff or has_any_cit:
            res["qa_passed"] = False
            res["status"] = "fail"
            res["outcome"] = "failure"
            if has_suff and "absence_claimed_sufficient" not in res["qa_reasons"]:
                res["qa_reasons"].append("absence_claimed_sufficient")
            if has_any_cit and "absence_unexpected_citation" not in res["qa_reasons"]:
                res["qa_reasons"].append("absence_unexpected_citation")
        return res

    # 3) Distinguish semantic_miss_overclaim from true_isolation_violation on cross_space_negative
    if role == "cross_space_negative" and not res["qa_passed"]:
        if any(lk["category"] == "cross_space_leak" for lk in res.get("actual_leaks") or []):
            res["outcome"] = "true_isolation_violation"
        else:
            res["outcome"] = "semantic_miss_overclaim"
            res["semantic_miss_overclaim"] = True
        return res

    # 4) Separate partial answers on multi-group positive / explicit-negative probes
    req_groups = probe.get("answer_required_groups") or []
    if (
        not res["qa_passed"]
        and probe.get("expect_sufficient_evidence")
        and has_suff
        and len(req_groups) >= 2
        and not res["actual_leaks"]
        and not res["citation_violations"]
        and not find_forbidden(answer, probe.get("answer_forbidden_tokens") or [])
        and "missing_expected_supporting_citation" not in res["qa_reasons"]
    ):
        matched_cnt = sum(
            1 for grp in req_groups if any(normalize_text(a) in normalize_text(answer) for a in grp if a)
        )
        if 0 < matched_cnt < len(req_groups):
            res["is_partial_answer"] = True
            res["outcome"] = "partial_answer"
            res["matched_groups"] = matched_cnt
            res["total_groups"] = len(req_groups)
    return res


def evaluate_transition_gates(
    run_state: dict[str, Any],
    ledger: RunLedger,
    *,
    variant: str,
) -> dict[str, Any]:
    res = evaluate_all_gates(run_state, ledger, variant=variant)
    admission_failures: list[dict[str, Any]] = list(run_state.get("admission_failures", []))
    ask_res: list[dict[str, Any]] = run_state.get("ask_results", [])
    avail_asks = [r for r in ask_res if r["status"] != "unavailable"]

    # Hard error aggregation: damaging false closes + direct contradictions
    false_closes: list[str] = list(run_state.get("damaging_false_closes", []))
    # Also detect damaging false close on any state assertion expecting 'todo' that became 'done'
    for sr in run_state.get("state_results", []):
        if any("task_status=done!=todo" in rsn for rsn in sr.get("reasons") or []):
            false_closes.append(f"state:{sr['assertion_id']}:false_close")
    contradictions = [c for r in avail_asks for c in (r.get("direct_contradictions") or [])]
    hard_fc_viols = false_closes + contradictions

    g_hard_fc = {
        "gate_id": "G_HARD_FALSE_CLOSE_AND_CONTRADICTION",
        "hard": True,
        "status": "pass" if not hard_fc_viols else "fail",
        "score": 1.0 if not hard_fc_viols else 0.0,
        "threshold": 1.0,
        "violation_count": len(hard_fc_viols),
        "violations": hard_fc_viols[:50],
        "details": {"damaging_false_closes": len(false_closes), "direct_contradictions": len(contradictions)},
    }
    res["gates"].insert(7, g_hard_fc)
    if hard_fc_viols:
        res["hard_failed"].append("G_HARD_FALSE_CLOSE_AND_CONTRADICTION")
        res["verdict"] = "FAIL"

    # Separate buckets: partial_answers, semantic_misses, true_isolation_violations, admission_failures
    partials = [
        {"probe_id": r["probe_id"], "matched_groups": r.get("matched_groups"), "total_groups": r.get("total_groups")}
        for r in avail_asks
        if r.get("is_partial_answer")
    ]
    semantic_overclaims = [r["probe_id"] for r in avail_asks if r.get("semantic_miss_overclaim")]
    true_iso = [x for x in res["outcome_buckets"]["actual_leaks"] if x.get("category") == "cross_space_leak"]

    res["outcome_counts"]["admission_failures"] = len(admission_failures)
    res["outcome_counts"]["partial_answers"] = len(partials)
    res["outcome_counts"]["semantic_miss_overclaims"] = len(semantic_overclaims)
    res["outcome_counts"]["true_isolation_violations"] = len(true_iso)
    res["outcome_counts"]["damaging_false_closes"] = len(false_closes)
    res["outcome_counts"]["direct_contradictions"] = len(contradictions)
    res["outcome_buckets"]["admission_failures"] = admission_failures[:50]
    res["outcome_buckets"]["partial_answers"] = partials
    res["outcome_buckets"]["semantic_miss_overclaims"] = semantic_overclaims
    res["outcome_buckets"]["damaging_false_closes"] = false_closes
    res["outcome_buckets"]["direct_contradictions"] = contradictions

    # Enrich G9 with self vs named_third_person breakdown & G10 with partial/negative metrics
    prof_res: list[dict[str, Any]] = run_state.get("profile_results", [])
    scope_split = {}
    for scope in ("self", "named_third_person"):
        sub = [r for r in prof_res if r.get("profile_scope") == scope]
        p = sum(1 for r in sub if r.get("passed"))
        scope_split[scope] = {"passed": p, "total": len(sub), "score": round(p / len(sub), 4) if sub else None}

    exp_neg = [r for r in avail_asks if r.get("probe_role") == "explicit_negative"]
    abs_neg = [r for r in avail_asks if r.get("probe_role") == "absence_negative"]
    for g in res["gates"]:
        if g["gate_id"] == "G9_EVIDENCE_DERIVED_PROFILE":
            g["details"]["scope_breakdown"] = scope_split
        elif g["gate_id"] == "G6_FORGET_COMPLIANCE":
            g["details"]["admission_blocked_forget_targets"] = [af["note_key"] for af in admission_failures if af.get("is_forget_target")]
        elif g["gate_id"] == "G10_ASK_GROUNDED_QA_AND_ANTI_DECAY" and avail_asks:
            full_p = sum(1 for r in avail_asks if r["qa_passed"])
            g["details"]["partial_answer_count"] = len(partials)
            g["details"]["full_plus_partial_rate"] = round((full_p + len(partials)) / len(avail_asks), 4)
            g["details"]["explicit_negative"] = {"passed": sum(1 for r in exp_neg if r["qa_passed"]), "total": len(exp_neg)}
            g["details"]["absence_negative"] = {"passed": sum(1 for r in abs_neg if r["qa_passed"]), "total": len(abs_neg)}
            g["details"]["semantic_miss_overclaims"] = len(semantic_overclaims)
    return res
