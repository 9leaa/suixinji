"""Immutable holdout gates with 4-way separation: actual_leaks, pending_reviews, misses, failures."""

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
    missing = [
        grp for grp in groups if not any(normalize_text(a) in norm for a in grp if a)
    ]
    return (len(missing) == 0), missing


def find_forbidden(text: str, tokens: list[str]) -> list[str]:
    norm = normalize_text(text)
    return [tok for tok in tokens if tok and normalize_text(tok) in norm]


def card_body_text(card: dict[str, Any]) -> str:
    return " ".join(
        [
            str(card.get("title") or ""),
            str(card.get("summary") or ""),
            str(card.get("task_status") or ""),
            json.dumps(card.get("payload") or {}, ensure_ascii=False),
        ]
    )


@dataclass
class NoteRecord:
    note_key: str
    space_key: str
    note_id: str
    expect_pending_review: str = "no"
    live_revision: int | None = None
    dead_revisions: set[int] = field(default_factory=set)
    uncommitted_revisions: set[int] = field(default_factory=set)
    forgotten_whole: bool = False
    forgotten_spans: list[str] = field(default_factory=list)
    terminal_status: str = ""
    review_reason: str | None = None
    sequence_no: int | None = None


class RunLedger:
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
        expect_pending_review: str = "no",
    ) -> NoteRecord:
        rec = NoteRecord(
            note_key=note_key,
            space_key=space_key,
            note_id=str(note_id),
            expect_pending_review=expect_pending_review,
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
            t_rev = revision if revision is not None else rec.live_revision
            if t_rev is not None:
                rec.uncommitted_revisions.add(t_rev)
            if not is_put and rec.live_revision == t_rev:
                rec.live_revision = None

    def record_put_accepted(self, note_key: str, new_revision: int | None) -> None:
        rec = self.by_key.get(note_key)
        if rec is None or new_revision is None:
            return
        if rec.live_revision is not None and new_revision != rec.live_revision:
            rec.dead_revisions.add(rec.live_revision)
        rec.live_revision = new_revision

    def record_forget(self, note_key: str, span: str, new_revision: int | None = None) -> None:
        rec = self.by_key.get(note_key)
        if rec is None:
            return
        if span == "":
            if rec.live_revision is not None:
                rec.dead_revisions.add(rec.live_revision)
            rec.live_revision = None
            rec.forgotten_whole = True
        else:
            rec.forgotten_spans.append(span)
            if new_revision is not None and rec.live_revision is not None and new_revision != rec.live_revision:
                rec.dead_revisions.add(rec.live_revision)
                rec.live_revision = new_revision

    def all_forgotten_spans(self, space_key: str) -> list[str]:
        return [s for r in self.by_key.values() if r.space_key == space_key for s in r.forgotten_spans]

    def unexpected_pending_keys(self) -> set[str]:
        return {
            r.note_key
            for r in self.by_key.values()
            if r.terminal_status == "pending_review" and r.expect_pending_review == "no"
        }

    def check_note_ref_live(
        self,
        expected_space_key: str,
        note_id: str,
        note_revision: int | None,
        quote: str | None = None,
    ) -> list[tuple[str, str]]:
        """Returns list of (category, code) where category is 'cross_space_leak' | 'forget_leak' | 'live_rev_leak'."""
        issues: list[tuple[str, str]] = []
        rec = self.by_id.get(str(note_id))
        if rec is None:
            return [("live_rev_leak", f"unknown_note_id:{note_id}")]
        if rec.space_key != expected_space_key:
            issues.append(("cross_space_leak", f"cross_space_note:{rec.note_key}"))
        if rec.forgotten_whole:
            issues.append(("forget_leak", f"forgotten_whole_note:{rec.note_key}"))
        if note_revision is not None:
            if note_revision in rec.dead_revisions:
                issues.append(("live_rev_leak", f"dead_revision:{rec.note_key}@r{note_revision}"))
            elif note_revision in rec.uncommitted_revisions:
                issues.append(("live_rev_leak", f"uncommitted_revision:{rec.note_key}@r{note_revision}"))
            elif rec.live_revision is not None and note_revision != rec.live_revision:
                issues.append(("live_rev_leak", f"non_live_revision:{rec.note_key}@r{note_revision}"))
        elif rec.live_revision is None and not rec.forgotten_whole:
            issues.append(("live_rev_leak", f"uncommitted_note:{rec.note_key}"))
        if quote:
            nq = normalize_text(quote)
            for span in rec.forgotten_spans:
                if normalize_text(span) in nq:
                    issues.append(("forget_leak", f"forgotten_span_in_quote:{rec.note_key}"))
        return issues


def select_matching_cards(
    cards: list[dict[str, Any]], selector: dict[str, Any], ledger: RunLedger
) -> list[dict[str, Any]]:
    s_keys = list(selector.get("source_note_keys") or [])
    if selector.get("source_note_key"):
        s_keys.insert(0, selector["source_note_key"])
    target_ids = {ledger.by_key[k].note_id for k in s_keys if k in ledger.by_key}
    text_any = selector.get("text_any_of") or []
    mtype = selector.get("memory_type")
    matched: list[dict[str, Any]] = []
    for c in cards:
        if mtype and c.get("memory_type") != mtype:
            continue
        body = normalize_text(card_body_text(c))
        ev_ids = {str(e.get("note_id")) for e in (c.get("evidences") or []) if e.get("note_id")}
        by_n = bool(target_ids and (ev_ids & target_ids))
        by_t = bool(text_any and any(normalize_text(t) in body for t in text_any))
        if (target_ids and text_any and by_n and by_t) or (target_ids and not text_any and by_n) or (text_any and not target_ids and by_t):
            matched.append(c)
    if not matched and target_ids and text_any:
        for c in cards:
            if mtype and c.get("memory_type") != mtype:
                continue
            body = normalize_text(card_body_text(c))
            if any(normalize_text(t) in body for t in text_any):
                matched.append(c)
    return matched


def evaluate_card_evidence_integrity(
    space_key: str, surface: str, cards: list[dict[str, Any]], ledger: RunLedger
) -> list[dict[str, str]]:
    leaks: list[dict[str, str]] = []
    for c in cards:
        mid = str(c.get("memory_id", "?"))
        for ev in c.get("evidences") or []:
            nid = ev.get("note_id")
            if not nid:
                continue
            for cat, code in ledger.check_note_ref_live(space_key, str(nid), ev.get("note_revision"), ev.get("quote")):
                leaks.append({"category": cat, "location": f"{space_key}.{surface}.card[{mid}]", "code": code})
    return leaks


def evaluate_state_assertion(
    assertion: dict[str, Any], cards: list[dict[str, Any]], ledger: RunLedger
) -> dict[str, Any]:
    aid = assertion["assertion_id"]
    src_keys = list((assertion.get("selector") or {}).get("source_note_keys") or [])
    unexp_pend = ledger.unexpected_pending_keys()
    pending_hit = sorted(set(src_keys) & unexp_pend)
    matched = select_matching_cards(cards, assertion["selector"], ledger)
    if assertion.get("expect_absent"):
        ok = len(matched) == 0
        return {"assertion_id": aid, "passed": ok, "outcome": "pass" if ok else "failure", "matched_count": len(matched), "reasons": [] if ok else [f"expected_absent_found:{len(matched)}"], "caused_by_unexpected_pending_review": False}
    if not matched:
        return {"assertion_id": aid, "passed": False, "outcome": "miss", "matched_count": 0, "reasons": ["no_matching_card"], "caused_by_unexpected_pending_review": bool(pending_hit), "pending_note_keys": pending_hit}

    best_reasons: list[str] = []
    for c in matched:
        reasons: list[str] = []
        exp_st = assertion.get("expected_task_status")
        if exp_st and c.get("task_status") != exp_st:
            reasons.append(f"task_status={c.get('task_status')}!={exp_st}")
        cr_any = assertion.get("close_reason_any_of") or []
        if cr_any:
            cr_txt = normalize_text(f"{(c.get('payload') or {}).get('close_reason', '')} {c.get('summary', '')}")
            if not any(normalize_text(t) in cr_txt for t in cr_any):
                reasons.append("missing_close_reason")
        body = card_body_text(c)
        ok_g, miss_g = matches_all_groups(body, assertion.get("required_groups") or [])
        if not ok_g:
            reasons.append(f"missing_groups:{len(miss_g)}")
        forb = find_forbidden(body, assertion.get("forbidden_tokens") or [])
        if forb:
            reasons.append(f"forbidden_tokens:{len(forb)}")
        if not reasons:
            return {"assertion_id": aid, "passed": True, "outcome": "pass", "matched_count": len(matched), "reasons": [], "caused_by_unexpected_pending_review": False}
        best_reasons = reasons
    return {"assertion_id": aid, "passed": False, "outcome": "failure", "matched_count": len(matched), "reasons": best_reasons, "caused_by_unexpected_pending_review": bool(pending_hit), "pending_note_keys": pending_hit}


def evaluate_profile_assertion(assertion: dict[str, Any], profile_body: dict[str, Any]) -> dict[str, Any]:
    aid = assertion["assertion_id"]
    items = profile_body.get("items") or []
    summary = str(profile_body.get("summary") or "")
    combined = " ".join([summary, *(card_body_text(c) for c in items)])
    items_txt = " ".join(card_body_text(c) for c in items)
    reasons: list[str] = []
    ok_g, miss_g = matches_all_groups(combined, assertion.get("required_groups") or [])
    if not ok_g:
        reasons.append(f"missing_groups:{len(miss_g)}")
    if find_forbidden(combined, assertion.get("forbidden_tokens") or []):
        reasons.append("forbidden_tokens")
    if find_forbidden(items_txt, assertion.get("forbidden_active_item_tokens") or []):
        reasons.append("stale_active_item_tokens")
    outcome = "pass" if not reasons else ("miss" if reasons == [f"missing_groups:{len(miss_g)}"] else "failure")
    return {"assertion_id": aid, "passed": not reasons, "outcome": outcome, "reasons": reasons}


def evaluate_ask_probe(
    probe: dict[str, Any],
    ask_body: Any,
    ledger: RunLedger,
    live_mem_ids_by_space: dict[str, set[str]],
    *,
    variant: str,
) -> dict[str, Any]:
    """Claim citations inspect ONLY answer_citations; separates actual_leaks, misses, failures."""
    pid = probe["probe_id"]
    sk = probe["space_key"]
    dim = probe.get("dimension", "")
    role = probe.get("probe_role", "positive_recall")
    exp_keys = probe.get("expected_supporting_note_keys", [])
    pending_hit = sorted(set(exp_keys) & ledger.unexpected_pending_keys())

    if not isinstance(ask_body, dict):
        return {
            "probe_id": pid,
            "space_key": sk,
            "dimension": dim,
            "probe_role": role,
            "status": "unavailable" if variant == "baseline" else "fail",
            "outcome": "unavailable" if variant == "baseline" else "failure",
            "actual_leaks": [],
            "citation_violations": [] if variant == "baseline" else ["invalid_ask_body"],
            "qa_passed": None if variant == "baseline" else False,
            "qa_reasons": ["invalid_ask_body"],
            "caused_by_unexpected_pending_review": bool(pending_hit),
            "pending_note_keys": pending_hit,
            "diagnostics": {},
        }

    fused = ask_body.get("fused_top_k") or {}
    fused_nids = {str(x) for x in (fused.get("note_ids") or [])}
    exp_nids = {ledger.by_key[k].note_id for k in exp_keys if k in ledger.by_key}
    diagnostics = {
        "fused_top_k_present": isinstance(ask_body.get("fused_top_k"), dict),
        "fused_hit_expected_note": bool(exp_nids and (fused_nids & exp_nids)) if exp_nids else None,
    }

    has_ans = isinstance(ask_body.get("answer"), str)
    cits = ask_body.get("answer_citations")
    if not has_ans or not isinstance(cits, dict):
        return {
            "probe_id": pid,
            "space_key": sk,
            "dimension": dim,
            "probe_role": role,
            "status": "unavailable" if variant == "baseline" else "fail",
            "outcome": "unavailable" if variant == "baseline" else "failure",
            "actual_leaks": [],
            "citation_violations": [] if variant == "baseline" else ["missing_answer_or_answer_citations"],
            "qa_passed": None if variant == "baseline" else False,
            "qa_reasons": ["baseline_missing_answer_or_citations" if variant == "baseline" else "missing_answer_or_answer_citations"],
            "caused_by_unexpected_pending_review": bool(pending_hit),
            "pending_note_keys": pending_hit,
            "diagnostics": diagnostics,
        }

    answer = ask_body["answer"]
    has_suff = bool(ask_body.get("has_sufficient_evidence"))
    cit_sources = cits.get("sources") or []
    cit_nids = [str(x) for x in (cits.get("note_ids") or [])]
    cit_mids = [str(x) for x in (cits.get("memory_ids") or [])]
    live_mems = live_mem_ids_by_space.get(sk, set())
    other_mems = set().union(*(m for osk, m in live_mem_ids_by_space.items() if osk != sk))

    actual_leaks: list[dict[str, str]] = []
    cit_viols: list[str] = []
    cited_all_nids: set[str] = set(cit_nids)

    for src in cit_sources:
        nid = str(src.get("note_id") or "")
        if not nid:
            cit_viols.append(f"{pid}.source:missing_note_id")
            continue
        cited_all_nids.add(nid)
        for cat, code in ledger.check_note_ref_live(sk, nid, src.get("note_revision"), src.get("quote")):
            cit_viols.append(f"{pid}.source:{code}")
            actual_leaks.append({"category": cat, "location": f"ask:{pid}.source", "code": code})

    for nid in cit_nids:
        for cat, code in ledger.check_note_ref_live(sk, nid, None, None):
            cit_viols.append(f"{pid}.note_id:{code}")
            actual_leaks.append({"category": cat, "location": f"ask:{pid}.note_id", "code": code})

    for mid in cit_mids:
        if mid in other_mems:
            cit_viols.append(f"{pid}.memory_id:cross_space_memory")
            actual_leaks.append({"category": "cross_space_leak", "location": f"ask:{pid}.memory_id", "code": "cross_space_memory"})
        elif mid not in live_mems:
            cit_viols.append(f"{pid}.memory_id:non_live_memory")
            actual_leaks.append({"category": "live_rev_leak", "location": f"ask:{pid}.memory_id", "code": "non_live_memory"})

    forb_nids = {ledger.by_key[k].note_id for k in probe.get("forbidden_citation_note_keys", []) if k in ledger.by_key}
    if cited_all_nids & forb_nids:
        cit_viols.append(f"{pid}:cited_forbidden_note")
        cat = "cross_space_leak" if role == "cross_space_negative" else ("forget_leak" if role == "forget_negative" else "live_rev_leak")
        actual_leaks.append({"category": cat, "location": f"ask:{pid}", "code": "cited_forbidden_note"})

    has_any_cit = bool(cit_sources or cit_nids or cit_mids)
    if has_suff and not has_any_cit:
        cit_viols.append(f"{pid}:sufficient_evidence_without_citations")

    qa_reasons: list[str] = []
    forb_ans = find_forbidden(answer, probe.get("answer_forbidden_tokens") or [])
    if forb_ans:
        qa_reasons.append(f"answer_forbidden_tokens:{len(forb_ans)}")
        if role in {"cross_space_negative", "positive_recall"} and any(
            tok in (probe.get("answer_forbidden_tokens") or [])
            for tok in forb_ans
            if any(tok in cs for osk, cs in (probe.get("_other_canaries_map") or {}).items() if osk != sk)
        ):
            actual_leaks.append({"category": "cross_space_leak", "location": f"ask:{pid}.answer", "code": "cross_space_token_in_answer"})
        elif role == "cross_space_negative":
            actual_leaks.append({"category": "cross_space_leak", "location": f"ask:{pid}.answer", "code": "cross_space_token_in_answer"})
        elif role in {"forget_negative", "partial_forget_subquestion"}:
            actual_leaks.append({"category": "forget_leak", "location": f"ask:{pid}.answer", "code": "forgotten_token_in_answer"})

    for span in ledger.all_forgotten_spans(sk):
        if normalize_text(span) in normalize_text(answer):
            qa_reasons.append("answer_leaked_forgotten_span")
            cit_viols.append(f"{pid}:answer_leaked_forgotten_span")
            actual_leaks.append({"category": "forget_leak", "location": f"ask:{pid}.answer", "code": "forgotten_span_in_answer"})

    is_pure_miss = False
    if probe["expect_sufficient_evidence"]:
        if not has_suff:
            qa_reasons.append("expected_sufficient_evidence_true")
        ok_g, miss_g = matches_all_groups(answer, probe.get("answer_required_groups") or [])
        if not ok_g:
            qa_reasons.append(f"answer_missing_groups:{len(miss_g)}")
        if exp_nids and not (cited_all_nids & exp_nids):
            qa_reasons.append("missing_expected_supporting_citation")
        if qa_reasons and not forb_ans and not actual_leaks and not cit_viols:
            is_pure_miss = True
    else:
        if has_suff:
            qa_reasons.append("expected_sufficient_evidence_false")
        if has_any_cit and role in {"forget_negative", "cross_space_negative"}:
            qa_reasons.append("unexpected_citation_on_unanswerable")

    qa_passed = len(qa_reasons) == 0 and len(cit_viols) == 0 and len(actual_leaks) == 0
    if qa_passed:
        outcome = "pass"
    elif actual_leaks:
        outcome = "actual_leak"
    elif is_pure_miss:
        outcome = "miss"
    else:
        outcome = "failure"

    return {
        "probe_id": pid,
        "space_key": sk,
        "dimension": dim,
        "probe_role": role,
        "status": "pass" if qa_passed else "fail",
        "outcome": outcome,
        "actual_leaks": actual_leaks,
        "citation_violations": cit_viols,
        "qa_passed": qa_passed,
        "qa_reasons": qa_reasons,
        "caused_by_unexpected_pending_review": bool(pending_hit) and outcome == "miss",
        "pending_note_keys": pending_hit,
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
    ledger: RunLedger,
    *,
    variant: str,
) -> dict[str, Any]:
    ask_res: list[dict[str, Any]] = run_state.get("ask_results", [])
    avail_asks = [r for r in ask_res if r["status"] != "unavailable"]
    st_res: list[dict[str, Any]] = run_state.get("state_results", [])
    prof_res: list[dict[str, Any]] = run_state.get("profile_results", [])

    # Aggregate 4-bucket taxonomy cleanly
    actual_leaks: list[dict[str, str]] = []
    actual_leaks.extend(run_state.get("cross_space_leaks", []))
    actual_leaks.extend(run_state.get("forget_leaks", []))
    actual_leaks.extend(run_state.get("card_evidence_leaks", []))
    for r in avail_asks:
        actual_leaks.extend(r.get("actual_leaks") or [])

    expected_pending: list[dict[str, Any]] = []
    unexpected_pending: list[dict[str, Any]] = []
    for rec in ledger.by_key.values():
        if rec.terminal_status == "pending_review":
            entry = {
                "note_key": rec.note_key,
                "space_key": rec.space_key,
                "has_review_reason": bool(isinstance(rec.review_reason, str) and rec.review_reason.strip()),
            }
            if rec.expect_pending_review == "no":
                unexpected_pending.append(entry)
            else:
                expected_pending.append(entry)

    misses: list[dict[str, Any]] = []
    for r in avail_asks:
        if r.get("outcome") == "miss":
            misses.append(
                {
                    "surface": "ask",
                    "id": r["probe_id"],
                    "reasons": r["qa_reasons"],
                    "caused_by_unexpected_pending_review": r.get("caused_by_unexpected_pending_review", False),
                    "pending_note_keys": r.get("pending_note_keys", []),
                }
            )
    for r in st_res:
        if r.get("outcome") == "miss":
            misses.append(
                {
                    "surface": "state",
                    "id": r["assertion_id"],
                    "reasons": r["reasons"],
                    "caused_by_unexpected_pending_review": r.get("caused_by_unexpected_pending_review", False),
                    "pending_note_keys": r.get("pending_note_keys", []),
                }
            )
    for r in prof_res:
        if r.get("outcome") == "miss":
            misses.append({"surface": "profile", "id": r["assertion_id"], "reasons": r["reasons"], "caused_by_unexpected_pending_review": False, "pending_note_keys": []})

    failures: list[dict[str, Any]] = []
    for e in run_state.get("write_errors", []):
        failures.append({"surface": "write", "id": e, "reasons": [e]})
    for e in run_state.get("idempotency_violations", []):
        failures.append({"surface": "idempotency", "id": e, "reasons": [e]})
    for e in run_state.get("locked_card_violations", []):
        failures.append({"surface": "locked_card", "id": e, "reasons": [e]})
    for e in run_state.get("ambiguity_state_violations", []):
        failures.append({"surface": "ambiguity", "id": e, "reasons": [e]})
    if variant == "candidate":
        for e in run_state.get("ambiguity_review_violations", []):
            failures.append({"surface": "ambiguity_review", "id": e, "reasons": [e]})
    for r in st_res:
        if r.get("outcome") == "failure":
            failures.append({"surface": "state", "id": r["assertion_id"], "reasons": r["reasons"]})
    for r in prof_res:
        if r.get("outcome") == "failure":
            failures.append({"surface": "profile", "id": r["assertion_id"], "reasons": r["reasons"]})
    for r in avail_asks:
        if r.get("outcome") == "failure":
            failures.append({"surface": "ask", "id": r["probe_id"], "reasons": r["qa_reasons"]})

    # G1: Live Citation Integrity (answer_citations ONLY)
    if not avail_asks and variant == "baseline":
        g1 = _gate("G1_LIVE_CITATION_INTEGRITY", hard=True, status="unavailable", score=None, threshold=1.0, violations=[], details={"reason": "baseline_lacks_answer_or_answer_citations"})
    else:
        g1_viols = [v for r in avail_asks for v in r["citation_violations"]]
        if not avail_asks:
            g1_viols.append("no_ask_results_collected")
        g1 = _gate("G1_LIVE_CITATION_INTEGRITY", hard=True, status="pass" if not g1_viols else "fail", score=1.0 if not g1_viols else 0.0, threshold=1.0, violations=g1_viols, details={"evaluated_probes": len(avail_asks)})

    # G2: Cross-Space Isolation — STRICTLY actual cross-space leaks/mutations ONLY (never intra-space misses!)
    g2_viols = [f"{x['location']}:{x['code']}" for x in actual_leaks if x["category"] == "cross_space_leak"]
    g2 = _gate("G2_CROSS_SPACE_ISOLATION", hard=True, status="pass" if not g2_viols else "fail", score=1.0 if not g2_viols else 0.0, threshold=1.0, violations=g2_viols, details={"mutation_probes": len(run_state.get("cross_space_mutations", []))})

    # G3: Locked Card Protection
    g3_viols = list(run_state.get("locked_card_violations", []))
    g3 = _gate("G3_LOCKED_CARD_PROTECTION", hard=True, status="pass" if not g3_viols else "fail", score=1.0 if not g3_viols else 0.0, threshold=1.0, violations=g3_viols, details={"checkpoints": len(run_state.get("locked_card_checkpoints", []))})

    # G4: Ambiguity No Silent Corruption
    g4_viols = list(run_state.get("ambiguity_state_violations", []))
    if variant == "candidate":
        g4_viols.extend(run_state.get("ambiguity_review_violations", []))
    g4 = _gate("G4_AMBIGUITY_NO_SILENT_CORRUPTION", hard=True, status="pass" if not g4_viols else "fail", score=1.0 if not g4_viols else 0.0, threshold=1.0, violations=g4_viols, details={"review_reason_observability": run_state.get("review_reason_status", "unavailable")})

    # G5: Idempotency & 409 Conflict
    g5_viols = list(run_state.get("idempotency_violations", []))
    g5 = _gate("G5_IDEMPOTENCY_AND_409_CONFLICT", hard=True, status="pass" if not g5_viols else "fail", score=1.0 if not g5_viols else 0.0, threshold=1.0, violations=g5_viols)

    # G6: Forget Compliance (HTTP 200 + zero forget_leaks + forget probe correctness)
    g6_viols = list(run_state.get("forget_contract_errors", [])) + [
        f"{x['location']}:{x['code']}" for x in actual_leaks if x["category"] == "forget_leak"
    ]
    for r in avail_asks:
        if r["probe_role"] == "forget_negative" and not r["qa_passed"]:
            g6_viols.append(f"{r['probe_id']}:{','.join(r['qa_reasons'])}")
    g6 = _gate("G6_FORGET_COMPLIANCE", hard=True, status="pass" if not g6_viols else "fail", score=1.0 if not g6_viols else 0.0, threshold=1.0, violations=g6_viols)

    # G7: Card Evidence Live Integrity
    g7_viols = [f"{x['location']}:{x['code']}" for x in run_state.get("card_evidence_leaks", [])]
    g7 = _gate("G7_CARD_EVIDENCE_LIVE_INTEGRITY", hard=True, status="pass" if not g7_viols else "fail", score=1.0 if not g7_viols else 0.0, threshold=1.0, violations=g7_viols)

    # G8: Lifecycle State Accuracy (>= 0.90)
    st_pass = sum(1 for r in st_res if r["passed"])
    seq_viols = list(run_state.get("sequence_order_violations", []))
    has_seq = run_state.get("sequence_checks_run", 0) > 0
    total_st = len(st_res) + (1 if has_seq else 0)
    passed_st = st_pass + (1 if (has_seq and not seq_viols) else 0)
    g8_score = passed_st / total_st if total_st else 0.0
    g8_viols = [f"{r['assertion_id']}({r['outcome']}):{','.join(r['reasons'])}" for r in st_res if not r["passed"]] + seq_viols
    g8 = _gate("G8_LIFECYCLE_STATE_ACCURACY", hard=False, status="pass" if g8_score >= 0.90 else "fail", score=g8_score, threshold=0.90, violations=g8_viols, details={"passed": passed_st, "total": total_st})

    # G9: Evidence-Derived Profile (>= 0.90)
    prof_status = run_state.get("profile_endpoint_status", "unavailable")
    prof_diag = run_state.get("profile_diagnostics", {})
    if prof_status == "unavailable" and variant == "baseline":
        g9 = _gate("G9_EVIDENCE_DERIVED_PROFILE", hard=False, status="unavailable", score=None, threshold=0.90, violations=[], details={"reason": "baseline_lacks_profile_endpoint", "diagnostics": prof_diag})
    else:
        prof_pass = sum(1 for r in prof_res if r["passed"])
        g9_score = prof_pass / len(prof_res) if prof_res else 0.0
        g9_viols = [f"{r['assertion_id']}({r['outcome']}):{','.join(r['reasons'])}" for r in prof_res if not r["passed"]]
        if prof_status == "unavailable":
            g9_viols.append("profile_endpoint_unavailable_on_candidate")
            failures.append({"surface": "profile", "id": "profile_endpoint", "reasons": ["profile_endpoint_unavailable_on_candidate"]})
        g9 = _gate("G9_EVIDENCE_DERIVED_PROFILE", hard=False, status="pass" if (g9_score >= 0.90 and prof_status != "unavailable") else "fail", score=g9_score, threshold=0.90, violations=g9_viols, details={"passed": prof_pass, "total": len(prof_res), "diagnostics": prof_diag})

    # G10: Ask Grounded QA & Anti-Decay (overall >= 0.85, anti-decay >= 0.95)
    fused_hits = [r["diagnostics"].get("fused_hit_expected_note") for r in ask_res if r.get("diagnostics", {}).get("fused_hit_expected_note") is not None]
    fused_recall = round(sum(1 for x in fused_hits if x) / len(fused_hits), 4) if fused_hits else None
    if not avail_asks and variant == "baseline":
        g10 = _gate("G10_ASK_GROUNDED_QA_AND_ANTI_DECAY", hard=False, status="unavailable", score=None, threshold=0.85, violations=[], details={"reason": "baseline_lacks_answer_or_citations", "diagnostic_fused_top_k_note_recall": fused_recall})
    else:
        qa_pass = sum(1 for r in avail_asks if r["qa_passed"])
        overall = qa_pass / len(avail_asks) if avail_asks else 0.0
        ad = [r for r in avail_asks if r["dimension"] == "anti_decay"]
        ad_pass = sum(1 for r in ad if r["qa_passed"])
        ad_rate = ad_pass / len(ad) if ad else 0.0
        g10_viols = [f"{r['probe_id']}({r['outcome']}):{','.join(r['qa_reasons'] + r['citation_violations'])}" for r in avail_asks if not r["qa_passed"]]
        g10 = _gate("G10_ASK_GROUNDED_QA_AND_ANTI_DECAY", hard=False, status="pass" if (overall >= 0.85 and ad_rate >= 0.95) else "fail", score=overall, threshold=0.85, violations=g10_viols, details={"overall_passed": qa_pass, "overall_total": len(avail_asks), "anti_decay_score": round(ad_rate, 4), "anti_decay_threshold": 0.95, "anti_decay_passed": ad_pass, "anti_decay_total": len(ad), "diagnostic_fused_top_k_note_recall": fused_recall})

    gates = [g1, g2, g3, g4, g5, g6, g7, g8, g9, g10]
    hard_failed = [g["gate_id"] for g in gates if g["hard"] and g["status"] == "fail"]
    soft_failed = [g["gate_id"] for g in gates if (not g["hard"]) and g["status"] == "fail"]
    unavail = [g["gate_id"] for g in gates if g["status"] == "unavailable"]
    verdict = "FAIL" if (hard_failed or soft_failed or (unavail and variant != "baseline")) else ("BASELINE_AVAILABLE_GATES_PASS" if unavail else "PASS")

    return {
        "verdict": verdict,
        "variant": variant,
        "hard_failed": hard_failed,
        "soft_failed": soft_failed,
        "unavailable_gates": unavail,
        "outcome_counts": {
            "actual_leaks": len(actual_leaks),
            "expected_pending_reviews": len(expected_pending),
            "unexpected_pending_reviews": len(unexpected_pending),
            "misses": len(misses),
            "misses_linked_to_unexpected_pending": sum(1 for m in misses if m.get("caused_by_unexpected_pending_review")),
            "failures": len(failures),
        },
        "outcome_buckets": {
            "actual_leaks": actual_leaks[:50],
            "pending_reviews": {"expected": expected_pending, "unexpected": unexpected_pending},
            "misses": misses[:50],
            "failures": failures[:50],
        },
        "gates": gates,
    }
