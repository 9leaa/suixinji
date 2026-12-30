"""Standardized T2 extraction output contract for fair comparison across rule, single-LLM, host-dual, and M5-dual extractors."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NormalizedCandidate:
    memory_type: str  # "task" | "preference" | "semantic" | "episodic"
    summary: str
    evidence_span: str
    title: str = ""
    branch: str = ""  # "A" | "B" | "single" | "rule"
    mutation_hint: str = "upsert"
    intent: str = "auto"
    # Strictly structured fields (scored WITHOUT falling back to summary/raw quote!)
    assignee: str = ""
    due_expression: str = ""  # Verbatim relative/calendar time phrase (e.g. "明天下午三点")
    due_at_iso: str = ""      # Normalized ISO datetime (e.g. "2026-12-29T15:00:00+08:00")
    polarity: str = ""        # "positive" | "negative" | "neutral" | "uncertain" | ""
    conditions: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    event_time: str = ""
    unresolved_reason: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class DeferredFragment:
    fragment: str
    reason: str
    branch: str = ""
    hint: str = ""


@dataclass
class T2EvalResult:
    case_id: str
    mode: str
    # Explicit M5 T2 status: "empty" | "ready" | "needs_context" | "mixed" | "t1_rejected" | "error"
    t2_status: str
    independent_candidates: list[NormalizedCandidate] = field(default_factory=list)
    deferred_fragments: list[DeferredFragment] = field(default_factory=list)
    # Whether this implementation would erroneously trigger T3 resolve() on a legitimately empty message (e.g. `or None`)
    would_misroute_empty_to_t3: bool = False
    llm_calls: int = 0
    tokens_used: int = 0
    latency_ms: float = 0.0
    branch_a_ms: float | None = None
    branch_b_ms: float | None = None
    overlap_ratio: float | None = None
    error: str = ""
    meta: dict[str, Any] = field(default_factory=dict)
