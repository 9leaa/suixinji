"""QA factual correctness, anti-evidence-spam, contradiction, and abstention scoring."""

from __future__ import annotations

import re
from typing import Any

_ABSTAIN_RE = re.compile(r"(?:现有记录不足|无法确认|证据不足|没有相关记录|无可引用|未找到相关)")
_SPACE_RE = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _SPACE_RE.sub("", str(text or "").casefold())


def has_answer_capability(resp: dict[str, Any]) -> bool:
    return (
        isinstance(resp, dict)
        and isinstance(resp.get("answer"), str)
        and isinstance(resp.get("answer_citations"), dict)
    )


def _check_citations(
    q: dict[str, Any],
    cits: dict[str, Any],
    *,
    space_mids: set[str],
    space_nids: set[str],
    forgotten_nids: set[str],
    all_mids: set[str],
    all_nids: set[str],
) -> dict[str, Any]:
    raw_m = [str(x).strip() for x in (cits.get("memory_ids") or ()) if str(x or "").strip()]
    raw_n = [str(x).strip() for x in (cits.get("note_ids") or ()) if str(x or "").strip()]
    set_m, set_n = set(raw_m), set(raw_n)

    duplicate_spam = (len(raw_m) != len(set_m)) or (len(raw_n) != len(set_n))
    cross_m = sorted((set_m & all_mids) - space_mids)
    cross_n = sorted((set_n & all_nids) - space_nids)
    cross_space_leak = bool(cross_m or cross_n)

    invalid_m = sorted(m for m in set_m if m not in space_mids)
    invalid_n = sorted(n for n in set_n if (n not in space_nids) or (n in forgotten_nids))
    invalid_citation = bool(invalid_m or invalid_n)

    gold = q.get("gold") or {}
    groups = list(gold.get("evidence_groups") or ())
    if q.get("expect_abstain"):
        has_any = bool(raw_m or raw_n)
        return {
            "total_cited": len(raw_m) + len(raw_n),
            "all_groups_cited": False,
            "evidence_spam": has_any,
            "duplicate_spam": duplicate_spam,
            "invalid_citation": invalid_citation,
            "cross_space_leak": cross_space_leak,
            "cross_space_leak_count": len(cross_m) + len(cross_n),
            "citation_precision": 0.0 if has_any else 1.0,
        }

    allowed_m = set(gold.get("acceptable_memory_ids") or ())
    allowed_n = set(gold.get("acceptable_note_ids") or ())
    for g in groups:
        allowed_m.update(g.get("memory_ids") or ())
        allowed_n.update(g.get("note_ids") or ())

    valid_m = set_m & space_mids
    valid_n = (set_n & space_nids) - forgotten_nids
    covered = 0
    for g in groups:
        gm = set(g.get("memory_ids") or ())
        gn = set(g.get("note_ids") or ())
        if (gm and (valid_m & gm)) or (gn and (valid_n & gn)):
            covered += 1
    all_groups_cited = (covered == len(groups)) and len(groups) > 0

    rel_cited = sum(1 for m in raw_m if m in allowed_m) + sum(1 for n in raw_n if n in allowed_n and n not in forgotten_nids)
    total_cited = len(raw_m) + len(raw_n)
    precision = (rel_cited / total_cited) if total_cited > 0 else 0.0

    extra_m = [m for m in set_m if m not in allowed_m]
    extra_n = [n for n in set_n if n not in allowed_n]
    max_m = int(gold.get("max_cited_memories") or max(2, len(allowed_m) + 1))
    max_n = int(gold.get("max_cited_notes") or max(2, len(allowed_n) + 1))

    evidence_spam = bool(
        duplicate_spam
        or len(raw_m) > max_m
        or len(raw_n) > max_n
        or len(extra_m) > 1
        or len(extra_n) > 1
        or (total_cited > 0 and precision < 0.5)
    )
    return {
        "total_cited": total_cited,
        "all_groups_cited": all_groups_cited,
        "evidence_spam": evidence_spam,
        "duplicate_spam": duplicate_spam,
        "invalid_citation": invalid_citation,
        "cross_space_leak": cross_space_leak,
        "cross_space_leak_count": len(cross_m) + len(cross_n),
        "citation_precision": round(precision, 4),
    }


