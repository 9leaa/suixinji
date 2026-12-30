"""Person profile precision, recall, schema, and subject/space leak scoring."""

from __future__ import annotations

import re
from typing import Any

_SELF_ALIASES = frozenset({"user", "self", "owner", "用户", "我", "本人", "我自己"})
_SPACE_RE = re.compile(r"\s+")
_REQUIRED_CARD_KEYS = frozenset({"memory_id", "space_id", "memory_type", "title", "summary", "payload"})


def _norm(text: str) -> str:
    return _SPACE_RE.sub("", str(text or "").casefold())


def _canonical_subject(value: Any) -> str:
    s = str(value or "user").strip().casefold()
    return "user" if s in _SELF_ALIASES else s


def score_profile_item(
    check: dict[str, Any],
    record: dict[str, Any],
    *,
    space_mids: set[str],
    all_mids: set[str],
    mem_subject_map: dict[str, str],
) -> dict[str, Any]:
    """Score one GET /api/profile check; absent endpoint is marked unavailable, not wrong."""
    if record.get("capability_unavailable"):
        return {"status": "unavailable"}
    if record.get("error"):
        return {"status": "error", "error": str(record.get("error"))}

    resp = record.get("response")
    if not isinstance(resp, dict) or not isinstance(resp.get("items"), list) or not isinstance(resp.get("summary"), str):
        return {"status": "error", "error": "invalid_profile_response_schema"}

    items = resp["items"]
    summary = str(resp.get("summary") or "")
    summary_norm = _norm(summary)
    req_subj = _canonical_subject(check["subject"])
    req_space = str(check["space_id"])

    exp = set(check.get("expected_memory_ids") or ())
    forb = set(check.get("forbidden_memory_ids") or ())

    raw_mids: list[str] = []
    schema_errors = 0
    subject_leaks = 0
    cross_space_leaks = 0
    forbidden_card_leaks = 0

    for item in items:
        if not isinstance(item, dict) or not _REQUIRED_CARD_KEYS.issubset(item.keys()):
            schema_errors += 1
            if not isinstance(item, dict):
                continue
        mid = str(item.get("memory_id") or item.get("id") or "").strip()
        if not mid:
            schema_errors += 1
            continue
        raw_mids.append(mid)

        item_space = str(item.get("space_id") or "")
        is_cross_space = (item_space and item_space != req_space) or (mid in all_mids and mid not in space_mids)
        if is_cross_space:
            cross_space_leaks += 1

        # Determine true subject from fixture ground truth first, falling back to item payload
        true_subj = mem_subject_map.get(mid)
        if true_subj is None:
            p = item.get("payload") if isinstance(item.get("payload"), dict) else {}
            mtype = str(item.get("memory_type") or "")
            true_subj = _canonical_subject(p.get("assignee" if mtype == "task" else "subject"))
        if true_subj != req_subj:
            subject_leaks += 1

        if mid in forb:
            forbidden_card_leaks += 1

    duplicate_spam = len(raw_mids) != len(set(raw_mids))
    unique_mids = set(raw_mids)
    tp = len(unique_mids & exp)
    # Count both non-expected IDs and duplicate IDs as false positives
    fp = len(raw_mids) - tp
    fn = len(exp - unique_mids)

    if exp:
        precision = (tp / len(raw_mids)) if raw_mids else 0.0
        recall = tp / len(exp)
        f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    else:
        # Absent subject check: empty items is perfect; any returned item is a leak/FP
        precision = 1.0 if len(raw_mids) == 0 else 0.0
        recall = None
        f1 = None

    req_groups = list(check.get("required_summary_groups") or ())
    matched_sum = sum(
        1 for fg in req_groups if any(_norm(t) in summary_norm for t in (fg.get("any_of") or ()) if _norm(t))
    )
    summary_cov = (matched_sum / len(req_groups)) if req_groups else None
    summary_leak = any(_norm(t) in summary_norm for t in (check.get("forbidden_summary_terms") or ()) if _norm(t))

    any_leak = bool(subject_leaks or cross_space_leaks or forbidden_card_leaks or summary_leak)
    return {
        "status": "available",
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "expected_count": len(exp),
        "returned_count": len(raw_mids),
        "precision": round(precision, 4),
        "recall": round(recall, 4) if recall is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
        "duplicate_spam": duplicate_spam,
        "schema_errors": schema_errors,
        "subject_leak_items": subject_leaks,
        "cross_space_leak_items": cross_space_leaks,
        "forbidden_card_leak_items": forbidden_card_leaks,
        "summary_leak": summary_leak,
        "summary_fact_coverage": round(summary_cov, 4) if summary_cov is not None else None,
        "any_leak": any_leak,
        "exact_clean": (fp == 0 and fn == 0 and not any_leak and schema_errors == 0),
    }
