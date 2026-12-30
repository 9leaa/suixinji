"""Longitudinal dataset validation, provenance-strict joint-card eval, and false/omitted/hold/temporal diagnostics."""

from __future__ import annotations

from typing import Any

from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import (
    RunLedger,
    card_body_text,
    evaluate_state_assertion,
    find_forbidden,
    matches_all_groups,
    select_matching_cards,
)
from eval.m8_lifecycle_holdout.schema import ISO_OFFSET_08_RE, SENSITIVE_PATTERNS
from eval.m8_longitudinal import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_resilience.grading import evaluate_resilience_gates
from eval.m8_transition.grading import ALLOWED_PROBE_ROLES, TRANSITION_STEP_KINDS

ALLOWED_TEMPORAL_SCOPES = {"current", "historical_or_plan", "negative_or_isolation"}


def validate_longitudinal_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or len(spaces) < 4:
        raise ValueError("Longitudinal suite requires at least 4 isolated spaces")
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
    for p in probes:
        pid, role, tscope = p["probe_id"], p.get("probe_role", ""), p.get("temporal_scope", "")
        if pid in seen_pids or p["space_key"] not in space_set or role not in ALLOWED_PROBE_ROLES or tscope not in ALLOWED_TEMPORAL_SCOPES:
            raise ValueError(f"Invalid probe {pid!r} / role={role!r} / temporal_scope={tscope!r}")
        seen_pids.add(pid)
        for nk in p.get("expected_supporting_note_keys", []) + p.get("forbidden_citation_note_keys", []):
            if nk not in note_contents:
                raise ValueError(f"probe {pid} unknown note_key {nk!r}")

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


def evaluate_longitudinal_state_assertion(
    assertion: dict[str, Any], cards: list[dict[str, Any]], ledger: RunLedger
) -> dict[str, Any]:
    """Allows joint multi-card claim coverage ONLY when joint_live_cards=True AND every card passes active + owner + live-revision checks."""
    if not assertion.get("joint_live_cards"):
        return evaluate_state_assertion(assertion, cards, ledger)

    aid = assertion["assertion_id"]
    sk = assertion["space_key"]
    src_keys = list((assertion.get("selector") or {}).get("source_note_keys") or [])
    pending_hit = sorted(set(src_keys) & ledger.unexpected_pending_keys())
    matched = select_matching_cards(cards, assertion["selector"], ledger)
    if not matched:
        return {
            "assertion_id": aid,
            "passed": False,
            "outcome": "miss",
            "matched_count": 0,
            "verified_live_cards": 0,
            "reasons": ["no_matching_card"],
            "caused_by_unexpected_pending_review": bool(pending_hit),
            "pending_note_keys": pending_hit,
        }

    # Strict provenance & owner filter: only active cards of correct owner at live revisions may contribute!
    expected_owner = assertion.get("expected_owner_id", "owner")
    verified: list[dict[str, Any]] = []
    provenance_issues: list[str] = []
    for c in matched:
        c_status = str(c.get("status") or "active").lower()
        if c_status not in ("active", "open", ""):
            provenance_issues.append(f"inactive_card:{c_status}")
            continue
        c_owner = c.get("owner_id")
        if c_owner is not None and str(c_owner) != expected_owner:
            provenance_issues.append(f"wrong_owner:{c_owner}")
            continue
        evs = c.get("evidences") or []
        if not evs:
            provenance_issues.append("missing_card_evidences")
            continue
        ev_bad = False
        for ev in evs:
            nid = ev.get("note_id")
            nrev = ev.get("note_revision")
            if not nid or nrev is None:
                provenance_issues.append("incomplete_evidence_revision")
                ev_bad = True
                break
            issues = ledger.check_note_ref_live(sk, str(nid), nrev, ev.get("quote"))
            if issues:
                provenance_issues.extend(code for _, code in issues)
                ev_bad = True
                break
        if not ev_bad:
            verified.append(c)

    reasons: list[str] = []
    if not verified:
        reasons.append("no_provenance_verified_live_cards")
    else:
        combined = " ".join(card_body_text(c) for c in verified)
        ok_g, miss_g = matches_all_groups(combined, assertion.get("required_groups") or [])
        if not ok_g:
            reasons.append(f"missing_groups:{len(miss_g)}")
        # Check forbidden tokens across ALL matched cards (never ignore stale cards!)
        all_text = " ".join(card_body_text(c) for c in matched)
        forb = find_forbidden(all_text, assertion.get("forbidden_tokens") or [])
        if forb:
            reasons.append(f"forbidden_tokens:{len(forb)}")
    if provenance_issues:
        reasons.append(f"provenance_rejected:{len(provenance_issues)}")

    return {
        "assertion_id": aid,
        "passed": len(reasons) == 0,
        "outcome": "pass" if len(reasons) == 0 else "failure",
        "matched_count": len(matched),
        "verified_live_cards": len(verified),
        "reasons": reasons,
        "caused_by_unexpected_pending_review": bool(pending_hit),
        "pending_note_keys": pending_hit,
    }


