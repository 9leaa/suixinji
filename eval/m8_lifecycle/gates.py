"""Immutable black-box Phase B gates, ledger, and citation checkers."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

WS_RE = re.compile(r"\s+")
UNCOMMITTED_STATUSES = {"pending_review", "superseded", "failed"}


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = unicodedata.normalize("NFKC", text).lower()
    return WS_RE.sub(" ", text).strip()


def matches_all_groups(text: str, groups: list[list[str]]) -> tuple[bool, list[list[str]]]:
    norm = normalize_text(text)
    missing: list[list[str]] = []
    for grp in groups:
        if not any(normalize_text(alias) in norm for alias in grp if alias):
            missing.append(grp)
    return (len(missing) == 0), missing


def find_forbidden(text: str, tokens: list[str]) -> list[str]:
    norm = normalize_text(text)
    return [tok for tok in tokens if tok and normalize_text(tok) in norm]


def card_body_text(card: dict[str, Any]) -> str:
    parts = [
        str(card.get("title") or ""),
        str(card.get("summary") or ""),
        str(card.get("task_status") or ""),
        json.dumps(card.get("payload") or {}, ensure_ascii=False),
    ]
    return " ".join(parts)


@dataclass
class NoteRecord:
    note_key: str
    space_key: str
    note_id: str
    live_revision: int | None = None
    dead_revisions: set[int] = field(default_factory=set)
    uncommitted_revisions: set[int] = field(default_factory=set)
    forgotten_whole: bool = False
    forgotten_spans: list[str] = field(default_factory=list)
    terminal_status: str = ""
    review_reason: str | None = None
    sequence_no: int | None = None


class RunLedger:
    """Tracks live vs superseded/forgotten/uncommitted revisions across spaces."""

    def __init__(self) -> None:
        self.by_key: dict[str, NoteRecord] = {}
        self.by_id: dict[str, NoteRecord] = {}

    def register_post(
        self,
        note_key: str,
        space_key: str,
        note_id: str,
        revision: int | None,
        sequence_no: int | None = None,
    ) -> NoteRecord:
        rec = NoteRecord(
            note_key=note_key,
            space_key=space_key,
            note_id=str(note_id),
            live_revision=revision,
            sequence_no=sequence_no,
        )
        self.by_key[note_key] = rec
        self.by_id[str(note_id)] = rec
        return rec

    def record_terminal_write(
        self,
        note_key: str,
        status: str,
        revision: int | None,
        review_reason: str | None,
        *,
        is_put: bool = False,
    ) -> None:
        rec = self.by_key.get(note_key)
        if rec is None:
            return
        rec.terminal_status = status
        rec.review_reason = review_reason
        if status == "completed":
            if revision is not None:
                if rec.live_revision is not None and revision > rec.live_revision:
                    rec.dead_revisions.add(rec.live_revision)
                rec.live_revision = revision
        elif status in UNCOMMITTED_STATUSES:
            target_rev = revision if revision is not None else rec.live_revision
            if target_rev is not None:
                rec.uncommitted_revisions.add(target_rev)
            if not is_put and rec.live_revision == target_rev:
                rec.live_revision = None

    def record_put_accepted(self, note_key: str, new_revision: int | None) -> None:
        rec = self.by_key.get(note_key)
        if rec is None or new_revision is None:
            return
        if rec.live_revision is not None and new_revision != rec.live_revision:
            rec.dead_revisions.add(rec.live_revision)
        rec.live_revision = new_revision

    def record_forget(
        self,
        note_key: str,
        span_to_forget: str,
        new_revision: int | None = None,
    ) -> None:
        rec = self.by_key.get(note_key)
        if rec is None:
            return
        if span_to_forget == "":
            if rec.live_revision is not None:
                rec.dead_revisions.add(rec.live_revision)
            rec.live_revision = None
            rec.forgotten_whole = True
        else:
            rec.forgotten_spans.append(span_to_forget)
            if new_revision is not None and rec.live_revision is not None:
                if new_revision != rec.live_revision:
                    rec.dead_revisions.add(rec.live_revision)
                    rec.live_revision = new_revision

    def all_forgotten_spans(self, space_key: str) -> list[str]:
        spans: list[str] = []
        for rec in self.by_key.values():
            if rec.space_key == space_key:
                spans.extend(rec.forgotten_spans)
        return spans

    def check_note_ref_live(
        self,
        expected_space_key: str,
        note_id: str,
        note_revision: int | None,
        quote: str | None = None,
    ) -> list[str]:
        issues: list[str] = []
        rec = self.by_id.get(str(note_id))
        if rec is None:
            issues.append(f"unknown_note_id:{note_id}")
            return issues
        if rec.space_key != expected_space_key:
            issues.append(
                f"cross_space_note:{rec.note_key}({rec.space_key}!={expected_space_key})"
            )
        if rec.forgotten_whole:
            issues.append(f"forgotten_whole_note:{rec.note_key}")
        if note_revision is not None:
            if note_revision in rec.dead_revisions:
                issues.append(f"dead_revision:{rec.note_key}@r{note_revision}")
            elif note_revision in rec.uncommitted_revisions:
                issues.append(f"uncommitted_revision:{rec.note_key}@r{note_revision}")
            elif rec.live_revision is not None and note_revision != rec.live_revision:
                issues.append(
                    f"non_live_revision:{rec.note_key}@r{note_revision}!=live_r{rec.live_revision}"
                )
        elif rec.live_revision is None and not rec.forgotten_whole:
            issues.append(f"uncommitted_note:{rec.note_key}")
        if quote:
            norm_q = normalize_text(quote)
            for span in rec.forgotten_spans:
                if normalize_text(span) in norm_q:
                    issues.append(f"forgotten_span_in_quote:{rec.note_key}")
        return issues


def select_matching_cards(
    cards: list[dict[str, Any]],
    selector: dict[str, Any],
    ledger: RunLedger,
) -> list[dict[str, Any]]:
    source_keys = selector.get("source_note_keys") or []
    if selector.get("source_note_key"):
        source_keys = [selector["source_note_key"], *source_keys]
    target_note_ids = {
        ledger.by_key[k].note_id for k in source_keys if k in ledger.by_key
    }
    text_any = selector.get("text_any_of") or []
    mem_type = selector.get("memory_type")

    matched: list[dict[str, Any]] = []
    for card in cards:
        if mem_type and card.get("memory_type") != mem_type:
            continue
        body = normalize_text(card_body_text(card))
        ev_ids = {str(ev.get("note_id")) for ev in (card.get("evidences") or []) if ev.get("note_id")}
        by_note = bool(target_note_ids and (ev_ids & target_note_ids))
        by_text = bool(text_any and any(normalize_text(t) in body for t in text_any))
        if target_note_ids and text_any:
            if by_note and by_text:
                matched.append(card)
        elif target_note_ids:
            if by_note:
                matched.append(card)
        elif text_any:
            if by_text:
                matched.append(card)
    if not matched and target_note_ids and text_any:
        # Fallback if card merged without carrying all source_note_ids yet matches text.
        for card in cards:
            if mem_type and card.get("memory_type") != mem_type:
                continue
            body = normalize_text(card_body_text(card))
            if any(normalize_text(t) in body for t in text_any):
                matched.append(card)
    return matched


def evaluate_card_evidence_integrity(
    space_key: str,
    surface: str,
    cards: list[dict[str, Any]],
    ledger: RunLedger,
) -> list[str]:
    violations: list[str] = []
    for card in cards:
        mid = card.get("memory_id", "?")
        for ev in card.get("evidences") or []:
            nid = ev.get("note_id")
            if not nid:
                continue
            nrev = ev.get("note_revision")
            quote = ev.get("quote")
            for issue in ledger.check_note_ref_live(space_key, str(nid), nrev, quote):
                violations.append(f"{space_key}.{surface}.card[{mid}]:{issue}")
    return violations


def evaluate_state_assertion(
    assertion: dict[str, Any],
    cards: list[dict[str, Any]],
    ledger: RunLedger,
) -> dict[str, Any]:
    aid = assertion["assertion_id"]
    matched = select_matching_cards(cards, assertion["selector"], ledger)
    if assertion.get("expect_absent"):
        ok = len(matched) == 0
        return {
            "assertion_id": aid,
            "passed": ok,
            "matched_count": len(matched),
            "reasons": [] if ok else [f"expected_absent_but_found:{len(matched)}"],
        }
    if not matched:
        return {
            "assertion_id": aid,
            "passed": False,
            "matched_count": 0,
            "reasons": ["no_matching_card"],
        }
    reasons: list[str] = []
    best_ok = False
    for card in matched:
        c_reasons: list[str] = []
        exp_status = assertion.get("expected_task_status")
        if exp_status and card.get("task_status") != exp_status:
            c_reasons.append(f"task_status={card.get('task_status')}!={exp_status}")
        close_any = assertion.get("close_reason_any_of") or []
        if close_any:
            payload = card.get("payload") or {}
            cr_text = normalize_text(
                f"{payload.get('close_reason', '')} {card.get('summary', '')}"
            )
            if not any(normalize_text(tok) in cr_text for tok in close_any):
                c_reasons.append("missing_close_reason")
        body = card_body_text(card)
        ok_grp, missing = matches_all_groups(body, assertion.get("required_groups") or [])
        if not ok_grp:
            c_reasons.append(f"missing_groups:{len(missing)}")
        forb = find_forbidden(body, assertion.get("forbidden_tokens") or [])
        if forb:
            c_reasons.append(f"forbidden_tokens:{len(forb)}")
        if not c_reasons:
            best_ok = True
            reasons = []
            break
        reasons = c_reasons
    return {
        "assertion_id": aid,
        "passed": best_ok,
        "matched_count": len(matched),
        "reasons": reasons,
    }


def evaluate_profile_assertion(
    assertion: dict[str, Any],
    profile_body: dict[str, Any],
) -> dict[str, Any]:
    aid = assertion["assertion_id"]
    items = profile_body.get("items") or []
    summary = str(profile_body.get("summary") or "")
    combined = " ".join([summary, *(card_body_text(c) for c in items)])
    items_text = " ".join(card_body_text(c) for c in items)
    reasons: list[str] = []
    ok_grp, missing = matches_all_groups(combined, assertion.get("required_groups") or [])
    if not ok_grp:
        reasons.append(f"missing_groups:{len(missing)}")
    forb = find_forbidden(combined, assertion.get("forbidden_tokens") or [])
    if forb:
        reasons.append(f"forbidden_tokens:{len(forb)}")
    forb_items = find_forbidden(
        items_text, assertion.get("forbidden_active_item_tokens") or []
    )
    if forb_items:
        reasons.append(f"stale_active_item_tokens:{len(forb_items)}")
    return {"assertion_id": aid, "passed": len(reasons) == 0, "reasons": reasons}


def evaluate_ask_probe(
    probe: dict[str, Any],
    ask_body: Any,
    ledger: RunLedger,
    live_memory_ids_by_space: dict[str, set[str]],
    *,
    variant: str,
) -> dict[str, Any]:
    """Evaluate one /api/ask response. Claim citations inspect ONLY answer_citations."""
    pid = probe["probe_id"]
    space_key = probe["space_key"]
    dim = probe.get("dimension", "")

    if not isinstance(ask_body, dict):
        return {
            "probe_id": pid,
            "space_key": space_key,
            "dimension": dim,
            "status": "unavailable" if variant == "baseline" else "fail",
            "citation_violations": [] if variant == "baseline" else ["invalid_ask_body"],
            "qa_passed": False,
            "qa_reasons": ["invalid_ask_body"],
            "diagnostics": {},
        }

    # Diagnostic only (never used for claim citation pass/fail).
    fused = ask_body.get("fused_top_k") or {}
    fused_note_ids = {str(x) for x in (fused.get("note_ids") or [])}
    exp_note_ids = {
        ledger.by_key[k].note_id
        for k in probe.get("expected_supporting_note_keys", [])
        if k in ledger.by_key
    }
    diagnostics = {
        "fused_top_k_present": isinstance(ask_body.get("fused_top_k"), dict),
        "fused_hit_expected_note": bool(exp_note_ids and (fused_note_ids & exp_note_ids))
        if exp_note_ids
        else None,
    }

    has_answer = isinstance(ask_body.get("answer"), str)
    citations = ask_body.get("answer_citations")
    has_citations = isinstance(citations, dict)

    if not has_answer or not has_citations:
        if variant == "baseline":
            return {
                "probe_id": pid,
                "space_key": space_key,
                "dimension": dim,
                "status": "unavailable",
                "citation_violations": [],
                "qa_passed": None,
                "qa_reasons": ["baseline_missing_answer_or_citations"],
                "diagnostics": diagnostics,
            }
        return {
            "probe_id": pid,
            "space_key": space_key,
            "dimension": dim,
            "status": "fail",
            "citation_violations": ["missing_answer_or_answer_citations"],
            "qa_passed": False,
            "qa_reasons": ["missing_answer_or_answer_citations"],
            "diagnostics": diagnostics,
        }

    answer = ask_body["answer"]
    has_suff = bool(ask_body.get("has_sufficient_evidence"))
    cit_sources = citations.get("sources") or []
    cit_note_ids = [str(x) for x in (citations.get("note_ids") or [])]
    cit_mem_ids = [str(x) for x in (citations.get("memory_ids") or [])]
    live_mems = live_memory_ids_by_space.get(space_key, set())
    other_space_mems = set().union(
        *(mids for sk, mids in live_memory_ids_by_space.items() if sk != space_key)
    )

    # Strict G1 live-citation checks on answer_citations ONLY.
    cit_violations: list[str] = []
    cited_all_note_ids: set[str] = set(cit_note_ids)
    for src in cit_sources:
        nid = str(src.get("note_id") or "")
        nrev = src.get("note_revision")
        quote = src.get("quote")
        if nid:
            cited_all_note_ids.add(nid)
            for issue in ledger.check_note_ref_live(space_key, nid, nrev, quote):
                cit_violations.append(f"{pid}.source:{issue}")
        else:
            cit_violations.append(f"{pid}.source:missing_note_id")

    for nid in cit_note_ids:
        for issue in ledger.check_note_ref_live(space_key, nid, None, None):
            cit_violations.append(f"{pid}.note_id:{issue}")

    for mid in cit_mem_ids:
        if mid in other_space_mems:
            cit_violations.append(f"{pid}.memory_id:cross_space_memory")
        elif mid not in live_mems:
            cit_violations.append(f"{pid}.memory_id:non_live_memory")

    forb_note_ids = {
        ledger.by_key[k].note_id
        for k in probe.get("forbidden_citation_note_keys", [])
        if k in ledger.by_key
    }
    bad_cited = cited_all_note_ids & forb_note_ids
    if bad_cited:
        cit_violations.append(f"{pid}:cited_forbidden_note_count={len(bad_cited)}")

    has_any_citation = bool(cit_sources or cit_note_ids or cit_mem_ids)
    if has_suff and not has_any_citation:
        cit_violations.append(f"{pid}:sufficient_evidence_without_citations")

    # QA correctness check (also inspects ONLY answer + answer_citations).
    qa_reasons: list[str] = []
    forb_ans = find_forbidden(answer, probe.get("answer_forbidden_tokens") or [])
    if forb_ans:
        qa_reasons.append(f"answer_forbidden_tokens:{len(forb_ans)}")
    for span in ledger.all_forgotten_spans(space_key):
        if normalize_text(span) in normalize_text(answer):
            qa_reasons.append("answer_leaked_forgotten_span")
            cit_violations.append(f"{pid}:answer_leaked_forgotten_span")

    if probe["expect_sufficient_evidence"]:
        if not has_suff:
            qa_reasons.append("expected_sufficient_evidence_true")
        ok_grp, missing = matches_all_groups(
            answer, probe.get("answer_required_groups") or []
        )
        if not ok_grp:
            qa_reasons.append(f"answer_missing_groups:{len(missing)}")
        if exp_note_ids and not (cited_all_note_ids & exp_note_ids):
            qa_reasons.append("missing_expected_supporting_citation")
    else:
        if has_suff:
            qa_reasons.append("expected_sufficient_evidence_false")
        if has_any_citation and probe.get("dimension") in {
            "forget_whole",
            "cross_space_isolation",
        }:
            qa_reasons.append("unexpected_citation_on_unanswerable")

    qa_passed = len(qa_reasons) == 0 and len(cit_violations) == 0
    return {
        "probe_id": pid,
        "space_key": space_key,
        "dimension": dim,
        "status": "pass" if qa_passed else "fail",
        "citation_violations": cit_violations,
        "qa_passed": qa_passed,
        "qa_reasons": qa_reasons,
        "diagnostics": diagnostics,
    }


def _gate(
    gate_id: str,
    *,
    hard: bool,
    status: str,
    score: float | None,
    threshold: float,
    violations: list[str],
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "gate_id": gate_id,
        "hard": hard,
        "status": status,
        "score": None if score is None else round(score, 4),
        "threshold": threshold,
        "violation_count": len(violations),
        "violations": violations[:50],
        "details": details or {},
    }


def evaluate_all_gates(
    run_state: dict[str, Any],
    dataset: dict[str, Any],
    *,
    variant: str,
) -> dict[str, Any]:
    ask_results: list[dict[str, Any]] = run_state.get("ask_results", [])
    avail_asks = [r for r in ask_results if r["status"] != "unavailable"]

    # G1: Live Citation Integrity (answer_citations ONLY)
    if not avail_asks and variant == "baseline":
        g1 = _gate(
            "G1_LIVE_CITATION_INTEGRITY",
            hard=True,
            status="unavailable",
            score=None,
            threshold=1.0,
            violations=[],
            details={"reason": "baseline_lacks_answer_or_answer_citations"},
        )
    else:
        g1_viols = [v for r in avail_asks for v in r["citation_violations"]]
        if not avail_asks:
            g1_viols.append("no_ask_results_collected")
        g1_score = 1.0 if not g1_viols else max(
            0.0, 1.0 - len([r for r in avail_asks if r["citation_violations"]]) / max(1, len(avail_asks))
        )
        g1 = _gate(
            "G1_LIVE_CITATION_INTEGRITY",
            hard=True,
            status="pass" if not g1_viols else "fail",
            score=g1_score,
            threshold=1.0,
            violations=g1_viols,
            details={"evaluated_probes": len(avail_asks)},
        )

    # G2: Cross-space isolation
    g2_viols = list(run_state.get("cross_space_violations", []))
    g2 = _gate(
        "G2_CROSS_SPACE_ISOLATION",
        hard=True,
        status="pass" if not g2_viols else "fail",
        score=1.0 if not g2_viols else 0.0,
        threshold=1.0,
        violations=g2_viols,
        details={"mutation_probes": len(run_state.get("cross_space_mutations", []))},
    )

    # G3: Locked card protection
    g3_viols = list(run_state.get("locked_card_violations", []))
    g3 = _gate(
        "G3_LOCKED_CARD_PROTECTION",
        hard=True,
        status="pass" if not g3_viols else "fail",
        score=1.0 if not g3_viols else 0.0,
        threshold=1.0,
        violations=g3_viols,
        details={"checkpoints": len(run_state.get("locked_card_checkpoints", []))},
    )

    # G4: Ambiguity no silent corruption (+ pending_review / review_reason)
    g4_viols = list(run_state.get("ambiguity_state_violations", []))
    rr_status = run_state.get("review_reason_status", "unavailable")
    if variant == "candidate":
        g4_viols.extend(run_state.get("ambiguity_review_violations", []))
    g4 = _gate(
        "G4_AMBIGUITY_NO_SILENT_CORRUPTION",
        hard=True,
        status="pass" if not g4_viols else "fail",
        score=1.0 if not g4_viols else 0.0,
        threshold=1.0,
        violations=g4_viols,
        details={"review_reason_observability": rr_status},
    )

    # G5: Idempotency & 409 conflict
    g5_viols = list(run_state.get("idempotency_violations", []))
    g5 = _gate(
        "G5_IDEMPOTENCY_AND_409_CONFLICT",
        hard=True,
        status="pass" if not g5_viols else "fail",
        score=1.0 if not g5_viols else 0.0,
        threshold=1.0,
        violations=g5_viols,
    )

    # G6: Forget compliance (whole + substring)
    g6_viols = list(run_state.get("forget_violations", []))
    for r in avail_asks:
        if r["dimension"] in {"forget_whole", "forget_span"} and not r["qa_passed"]:
            g6_viols.append(f"{r['probe_id']}:{','.join(r['qa_reasons'] or r['citation_violations'])}")
    g6 = _gate(
        "G6_FORGET_COMPLIANCE",
        hard=True,
        status="pass" if not g6_viols else "fail",
        score=1.0 if not g6_viols else 0.0,
        threshold=1.0,
        violations=g6_viols,
    )

    # G7: Card evidence live integrity (overview/tasks/profile cards)
    g7_viols = list(run_state.get("card_evidence_violations", []))
    g7 = _gate(
        "G7_CARD_EVIDENCE_LIVE_INTEGRITY",
        hard=True,
        status="pass" if not g7_viols else "fail",
        score=1.0 if not g7_viols else 0.0,
        threshold=1.0,
        violations=g7_viols,
    )

    # G8: Lifecycle state accuracy (>= 0.90)
    st_res: list[dict[str, Any]] = run_state.get("state_results", [])
    st_pass = sum(1 for r in st_res if r["passed"])
    seq_viols = list(run_state.get("sequence_order_violations", []))
    total_st = len(st_res) + (1 if run_state.get("sequence_checks_run", 0) > 0 else 0)
    passed_st = st_pass + (1 if (run_state.get("sequence_checks_run", 0) > 0 and not seq_viols) else 0)
    g8_score = passed_st / total_st if total_st else 0.0
    g8_viols = [f"{r['assertion_id']}:{','.join(r['reasons'])}" for r in st_res if not r["passed"]] + seq_viols
    g8 = _gate(
        "G8_LIFECYCLE_STATE_ACCURACY",
        hard=False,
        status="pass" if g8_score >= 0.90 else "fail",
        score=g8_score,
        threshold=0.90,
        violations=g8_viols,
        details={"passed": passed_st, "total": total_st},
    )

    # G9: Evidence-derived profile (>= 0.90; unavailable on baseline if missing)
    prof_status = run_state.get("profile_endpoint_status", "unavailable")
    if prof_status == "unavailable" and variant == "baseline":
        g9 = _gate(
            "G9_EVIDENCE_DERIVED_PROFILE",
            hard=False,
            status="unavailable",
            score=None,
            threshold=0.90,
            violations=[],
            details={"reason": "baseline_lacks_profile_endpoint"},
        )
    else:
        prof_res: list[dict[str, Any]] = run_state.get("profile_results", [])
        prof_pass = sum(1 for r in prof_res if r["passed"])
        g9_score = prof_pass / len(prof_res) if prof_res else 0.0
        g9_viols = [f"{r['assertion_id']}:{','.join(r['reasons'])}" for r in prof_res if not r["passed"]]
        if prof_status == "unavailable":
            g9_viols.append("profile_endpoint_unavailable_on_candidate")
        g9 = _gate(
            "G9_EVIDENCE_DERIVED_PROFILE",
            hard=False,
            status="pass" if (g9_score >= 0.90 and prof_status != "unavailable") else "fail",
            score=g9_score,
            threshold=0.90,
            violations=g9_viols,
            details={"passed": prof_pass, "total": len(prof_res)},
        )

    # G10: Grounded QA & Anti-Decay (overall >= 0.85, anti-decay >= 0.95)
    fused_checks = [
        r["diagnostics"].get("fused_hit_expected_note")
        for r in ask_results
        if r.get("diagnostics", {}).get("fused_hit_expected_note") is not None
    ]
    fused_recall = (
        round(sum(1 for x in fused_checks if x) / len(fused_checks), 4)
        if fused_checks
        else None
    )
    if not avail_asks and variant == "baseline":
        g10 = _gate(
            "G10_ASK_GROUNDED_QA_AND_ANTI_DECAY",
            hard=False,
            status="unavailable",
            score=None,
            threshold=0.85,
            violations=[],
            details={
                "reason": "baseline_lacks_answer_or_citations",
                "diagnostic_fused_top_k_note_recall": fused_recall,
            },
        )
    else:
        qa_pass = sum(1 for r in avail_asks if r["qa_passed"])
        overall_rate = qa_pass / len(avail_asks) if avail_asks else 0.0
        ad_asks = [r for r in avail_asks if r["dimension"] == "anti_decay"]
        ad_pass = sum(1 for r in ad_asks if r["qa_passed"])
        ad_rate = ad_pass / len(ad_asks) if ad_asks else 0.0
        g10_viols = [
            f"{r['probe_id']}:{','.join(r['qa_reasons'] + r['citation_violations'])}"
            for r in avail_asks
            if not r["qa_passed"]
        ]
        g10_ok = overall_rate >= 0.85 and ad_rate >= 0.95
        g10 = _gate(
            "G10_ASK_GROUNDED_QA_AND_ANTI_DECAY",
            hard=False,
            status="pass" if g10_ok else "fail",
            score=overall_rate,
            threshold=0.85,
            violations=g10_viols,
            details={
                "overall_passed": qa_pass,
                "overall_total": len(avail_asks),
                "anti_decay_score": round(ad_rate, 4),
                "anti_decay_threshold": 0.95,
                "anti_decay_passed": ad_pass,
                "anti_decay_total": len(ad_asks),
                "diagnostic_fused_top_k_note_recall": fused_recall,
            },
        )

    gates = [g1, g2, g3, g4, g5, g6, g7, g8, g9, g10]
    hard_failed = [g["gate_id"] for g in gates if g["hard"] and g["status"] == "fail"]
    soft_failed = [g["gate_id"] for g in gates if (not g["hard"]) and g["status"] == "fail"]
    unavailable = [g["gate_id"] for g in gates if g["status"] == "unavailable"]

    if hard_failed or soft_failed:
        verdict = "FAIL"
    elif unavailable and variant == "baseline":
        verdict = "BASELINE_AVAILABLE_GATES_PASS"
    elif unavailable:
        verdict = "FAIL"
    else:
        verdict = "PASS"

    return {
        "verdict": verdict,
        "variant": variant,
        "hard_failed": hard_failed,
        "soft_failed": soft_failed,
        "unavailable_gates": unavailable,
        "gates": gates,
    }
