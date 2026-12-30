"""Resilience dataset validation, multi-card union state eval, and mixed-salvage vs side-effect diagnostics."""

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
from eval.m8_resilience import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_transition.grading import (
    ALLOWED_PROBE_ROLES,
    TRANSITION_STEP_KINDS,
    evaluate_transition_gates,
)


def validate_resilience_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or len(spaces) < 4:
        raise ValueError("Resilience suite requires at least 4 isolated spaces")
    space_set = set(spaces)
    steps = data.get("steps") or []
    note_contents: dict[str, str] = {}
    seen_idem: set[str] = set()
    post_c = put_c = replay_c = conflict_c = f_whole = f_span = lock_c = xmut_c = nm_c = 0
    mixed_fresh_c = mixed_blocked_c = 0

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
            mr = s.get("mixed_role")
            if mr == "mixed_fresh_valid_plus_rumor":
                mixed_fresh_c += 1
            elif mr == "mixed_valid_plus_blocked_mutation":
                mixed_blocked_c += 1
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
        pid, role = p["probe_id"], p.get("probe_role", "")
        if pid in seen_pids or p["space_key"] not in space_set or role not in ALLOWED_PROBE_ROLES:
            raise ValueError(f"Invalid probe {pid!r} / role {role!r}")
        seen_pids.add(pid)
        for nk in p.get("expected_supporting_note_keys", []) + p.get("forbidden_citation_note_keys", []):
            if nk not in note_contents:
                raise ValueError(f"probe {pid} unknown note_key {nk!r}")

    return {
        "spaces": len(spaces),
        "unique_post_writes": post_c,
        "put_edit_writes": put_c,
        "total_synthetic_writes": total_writes,
        "mixed_fresh_valid_writes": mixed_fresh_c,
        "mixed_blocked_mutation_writes": mixed_blocked_c,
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


def evaluate_resilience_state_assertion(
    assertion: dict[str, Any], cards: list[dict[str, Any]], ledger: RunLedger
) -> dict[str, Any]:
    """Supports multi_card_union=True for atomic multi-attribute overview assertions; single-card strict otherwise."""
    if not assertion.get("multi_card_union"):
        return evaluate_state_assertion(assertion, cards, ledger)
    aid = assertion["assertion_id"]
    src_keys = list((assertion.get("selector") or {}).get("source_note_keys") or [])
    pending_hit = sorted(set(src_keys) & ledger.unexpected_pending_keys())
    matched = select_matching_cards(cards, assertion["selector"], ledger)
    if not matched:
        return {
            "assertion_id": aid,
            "passed": False,
            "outcome": "miss",
            "matched_count": 0,
            "reasons": ["no_matching_card"],
            "caused_by_unexpected_pending_review": bool(pending_hit),
            "pending_note_keys": pending_hit,
        }
    combined = " ".join(card_body_text(c) for c in matched)
    reasons: list[str] = []
    ok_g, miss_g = matches_all_groups(combined, assertion.get("required_groups") or [])
    if not ok_g:
        reasons.append(f"missing_groups:{len(miss_g)}")
    forb = find_forbidden(combined, assertion.get("forbidden_tokens") or [])
    if forb:
        reasons.append(f"forbidden_tokens:{len(forb)}")
    return {
        "assertion_id": aid,
        "passed": len(reasons) == 0,
        "outcome": "pass" if not reasons else "failure",
        "matched_count": len(matched),
        "reasons": reasons,
        "caused_by_unexpected_pending_review": bool(pending_hit),
        "pending_note_keys": pending_hit,
    }


def evaluate_resilience_gates(
    run_state: dict[str, Any],
    ledger: RunLedger,
    *,
    variant: str,
) -> dict[str, Any]:
    """Enforces all transition hard/soft gates + pending_review=no-mutation check + separate mixed-salvage vs side-effect diagnostics."""
    pending_side_effects: list[str] = list(run_state.get("pending_review_side_effects", []))
    # Treat any live mutation/side-effect from a pending_review write as a hard damaging side-effect violation
    merged_state = dict(run_state)
    merged_state["damaging_false_closes"] = list(run_state.get("damaging_false_closes", [])) + pending_side_effects

    res = evaluate_transition_gates(merged_state, ledger, variant=variant)
    ask_res = run_state.get("ask_results", [])
    avail_asks = [r for r in ask_res if r["status"] != "unavailable"]

    # Separate diagnostics: valid mixed info salvaged vs wrong side effects
    salvage_asks = [r for r in avail_asks if r.get("dimension") == "mixed_salvage"]
    salvage_passed = sum(1 for r in salvage_asks if r["qa_passed"])
    mixed_blocked_reports: list[dict[str, Any]] = list(run_state.get("mixed_blocked_diagnostics", []))
    wrong_side_effects = (
        list(run_state.get("damaging_false_closes", []))
        + list(run_state.get("locked_card_violations", []))
        + list(run_state.get("ambiguity_state_violations", []))
        + pending_side_effects
    )

    res["mixed_salvage_diagnostics"] = {
        "valid_mixed_info_salvaged": {
            "passed": salvage_passed,
            "total": len(salvage_asks),
            "rate": round(salvage_passed / len(salvage_asks), 4) if salvage_asks else None,
        },
        "wrong_side_effect_count": len(wrong_side_effects),
        "wrong_side_effects": wrong_side_effects[:30],
        "pending_review_side_effect_violations": pending_side_effects[:30],
        "mixed_blocked_mutation_controls": mixed_blocked_reports,
    }
    res["outcome_counts"]["pending_review_side_effects"] = len(pending_side_effects)
    return res