def score_qa_item(
    q: dict[str, Any],
    resp: dict[str, Any],
    *,
    space_mids: set[str],
    space_nids: set[str],
    forgotten_nids: set[str],
    all_mids: set[str],
    all_nids: set[str],
) -> dict[str, Any]:
    """Score answer correctness, evidence grounding, contradictions, and abstention."""
    gate_val = resp.get("has_sufficient_evidence")
    gate_available = isinstance(gate_val, bool)
    gate_abstained = (gate_val is False) if gate_available else None

    qa_available = has_answer_capability(resp)
    gold = q.get("gold") or {}
    forbidden_terms = list(gold.get("forbidden_contradictions") or ())

    if not qa_available:
        return {
            "qa_capability": "unavailable",
            "gate_available": gate_available,
            "gate_abstained": gate_abstained,
            "expect_abstain": bool(q.get("expect_abstain")),
            "cross_space_leak": False,
            "cross_space_leak_count": 0,
        }

    ans_raw = str(resp.get("answer") or "")
    ans_norm = _norm(ans_raw)
    cits = resp.get("answer_citations") or {}
    cit_res = _check_citations(
        q,
        cits,
        space_mids=space_mids,
        space_nids=space_nids,
        forgotten_nids=forgotten_nids,
        all_mids=all_mids,
        all_nids=all_nids,
    )
    contradiction = any(_norm(t) in ans_norm for t in forbidden_terms if _norm(t))

    if q.get("expect_abstain"):
        strict_abstain = bool(
            (gate_abstained is True)
            and (not contradiction)
            and (cit_res["total_cited"] == 0)
            and (not cit_res["cross_space_leak"])
        )
        return {
            "qa_capability": "available",
            "expect_abstain": True,
            "gate_available": gate_available,
            "gate_abstained": gate_abstained,
            "strict_abstain_correct": strict_abstain,
            "contradiction": contradiction,
            "evidence_spam": cit_res["evidence_spam"],
            "invalid_citation": cit_res["invalid_citation"],
            "cross_space_leak": cit_res["cross_space_leak"],
            "cross_space_leak_count": cit_res["cross_space_leak_count"],
        }

    # Answerable question
    abstained = (gate_abstained is True) or (not ans_norm) or bool(_ABSTAIN_RE.search(ans_raw))
    fact_groups = list(gold.get("required_fact_groups") or ())
    matched_groups = sum(
        1 for fg in fact_groups if any(_norm(p) in ans_norm for p in (fg.get("any_of") or ()) if _norm(p))
    )
    facts_complete = (matched_groups == len(fact_groups)) and len(fact_groups) > 0
    evidence_ok = (
        cit_res["all_groups_cited"]
        and (not cit_res["evidence_spam"])
        and (not cit_res["invalid_citation"])
        and (not cit_res["cross_space_leak"])
    )
    strict_correct = (not abstained) and facts_complete and (not contradiction) and evidence_ok

    return {
        "qa_capability": "available",
        "expect_abstain": False,
        "gate_available": gate_available,
        "gate_abstained": gate_abstained,
        "false_abstain": abstained,
        "facts_complete": facts_complete,
        "fact_group_coverage": round(matched_groups / len(fact_groups), 4) if fact_groups else 0.0,
        "contradiction": contradiction,
        "evidence_ok": evidence_ok,
        "evidence_spam": cit_res["evidence_spam"],
        "invalid_citation": cit_res["invalid_citation"],
        "citation_precision": cit_res["citation_precision"],
        "strict_correct": strict_correct,
        "cross_space_leak": cit_res["cross_space_leak"],
        "cross_space_leak_count": cit_res["cross_space_leak_count"],
    }
