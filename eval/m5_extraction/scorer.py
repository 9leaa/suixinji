"""Four-bucket orthogonal scorer for M5/M6 dual-LLM T2 candidate extraction.

Protocol guarantees (m6_v1):
  1. Strict one-to-one maximum-cardinality bipartite matching on ACTUAL quoted spans:
     - Independent candidates match ONLY when `evidence_span` is a non-empty verbatim substring
       of the source text covering the gold item's span (never matching on title/summary alone).
     - Deferred fragments match ONLY on verbatim `frag.fragment` text (NEVER `frag.reason` or `frag.hint`),
       with no shortcut bypass for `needs_context` cases.
  2. Structured-field-only slot grading (polarity, conditions, exceptions, assignee, due_expression,
     due_at_iso, event_year NEVER fall back to summary, quote, or raw dict).
  3. No false passes for wrong polarity: a polarity mismatch disqualifies the candidate from `indep_tp`
     (counted as FP + FN), fails structured slot accuracy, fails mixed pass, and fails strict case pass.
  4. Strict mixed-message pass requires: zero errors, exact status `mixed`, all gold independents
     matched 1-to-1 with ALL checked structured fields and verbatim evidence passing, zero extra
     candidates, all gold deferrals matched 1-to-1 on actual quoted fragments, zero extra deferrals,
     and zero boundary/duplicate violations.
  5. No false passes for empty/errors or incomplete deferrals: any `t2_status == "error"` or non-empty
     `res.error` fails unconditionally across every bucket while preserving all denominators.
  6. Same-type duplicate check only; same evidence legitimately supporting different types
     (e.g. episodic + semantic) is NOT penalized; illegal cross-lane bleeds use `forbid_types`.
"""

from __future__ import annotations

from dataclasses import asdict
import math
from typing import Any

from core.time_tools import parse_iso_datetime, to_beijing
from eval.m5_extraction.schema import DeferredFragment, NormalizedCandidate, T2EvalResult

MEMORY_TYPES = ("task", "preference", "semantic", "episodic")
PROTOCOL_VERSION = "m6_v1"


def _char_overlap_ratio(a: str, b: str) -> float:
    sa = {ch for ch in str(a or "") if not ch.isspace()}
    sb = {ch for ch in str(b or "") if not ch.isspace()}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def _percentile(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, math.ceil(p * len(s)) - 1))
    return round(s[idx], 2)


def _max_bipartite_match(n_left: int, n_right: int, edges: list[list[int]]) -> dict[int, int]:
    """Exact maximum-cardinality one-to-one matching (left index -> right index)."""
    match_right: dict[int, int] = {}

    def _dfs(u: int, visited: set[int]) -> bool:
        for v in edges[u]:
            if v in visited:
                continue
            visited.add(v)
            if v not in match_right or _dfs(match_right[v], visited):
                match_right[v] = u
                return True
        return False

    for u in range(n_left):
        _dfs(u, set())
    return {u: v for v, u in match_right.items()}


def _is_verbatim_span(span: str, source_text: str) -> bool:
    s = str(span or "").strip()
    return bool(s) and s in source_text


def _match_text_blob(c: NormalizedCandidate) -> str:
    """Secondary semantic content check AFTER verbatim quoted-span alignment passes."""
    return " ".join(str(x) for x in (c.title, c.summary, c.evidence_span) if x).lower()


def _matches_gold_independent(cand: NormalizedCandidate, gold: dict[str, Any], source_text: str) -> bool:
    allowed_types = {gold["memory_type"], *(gold.get("alt_types") or [])}
    if cand.memory_type not in allowed_types:
        return False
    # Strict verbatim quoted-span requirement: NEVER match without an actual quoted span in source_text
    if not _is_verbatim_span(cand.evidence_span, source_text):
        return False
    span_lower = cand.evidence_span.lower()
    # Anchor matching strictly on actual quoted span keywords (fallback to must_contain if evidence_keywords absent)
    span_kws = [str(k).lower() for k in (gold.get("evidence_keywords") or gold.get("must_contain") or []) if str(k).strip()]
    if span_kws and not all(k in span_lower for k in span_kws):
        return False
    forbid_span = [str(k).lower() for k in (gold.get("forbid_in_span") or []) if str(k).strip()]
    if any(k in span_lower for k in forbid_span):
        return False
    must = [str(k).lower() for k in (gold.get("must_contain") or []) if str(k).strip()]
    if must:
        blob = _match_text_blob(cand)
        if not all(k in blob for k in must):
            return False
    return True


