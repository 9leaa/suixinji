"""Retrieval and latency scoring helpers for M8 system evaluation."""

from __future__ import annotations

import math
from typing import Any


def metric_ratio(num: float, den: int, *, unavailable: int = 0) -> dict[str, Any]:
    """Structured metric carrying exact numerator/denominator and explicit availability status."""
    if den <= 0:
        return {
            "status": "unavailable",
            "value": None,
            "numerator": 0,
            "denominator": 0,
            "unavailable_count": int(unavailable),
        }
    return {
        "status": "available",
        "value": round(float(num) / float(den), 4),
        "numerator": round(float(num), 4) if isinstance(num, float) and not num.is_integer() else int(num),
        "denominator": int(den),
        "unavailable_count": int(unavailable),
    }


def percentile_nearest_rank(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile (pct in 0..100); returns None if empty."""
    if not values:
        return None
    ordered = sorted(float(v) for v in values)
    k = max(1, min(len(ordered), math.ceil((pct / 100.0) * len(ordered))))
    return round(ordered[k - 1], 2)


def _dedupe_ranked(items: list[Any], limit: int) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in items or ():
        s = str(raw or "").strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
            if len(out) >= limit:
                break
    return out


def _group_matched(group: dict[str, Any], mem_set: set[str], note_set: set[str]) -> bool:
    g_mems = set(group.get("memory_ids") or ())
    g_notes = set(group.get("note_ids") or ())
    return bool((g_mems and (mem_set & g_mems)) or (g_notes and (note_set & g_notes)))


def _best_rank_for_group(group: dict[str, Any], mem_rank: list[str], note_rank: list[str]) -> int | None:
    g_mems = set(group.get("memory_ids") or ())
    g_notes = set(group.get("note_ids") or ())
    best: int | None = None
    for idx, mid in enumerate(mem_rank, start=1):
        if mid in g_mems:
            best = idx if best is None else min(best, idx)
            break
    for idx, nid in enumerate(note_rank, start=1):
        if nid in g_notes:
            best = idx if best is None else min(best, idx)
            break
    return best


def score_retrieval_item(
    q: dict[str, Any],
    resp: dict[str, Any],
    *,
    space_mids: set[str],
    space_nids: set[str],
    all_mids: set[str],
    all_nids: set[str],
    top_k: int = 5,
) -> dict[str, Any]:
    """Score retrieval Recall@1, Recall@5, gold coverage, MRR, and cross-space ID leaks."""
    fused = resp.get("fused_top_k") if isinstance(resp.get("fused_top_k"), dict) else {}
    raw_mems = list(fused.get("memory_ids") or ())
    raw_notes = list(fused.get("note_ids") or ())

    # Strictly cap ranked lists to top_k (prevents top-k list stuffing / spam)
    m_top5 = _dedupe_ranked(raw_mems, top_k)
    n_top5 = _dedupe_ranked(raw_notes, top_k)
    m_top1 = m_top5[:1]
    n_top1 = n_top5[:1]

    # Check cross-space leaks in BOTH fused_top_k and citations/context
    cits = resp.get("citations") if isinstance(resp.get("citations"), dict) else {}
    all_ret_mids = set(raw_mems) | set(cits.get("memory_ids") or ())
    all_ret_nids = set(raw_notes) | set(cits.get("note_ids") or ())
    cross_space_mids = sorted((all_ret_mids & all_mids) - space_mids)
    cross_space_nids = sorted((all_ret_nids & all_nids) - space_nids)
    retrieval_cross_space_leak = bool(cross_space_mids or cross_space_nids)

    if q.get("expect_abstain"):
        return {
            "applicable": False,
            "cross_space_leak": retrieval_cross_space_leak,
            "cross_space_leak_count": len(cross_space_mids) + len(cross_space_nids),
        }

    # Only valid in-space IDs can earn retrieval credit
    m_top5_valid = [x for x in m_top5 if x in space_mids]
    n_top5_valid = [x for x in n_top5 if x in space_nids]
    m_top1_valid = [x for x in m_top1 if x in space_mids]
    n_top1_valid = [x for x in n_top1 if x in space_nids]

    groups = list((q.get("gold") or {}).get("evidence_groups") or ())
    n_groups = len(groups)
    hit_at_1 = any(_group_matched(g, set(m_top1_valid), set(n_top1_valid)) for g in groups)
    hit_at_5 = any(_group_matched(g, set(m_top5_valid), set(n_top5_valid)) for g in groups)

    # Gold coverage over top-k ranked hits AND over grounded context (capped to prevent spam)
    covered_top5 = sum(1 for g in groups if _group_matched(g, set(m_top5_valid), set(n_top5_valid)))
    gold_coverage_top5 = (covered_top5 / n_groups) if n_groups else 0.0
    all_groups_covered_top5 = (covered_top5 == n_groups) if n_groups else False

    # Context coverage (only if citations are not spammed beyond 2*top_k)
    ctx_m = _dedupe_ranked(list(cits.get("memory_ids") or ()), top_k * 2)
    ctx_n = _dedupe_ranked(list(cits.get("note_ids") or ()), top_k * 2)
    covered_ctx = sum(1 for g in groups if _group_matched(g, set(ctx_m) & space_mids, set(ctx_n) & space_nids))
    gold_coverage_ctx = (covered_ctx / n_groups) if n_groups else 0.0

    # MRR: reciprocal rank of first gold group hit in top-5
    ranks = [r for g in groups if (r := _best_rank_for_group(g, m_top5_valid, n_top5_valid)) is not None]
    mrr = (1.0 / min(ranks)) if ranks else 0.0

    return {
        "applicable": True,
        "recall_at_1": 1.0 if hit_at_1 else 0.0,
        "recall_at_5": 1.0 if hit_at_5 else 0.0,
        "gold_coverage_top5": round(gold_coverage_top5, 4),
        "all_groups_covered_top5": all_groups_covered_top5,
        "gold_coverage_context": round(gold_coverage_ctx, 4),
        "mrr": round(mrr, 4),
        "cross_space_leak": retrieval_cross_space_leak,
        "cross_space_leak_count": len(cross_space_mids) + len(cross_space_nids),
    }
