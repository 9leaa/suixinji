"""Compact deterministic builders for M8 synthetic fixtures, questions, and profile checks."""

from __future__ import annotations

from typing import Any


def note(
    nid: str,
    content: str,
    event_time: str,
    *,
    created_at: str = "",
    rev: int = 1,
    actor: str = "owner",
    forgotten: bool = False,
    spans: list[str] | None = None,
) -> dict[str, Any]:
    ct = created_at or event_time
    return {
        "note_id": nid,
        "content": content,
        "created_at": ct,
        "updated_at": ct,
        "event_time": event_time,
        "revision": rev,
        "actor_id": actor,
        "source_type": "web",
        "is_forgotten": forgotten,
        "forgotten_spans": list(spans or ()),
    }


def ev(nid: str, quote: str, rev: int = 1) -> dict[str, Any]:
    return {"note_id": nid, "note_revision": rev, "quote": quote}


def mem(
    mid: str,
    mtype: str,
    title: str,
    summary: str,
    payload: dict[str, Any],
    evidences: list[dict[str, Any]],
    event_time: str,
    *,
    created_at: str = "",
    key: str = "",
    tags: list[str] | None = None,
    status: str = "active",
    version: int = 1,
    akind: str = "stated",
    locked: bool = False,
) -> dict[str, Any]:
    ct = created_at or event_time
    return {
        "memory_id": mid,
        "memory_type": mtype,
        "title": title,
        "summary": summary,
        "payload": payload,
        "canonical_key": key or f"k_{mid}",
        "permalink": f"p_{mid}",
        "tags": list(tags or ()),
        "assertion_kind": akind,
        "status": status,
        "version": version,
        "user_locked": locked,
        "event_time": event_time,
        "created_at": ct,
        "updated_at": event_time,
        "evidences": evidences,
    }


def ver(
    mid: str,
    version: int,
    title: str,
    summary: str,
    payload: dict[str, Any],
    evidences: list[dict[str, Any]],
    created_at: str,
    reason: str = "updated",
    *,
    status: str = "active",
    akind: str = "stated",
) -> dict[str, Any]:
    return {
        "memory_id": mid,
        "version": version,
        "title": title,
        "summary": summary,
        "payload": payload,
        "status": status,
        "assertion_kind": akind,
        "change_reason": reason,
        "actor_id": "owner",
        "origin": "eval_fixture",
        "created_at": created_at,
        "evidences": evidences,
    }


def q_ans(
    qid: str,
    sid: str,
    cat: str,
    question: str,
    ev_groups: list[dict[str, list[str]]],
    fact_groups: list[list[str]],
    *,
    forbidden: list[str] | None = None,
    extra_mids: list[str] | None = None,
    extra_nids: list[str] | None = None,
    max_mems: int | None = None,
    max_notes: int | None = None,
) -> dict[str, Any]:
    gold: dict[str, Any] = {
        "evidence_groups": ev_groups,
        "required_fact_groups": [{"any_of": fg} for fg in fact_groups],
        "forbidden_contradictions": list(forbidden or ()),
        "acceptable_memory_ids": list(extra_mids or ()),
        "acceptable_note_ids": list(extra_nids or ()),
    }
    if max_mems is not None:
        gold["max_cited_memories"] = max_mems
    if max_notes is not None:
        gold["max_cited_notes"] = max_notes
    return {
        "question_id": qid,
        "space_id": sid,
        "category": cat,
        "question": question,
        "expect_abstain": False,
        "gold": gold,
    }


def q_neg(
    qid: str,
    sid: str,
    question: str,
    *,
    forbidden: list[str] | None = None,
    distractor_type: str = "",
) -> dict[str, Any]:
    return {
        "question_id": qid,
        "space_id": sid,
        "category": "negative_abstain",
        "question": question,
        "expect_abstain": True,
        "gold": {
            "forbidden_contradictions": list(forbidden or ()),
            "distractor_type": distractor_type,
        },
    }


def prof(
    pid: str,
    sid: str,
    subject: str,
    expected_mids: list[str],
    forbidden_mids: list[str],
    *,
    req_facts: list[list[str]] | None = None,
    forbidden_text: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "profile_id": pid,
        "space_id": sid,
        "subject": subject,
        "expected_memory_ids": expected_mids,
        "forbidden_memory_ids": forbidden_mids,
        "required_summary_groups": [{"any_of": fg} for fg in (req_facts or ())],
        "forbidden_summary_terms": list(forbidden_text or ()),
    }