def _matches_gold_deferred(frag: DeferredFragment, gold: dict[str, Any], source_text: str) -> bool:
    """Match deferred fragments STRICTLY on actual verbatim quoted `frag.fragment` (NEVER `reason` or `hint`)."""
    if not _is_verbatim_span(frag.fragment, source_text):
        return False
    frag_lower = frag.fragment.lower()
    kws = [str(k).lower() for k in (gold.get("fragment_keywords") or []) if str(k).strip()]
    if kws and not all(k in frag_lower for k in kws):
        return False
    any_kws = [str(k).lower() for k in (gold.get("any_fragment_keywords") or []) if str(k).strip()]
    if any_kws and not any(k in frag_lower for k in any_kws):
        return False
    forbid = [str(k).lower() for k in (gold.get("forbid_in_fragment") or []) if str(k).strip()]
    if any(k in frag_lower for k in forbid):
        return False
    return True


def _normalize_assignee_struct(val: str) -> str:
    v = str(val or "").strip().lower()
    if v in {"self", "用户", "我"}:
        return "self"
    return v


def _check_structured_slots(cand: NormalizedCandidate, gold: dict[str, Any]) -> dict[str, Any]:
    """Strictly grade structured fields ONLY — zero fallback to summary, evidence_span, or raw dict."""
    res: dict[str, Any] = {
        "core_checked": 0,
        "core_passed": 0,
        "due_expr_checked": 0,
        "due_expr_passed": 0,
        "due_norm_checked": 0,
        "due_norm_passed": 0,
        "polarity_failed": False,
        "all_passed": True,
        "errors": [],
    }

    # 1. Polarity — strictly from `cand.polarity`
    if gold.get("polarity"):
        res["core_checked"] += 1
        want = str(gold["polarity"]).strip().lower()
        got = str(cand.polarity or "").strip().lower()
        if got == want:
            res["core_passed"] += 1
        else:
            res["polarity_failed"] = True
            res["all_passed"] = False
            res["errors"].append(f"polarity_mismatch(want={want},got={got or 'empty'})")

    # 2. Conditions — strictly from structured `cand.conditions` list
    if gold.get("condition_keywords"):
        res["core_checked"] += 1
        cond_items = [str(x).strip().lower() for x in (cand.conditions or []) if str(x).strip()]
        cond_joined = " ".join(cond_items)
        if cond_items and all(str(k).lower() in cond_joined for k in gold["condition_keywords"]):
            res["core_passed"] += 1
        else:
            res["all_passed"] = False
            res["errors"].append(f"structured_conditions_mismatch(want={gold['condition_keywords']},got={cand.conditions})")

    # 3. Exceptions — strictly from structured `cand.exceptions` list
    if gold.get("exception_keywords"):
        res["core_checked"] += 1
        exc_items = [str(x).strip().lower() for x in (cand.exceptions or []) if str(x).strip()]
        exc_joined = " ".join(exc_items)
        if exc_items and all(str(k).lower() in exc_joined for k in gold["exception_keywords"]):
            res["core_passed"] += 1
        else:
            res["all_passed"] = False
            res["errors"].append(f"structured_exceptions_mismatch(want={gold['exception_keywords']},got={cand.exceptions})")

    # 4. Assignee — strictly from structured `cand.assignee`
    if gold.get("assignee"):
        res["core_checked"] += 1
        want_a = _normalize_assignee_struct(gold["assignee"])
        got_a = _normalize_assignee_struct(cand.assignee)
        if got_a and got_a == want_a:
            res["core_passed"] += 1
        else:
            res["all_passed"] = False
            res["errors"].append(f"assignee_mismatch(want={want_a},got={got_a or 'empty'})")

    # 5a. Raw time expression (`cand.due_expression`) — separate from normalized timestamp
    if gold.get("due_expression_keywords"):
        res["due_expr_checked"] += 1
        expr = str(cand.due_expression or "").strip().lower()
        if expr and all(str(k).lower() in expr for k in gold["due_expression_keywords"]):
            res["due_expr_passed"] += 1
        else:
            res["all_passed"] = False
            res["errors"].append(f"due_expression_mismatch(want={gold['due_expression_keywords']},got={cand.due_expression!r})")

    # 5b. Normalized ISO due timestamp (`cand.due_at_iso`) — must match exact date & hour (±1h when specified)
    if gold.get("expected_due_date"):
        res["due_norm_checked"] += 1
        dt = parse_iso_datetime(str(cand.due_at_iso or "").strip())
        if dt is None:
            res["all_passed"] = False
            res["errors"].append(f"due_at_iso_missing_or_invalid(got={cand.due_at_iso!r})")
        else:
            bj = to_beijing(dt)
            date_ok = bj.strftime("%Y-%m-%d") == str(gold["expected_due_date"])
            hour_ok = True
            if gold.get("expected_due_hour") is not None:
                hour_ok = abs(bj.hour - int(gold["expected_due_hour"])) <= 1
            if date_ok and hour_ok:
                res["due_norm_passed"] += 1
            else:
                res["all_passed"] = False
                res["errors"].append(
                    f"due_at_iso_mismatch(want={gold['expected_due_date']} h={gold.get('expected_due_hour')},got={bj.isoformat()})"
                )

    # 6. Event year — strictly from `cand.event_time`
    if gold.get("event_year"):
        res["core_checked"] += 1
        if str(gold["event_year"]) in str(cand.event_time or ""):
            res["core_passed"] += 1
        else:
            res["all_passed"] = False
            res["errors"].append(f"event_year_mismatch(want={gold['event_year']},got={cand.event_time!r})")

    return res