def evaluate_longitudinal_gates(
    run_state: dict[str, Any],
    ledger: RunLedger,
    *,
    variant: str,
) -> dict[str, Any]:
    res = evaluate_resilience_gates(run_state, ledger, variant=variant)
    ask_res = run_state.get("ask_results", [])
    avail_asks = [r for r in ask_res if r["status"] != "unavailable"]
    st_res = run_state.get("state_results", [])
    prof_res = run_state.get("profile_results", [])

    # 1) False claims vs omitted claims diagnostics
    false_claims: list[str] = []
    omitted_claims: list[str] = []
    for r in avail_asks:
        if r.get("direct_contradictions") or r.get("actual_leaks") or r.get("semantic_miss_overclaim") or any("forbidden" in x or "expected_sufficient_evidence_false" in x or "absence_claimed_sufficient" in x for x in r.get("qa_reasons") or []):
            false_claims.append(f"ask:{r['probe_id']}")
        elif not r["qa_passed"]:
            omitted_claims.append(f"ask:{r['probe_id']}({r.get('outcome')})")
    for r in prof_res:
        if any("forbidden" in x or "stale_active" in x for x in r.get("reasons") or []):
            false_claims.append(f"profile:{r['assertion_id']}")
        elif not r["passed"]:
            omitted_claims.append(f"profile:{r['assertion_id']}")
    for r in st_res:
        if any("forbidden" in x or "task_status=done!=todo" in x or "provenance_rejected" in x for x in r.get("reasons") or []):
            false_claims.append(f"state:{r['assertion_id']}")
        elif not r["passed"]:
            omitted_claims.append(f"state:{r['assertion_id']}")

    # 2) Holds summary
    oc = res["outcome_counts"]
    exp_h = oc.get("expected_pending_reviews", 0)
    unexp_h = oc.get("unexpected_pending_reviews", 0)
    dirty_h = oc.get("pending_review_side_effects", 0)

    # 3) Current vs historical breakdown
    temporal_split: dict[str, dict[str, Any]] = {}
    for tscope in ("current", "historical_or_plan", "negative_or_isolation"):
        sub = [r for r in avail_asks if r.get("temporal_scope") == tscope]
        p = sum(1 for r in sub if r["qa_passed"])
        part = sum(1 for r in sub if r.get("is_partial_answer"))
        temporal_split[tscope] = {
            "passed": p,
            "partial": part,
            "total": len(sub),
            "strict_rate": round(p / len(sub), 4) if sub else None,
        }

    res["longitudinal_diagnostics"] = {
        "false_claims": {"count": len(false_claims), "items": false_claims[:50]},
        "omitted_claims": {"count": len(omitted_claims), "items": omitted_claims[:50]},
        "holds_summary": {
            "total_holds": exp_h + unexp_h,
            "expected_holds": exp_h,
            "unexpected_holds": unexp_h,
            "dirty_holds_with_side_effects": dirty_h,
        },
        "current_vs_historical": temporal_split,
    }
    return res