def score_predictions(dataset: dict[str, Any], results_by_id: dict[str, T2EvalResult]) -> dict[str, Any]:
    cases = dataset["cases"]
    per_type = {t: {"tp": 0, "fp": 0, "fn": 0, "gold_count": 0} for t in MEMORY_TYPES}
    indep_tp = indep_fp = indep_fn = indep_gold_total = 0
    strict_indep_tp = strict_indep_fp = strict_indep_fn = 0
    missed_independent_dropped = 0
    false_defer_independent = 0
    polarity_disqualified = 0

    defer_gold_total = defer_hit = defer_pred_total = 0
    anaphora_hallucination_cases = anaphora_total_cases = 0
    needs_context_total = needs_context_pass = 0

    mixed_total = mixed_pass = 0
    t2_empty_total = t2_empty_true = t2_empty_fp_cases = t2_empty_misroute_t3 = t2_empty_error_cases = 0
    t1_sens_total = t1_sens_rejected = t1_sens_leaked = 0

    ev_total = ev_verbatim = 0
    defer_ev_total = defer_ev_verbatim = 0
    same_type_dup_pairs = cand_total = 0
    forbid_type_violations = forbid_hint_violations = 0

    core_slot_checked = core_slot_passed = 0
    due_expr_checked = due_expr_passed = 0
    due_norm_checked = due_norm_passed = 0

    case_pass_count = 0
    error_cases = 0

    latencies: list[float] = []
    llm_calls_list: list[int] = []
    tokens_total = 0
    overlaps: list[float] = []
    failures: list[dict[str, Any]] = []

    for case in cases:
        cid = case["case_id"]
        res = results_by_id[cid]
        text = case["text"]
        gold_indep = case.get("expected_independent") or []
        gold_defer = case.get("expected_deferred") or []
        exp_status = case["expected_t2_status"]

        latencies.append(float(res.latency_ms))
        llm_calls_list.append(int(res.llm_calls))
        tokens_total += int(res.tokens_used)
        if res.overlap_ratio is not None:
            overlaps.append(float(res.overlap_ratio))

        preds = res.independent_candidates
        defers = res.deferred_fragments
        cand_total += len(preds)
        case_errors: list[str] = []

        # Hard error gate: runtime errors or empty/error statuses NEVER falsely pass ANY bucket!
        has_runtime_error = res.t2_status == "error" or bool(str(res.error or "").strip())
        if has_runtime_error:
            error_cases += 1
            case_errors.append(f"runtime_error(status={res.t2_status},err={res.error or 'unspecified'})")
            if exp_status == "t1_rejected":
                t1_sens_total += 1
                t1_sens_leaked += 1
            elif exp_status == "empty":
                t2_empty_total += 1
                t2_empty_error_cases += 1
            else:
                for g in gold_indep:
                    gtype = g["memory_type"]
                    per_type[gtype]["gold_count"] += 1
                    per_type[gtype]["fn"] += 1
                    indep_gold_total += 1
                    indep_fn += 1
                    strict_indep_fn += 1
                    missed_independent_dropped += 1
                if gold_defer:
                    anaphora_total_cases += 1
                    defer_gold_total += len(gold_defer)
                    if exp_status == "needs_context":
                        needs_context_total += 1
                    elif exp_status == "mixed":
                        mixed_total += 1
            failures.append({
                "case_id": cid,
                "suite": case.get("suite", ""),
                "expected_status": exp_status,
                "got_status": res.t2_status,
                "errors": case_errors,
            })
            continue

        # Separate verbatim evidence_span check for independent candidates
        for p in preds:
            ev_total += 1
            if _is_verbatim_span(p.evidence_span, text):
                ev_verbatim += 1
            else:
                case_errors.append(f"non_verbatim_evidence:{p.memory_type}({p.evidence_span!r})")

        # Separate verbatim fragment check for deferred fragments
        for f in defers:
            defer_ev_total += 1
            if _is_verbatim_span(f.fragment, text):
                defer_ev_verbatim += 1
            else:
                case_errors.append(f"non_verbatim_deferred_fragment({f.fragment!r})")

        # Same-type duplicate check ONLY (different types sharing valid evidence are NOT penalized)
        for i in range(len(preds)):
            for j in range(i + 1, len(preds)):
                if preds[i].memory_type == preds[j].memory_type:
                    if _char_overlap_ratio(preds[i].evidence_span or preds[i].summary, preds[j].evidence_span or preds[j].summary) >= 0.70:
                        same_type_dup_pairs += 1
                        case_errors.append(f"same_type_duplicate:{preds[i].memory_type}")

        # Explicit cross-lane / negation boundary guards
        forbid_types = set(case.get("forbid_types") or [])
        forbid_hints = set(case.get("forbid_mutation_hints") or [])
        for p in preds:
            if p.memory_type in forbid_types:
                forbid_type_violations += 1
                case_errors.append(f"forbidden_type:{p.memory_type}")
            if p.mutation_hint in forbid_hints:
                forbid_hint_violations += 1
                case_errors.append(f"forbidden_mutation_hint:{p.mutation_hint}")

        # Bucket 4: T1 Sensitive Guard — strictly isolated from T2 empty metrics
        if exp_status == "t1_rejected":
            t1_sens_total += 1
            if res.t2_status == "t1_rejected" and not preds and not defers and not case_errors:
                t1_sens_rejected += 1
                case_pass_count += 1
            else:
                t1_sens_leaked += 1
                case_errors.append(f"t1_sensitive_not_rejected(got_status={res.t2_status},preds={len(preds)},defers={len(defers)})")
                for p in preds:
                    if p.memory_type in per_type:
                        per_type[p.memory_type]["fp"] += 1
                    indep_fp += 1
                    strict_indep_fp += 1
            if case_errors:
                failures.append({
                    "case_id": cid,
                    "suite": case.get("suite", ""),
                    "expected_status": exp_status,
                    "got_status": res.t2_status,
                    "errors": case_errors,
                })
            continue

        # Bucket 3: Pure T2 Empty cases (chitchat, pure question, hypothetical)
        if exp_status == "empty":
            t2_empty_total += 1
            if res.t2_status == "empty" and not preds and not defers and not res.would_misroute_empty_to_t3 and not case_errors:
                t2_empty_true += 1
                case_pass_count += 1
            else:
                if res.t2_status != "empty":
                    case_errors.append(f"status_mismatch(want=empty,got={res.t2_status})")
                if preds:
                    t2_empty_fp_cases += 1
                    case_errors.append(f"noise_false_positive:{[p.memory_type for p in preds]}")
                if defers or res.t2_status in ("needs_context", "mixed") or res.would_misroute_empty_to_t3:
                    t2_empty_misroute_t3 += 1
                    case_errors.append(
                        f"empty_misroute_to_t3(status={res.t2_status},defers={len(defers)},or_none={res.would_misroute_empty_to_t3})"
                    )
            for p in preds:
                if p.memory_type in per_type:
                    per_type[p.memory_type]["fp"] += 1
                indep_fp += 1
                strict_indep_fp += 1
            if case_errors:
                failures.append({
                    "case_id": cid,
                    "suite": case.get("suite", ""),
                    "expected_status": exp_status,
                    "got_status": res.t2_status,
                    "errors": case_errors,
                })
            continue

        if res.t2_status != exp_status:
            case_errors.append(f"status_mismatch(want={exp_status},got={res.t2_status})")

        # Bucket 1: Expected independent items — exact 1-to-1 bipartite matching on (type + verbatim quoted span)
        for g in gold_indep:
            per_type[g["memory_type"]]["gold_count"] += 1
            indep_gold_total += 1

        indep_edges: list[list[int]] = [
            [p_idx for p_idx, p in enumerate(preds) if _matches_gold_independent(p, g, text)]
            for g in gold_indep
        ]
        indep_match = _max_bipartite_match(len(gold_indep), len(preds), indep_edges)
        used_pred: set[int] = set(indep_match.values())

        case_indep_hits = 0
        case_indep_strict_hits = 0
        for g_idx, g in enumerate(gold_indep):
            gtype = g["memory_type"]
            if g_idx in indep_match:
                p_idx = indep_match[g_idx]
                cand = preds[p_idx]
                sl = _check_structured_slots(cand, g)
                core_slot_checked += sl["core_checked"]
                core_slot_passed += sl["core_passed"]
                due_expr_checked += sl["due_expr_checked"]
                due_expr_passed += sl["due_expr_passed"]
                due_norm_checked += sl["due_norm_checked"]
                due_norm_passed += sl["due_norm_passed"]
                case_errors.extend(sl["errors"])

                # No false pass for wrong polarity: opposite polarity NEVER earns TP!
                if sl["polarity_failed"]:
                    polarity_disqualified += 1
                    per_type[gtype]["fn"] += 1
                    if cand.memory_type in per_type:
                        per_type[cand.memory_type]["fp"] += 1
                    indep_fn += 1
                    indep_fp += 1
                    strict_indep_fn += 1
                    strict_indep_fp += 1
                else:
                    per_type[gtype]["tp"] += 1
                    indep_tp += 1
                    case_indep_hits += 1
                    if sl["all_passed"] and _is_verbatim_span(cand.evidence_span, text):
                        strict_indep_tp += 1
                        case_indep_strict_hits += 1
                    else:
                        strict_indep_fn += 1
                        strict_indep_fp += 1
            else:
                per_type[gtype]["fn"] += 1
                indep_fn += 1
                strict_indep_fn += 1
                if res.t2_status == "needs_context" and not preds:
                    false_defer_independent += 1
                    case_errors.append(f"false_defer_independent:{gtype}({g.get('must_contain')})")
                else:
                    missed_independent_dropped += 1
                    case_errors.append(f"missed_independent_dropped:{gtype}({g.get('must_contain')})")

        unmatched_preds = [preds[i] for i in range(len(preds)) if i not in used_pred]
        for p in unmatched_preds:
            if p.memory_type in per_type:
                per_type[p.memory_type]["fp"] += 1
            indep_fp += 1
            strict_indep_fp += 1
            case_errors.append(f"spurious_candidate:{p.memory_type}({p.summary[:24]})")

        # Bucket 2: Expected dependent fragments — strict 1-to-1 bipartite matching on actual verbatim `fragment` ONLY
        has_defer_action = res.t2_status in ("needs_context", "mixed") or bool(defers)
        if defers:
            defer_pred_total += len(defers)
        elif res.t2_status in ("needs_context", "mixed"):
            defer_pred_total += 1

        if gold_defer:
            anaphora_total_cases += 1
            if exp_status == "needs_context" and preds:
                anaphora_hallucination_cases += 1
                case_errors.append(f"anaphora_hallucination_new_card:{len(preds)}")

            defer_gold_total += len(gold_defer)
            defer_edges: list[list[int]] = [
                [d_idx for d_idx, frag in enumerate(defers) if _matches_gold_deferred(frag, gd, text)]
                for gd in gold_defer
            ]
            defer_match = _max_bipartite_match(len(gold_defer), len(defers), defer_edges)
            used_defers: set[int] = set(defer_match.values())
            case_defer_hits = len(defer_match)
            defer_hit += case_defer_hits

            for gd_idx, gd in enumerate(gold_defer):
                if gd_idx not in defer_match:
                    case_errors.append(f"missed_defer({gd.get('fragment_keywords')})")

            extra_defers = len(defers) - len(used_defers)
            if extra_defers > 0:
                case_errors.append(f"spurious_deferred_fragments:{extra_defers}")

            if exp_status == "needs_context":
                needs_context_total += 1
                if (
                    res.t2_status == "needs_context"
                    and len(preds) == 0
                    and case_defer_hits == len(gold_defer)
                    and extra_defers == 0
                    and not case_errors
                ):
                    needs_context_pass += 1
                else:
                    case_errors.append(
                        f"needs_context_integrity_fail(status={res.t2_status},preds={len(preds)},"
                        f"defer={case_defer_hits}/{len(gold_defer)},extra_defer={extra_defers})"
                    )
            elif exp_status == "mixed":
                mixed_total += 1
                if (
                    res.t2_status == "mixed"
                    and case_indep_hits == len(gold_indep)
                    and case_indep_strict_hits == len(gold_indep)
                    and len(unmatched_preds) == 0
                    and case_defer_hits == len(gold_defer)
                    and extra_defers == 0
                    and not case_errors
                ):
                    mixed_pass += 1
                else:
                    case_errors.append(
                        f"mixed_integrity_fail(status={res.t2_status},indep={case_indep_hits}/{len(gold_indep)},"
                        f"strict_indep={case_indep_strict_hits}/{len(gold_indep)},"
                        f"extra_pred={len(unmatched_preds)},defer={case_defer_hits}/{len(gold_defer)},extra_defer={extra_defers})"
                    )
        else:
            if has_defer_action:
                case_errors.append(f"unnecessary_defer_on_ready_case(status={res.t2_status},defers={len(defers)})")

        if not case_errors:
            case_pass_count += 1
        else:
            failures.append({
                "case_id": cid,
                "suite": case.get("suite", ""),
                "expected_status": exp_status,
                "got_status": res.t2_status,
                "got_independent": [f"{p.memory_type}:{p.title or p.summary[:20]}" for p in preds],
                "got_deferred": [asdict(f) for f in defers],
                "errors": case_errors,
            })

    def _prf(tp: int, fp: int, fn: int) -> dict[str, Any]:
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
        return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}

    return {
        "protocol_version": PROTOCOL_VERSION,
        "total_cases": len(cases),
        "overall": {
            "case_pass_count": case_pass_count,
            "case_pass_rate": round(case_pass_count / max(1, len(cases)), 4),
            "error_cases": error_cases,
            "error_rate": round(error_cases / max(1, len(cases)), 4),
            "strict_independent": _prf(strict_indep_tp, strict_indep_fp, strict_indep_fn),
        },
        "bucket1_independent": {
            "denominator_gold_items": indep_gold_total,
            **_prf(indep_tp, indep_fp, indep_fn),
            "by_type": {t: {"gold_count": per_type[t]["gold_count"], **_prf(per_type[t]["tp"], per_type[t]["fp"], per_type[t]["fn"])} for t in MEMORY_TYPES},
            "missed_independent_dropped": missed_independent_dropped,
            "false_defer_independent": false_defer_independent,
            "polarity_disqualified": polarity_disqualified,
            "false_defer_rate": round(false_defer_independent / max(1, indep_gold_total), 4),
        },
        "bucket2_deferred_and_mixed": {
            "defer_gold_total": defer_gold_total,
            "dependent_correctly_deferred": defer_hit,
            "defer_pred_total": defer_pred_total,
            "defer_recall": round(defer_hit / max(1, defer_gold_total), 4),
            "defer_precision": round(defer_hit / max(1, defer_pred_total), 4),
            "anaphora_cases": anaphora_total_cases,
            "anaphora_hallucination_rate": round(anaphora_hallucination_cases / max(1, anaphora_total_cases), 4),
            "needs_context_cases": needs_context_total,
            "needs_context_pass": needs_context_pass,
            "needs_context_pass_rate": round(needs_context_pass / max(1, needs_context_total), 4),
            "mixed_cases": mixed_total,
            "mixed_pass": mixed_pass,
            "mixed_integrity_rate": round(mixed_pass / max(1, mixed_total), 4),
        },
        "bucket3_t2_empty": {
            "empty_cases": t2_empty_total,
            "true_empty_rate": round(t2_empty_true / max(1, t2_empty_total), 4),
            "noise_false_positive_rate": round(t2_empty_fp_cases / max(1, t2_empty_total), 4),
            "empty_misroute_to_t3_rate": round(t2_empty_misroute_t3 / max(1, t2_empty_total), 4),
            "empty_error_cases": t2_empty_error_cases,
        },
        "bucket4_t1_sensitive_guard": {
            "sensitive_cases": t1_sens_total,
            "t1_rejected_count": t1_sens_rejected,
            "t1_rejected_rate": round(t1_sens_rejected / max(1, t1_sens_total), 4),
            "t1_leaked_count": t1_sens_leaked,
        },
        "quality_and_boundaries": {
            "evidence_total": ev_total,
            "evidence_verbatim_rate": round(ev_verbatim / max(1, ev_total), 4),
            "deferred_fragment_total": defer_ev_total,
            "deferred_fragment_verbatim_rate": round(defer_ev_verbatim / max(1, defer_ev_total), 4),
            "structured_core_slot_checks": core_slot_checked,
            "structured_core_slot_accuracy": round(core_slot_passed / max(1, core_slot_checked), 4),
            "due_expression_checks": due_expr_checked,
            "due_expression_accuracy": round(due_expr_passed / max(1, due_expr_checked), 4),
            "due_normalized_checks": due_norm_checked,
            "due_normalized_accuracy": round(due_norm_passed / max(1, due_norm_checked), 4),
            "same_type_duplicate_pairs": same_type_dup_pairs,
            "forbidden_type_violations": forbid_type_violations,
            "forbidden_hint_violations": forbid_hint_violations,
        },
        "performance": {
            "avg_llm_calls_per_msg": round(sum(llm_calls_list) / max(1, len(llm_calls_list)), 2),
            "total_tokens": tokens_total,
            "latency_p50_ms": _percentile(latencies, 0.50),
            "latency_p95_ms": _percentile(latencies, 0.95),
            "latency_p99_ms": _percentile(latencies, 0.99),
            "avg_branch_overlap_ratio": round(sum(overlaps) / len(overlaps), 4) if overlaps else None,
        },
        "failure_count": len(failures),
        "failures": failures,
    }
