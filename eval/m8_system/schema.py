"""Dataset schema & static integrity validator for M8 system benchmark.

Validates:
- Strictly opaque, non-leaking IDs (spaces, notes, memories, questions, profile checks).
- Full compatibility with `PostgresMergedMemoryEngine.load_space_fixture`.
- Referential integrity (every evidence note_id, memory_version memory_id, gold ID exists in the target space).
- Global uniqueness of note_id and memory_id across all isolated spaces (PostgreSQL PK constraint).
- Zero sensitive-data triggers (`core.sensitive.contains_sensitive_data`).
- Minimum benchmark coverage (>=2 isolated spaces, >=48 questions, >=6 profile checks, all required categories).
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any

from core.sensitive import contains_sensitive_data

VALID_MEMORY_TYPES = frozenset({"semantic", "preference", "task", "episodic"})
VALID_MEMORY_STATUSES = frozenset({"active", "superseded", "invalidated", "forgotten", "archived"})
VALID_QUESTION_CATEGORIES = frozenset(
    {
        "current_fact",
        "time_change_current",
        "time_change_history",
        "conditioned_preference",
        "task_state",
        "episodic_recall",
        "third_party_person",
        "compositional",
        "negative_abstain",
    }
)

# Strict opaque ID patterns prevent semantic leakage of ground truth or labels into IDs.
OPAQUE_SPACE_ID_RE = re.compile(r"^m8_sp_[0-9]{2}$")
OPAQUE_NOTE_ID_RE = re.compile(r"^m8_s[0-9]{2}_n[0-9]{3}$")
OPAQUE_MEMORY_ID_RE = re.compile(r"^m8_s[0-9]{2}_m[0-9]{3}$")
OPAQUE_QUESTION_ID_RE = re.compile(r"^m8_q[0-9]{3}$")
OPAQUE_PROFILE_ID_RE = re.compile(r"^m8_p[0-9]{2}$")

MIN_SPACES = 2
MIN_QUESTIONS = 48
MIN_PROFILE_CHECKS = 6


def load_dataset(path: Path | str) -> dict[str, Any]:
    raw = Path(path).read_text(encoding="utf-8")
    return json.loads(raw)


def _check_iso(value: str, label: str, errors: list[str]) -> None:
    if not value:
        errors.append(f"Empty timestamp at {label}")
        return
    try:
        datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"Invalid ISO timestamp at {label}: {value!r}")


def validate_dataset(dataset: dict[str, Any], *, enforce_minimums: bool = True) -> dict[str, Any]:
    """Validate dataset schema, fixture compatibility, privacy, and opacity.

    Returns a non-sensitive summary dict with `ok: bool`, `errors: list[str]`, and aggregate counts.
    Never echoes fixture texts or gold answers into the returned summary.
    """
    errors: list[str] = []

    spaces = dataset.get("spaces") or []
    questions = dataset.get("questions") or []
    profiles = dataset.get("profile_checks") or []

    if enforce_minimums:
        if len(spaces) < MIN_SPACES:
            errors.append(f"Expected >= {MIN_SPACES} spaces, got {len(spaces)}")
        if len(questions) < MIN_QUESTIONS:
            errors.append(f"Expected >= {MIN_QUESTIONS} questions, got {len(questions)}")
        if len(profiles) < MIN_PROFILE_CHECKS:
            errors.append(f"Expected >= {MIN_PROFILE_CHECKS} profile_checks, got {len(profiles)}")

    seen_space_ids: set[str] = set()
    global_note_ids: set[str] = set()
    global_memory_ids: set[str] = set()
    space_index: dict[str, dict[str, Any]] = {}

    total_notes = 0
    total_memories = 0
    total_versions = 0
    forgotten_notes = 0

    for s_idx, sp in enumerate(spaces):
        sid = str(sp.get("space_id") or "")
        if not OPAQUE_SPACE_ID_RE.match(sid):
            errors.append(f"Space #{s_idx} has non-opaque space_id: {sid!r}")
        if sid in seen_space_ids:
            errors.append(f"Duplicate space_id: {sid!r}")
        seen_space_ids.add(sid)

        raw_notes = sp.get("raw_notes") or []
        memories = sp.get("memories") or []
        versions = sp.get("memory_versions") or []
        note_map: dict[str, dict[str, Any]] = {}
        mem_map: dict[str, dict[str, Any]] = {}
        ver_pairs: set[tuple[str, int]] = set()

        for n in raw_notes:
            nid = str(n.get("note_id") or "")
            if not OPAQUE_NOTE_ID_RE.match(nid):
                errors.append(f"Non-opaque note_id in {sid}: {nid!r}")
            if nid in global_note_ids:
                errors.append(f"Duplicate global note_id: {nid!r}")
            global_note_ids.add(nid)
            note_map[nid] = n
            total_notes += 1
            if bool(n.get("is_forgotten", False)):
                forgotten_notes += 1
            content = str(n.get("content") or "")
            if not content.strip():
                errors.append(f"Empty note content at {nid}")
            if contains_sensitive_data(content):
                errors.append(f"Note {nid} triggers sensitive data filter")
            _check_iso(str(n.get("created_at") or ""), f"{nid}.created_at", errors)
            _check_iso(str(n.get("event_time") or n.get("created_at") or ""), f"{nid}.event_time", errors)

        for m in memories:
            mid = str(m.get("memory_id") or "")
            if not OPAQUE_MEMORY_ID_RE.match(mid):
                errors.append(f"Non-opaque memory_id in {sid}: {mid!r}")
            if mid in global_memory_ids:
                errors.append(f"Duplicate global memory_id: {mid!r}")
            global_memory_ids.add(mid)
            mem_map[mid] = m
            total_memories += 1

            mtype = str(m.get("memory_type") or "")
            if mtype not in VALID_MEMORY_TYPES:
                errors.append(f"Invalid memory_type at {mid}: {mtype!r}")
            status = str(m.get("status") or "active")
            if status not in VALID_MEMORY_STATUSES:
                errors.append(f"Invalid status at {mid}: {status!r}")
            title = str(m.get("title") or "")
            summary = str(m.get("summary") or "")
            if not title.strip() or not summary.strip():
                errors.append(f"Missing title/summary at {mid}")
            if contains_sensitive_data(title) or contains_sensitive_data(summary):
                errors.append(f"Memory {mid} triggers sensitive data filter")
            _check_iso(str(m.get("created_at") or ""), f"{mid}.created_at", errors)
            _check_iso(str(m.get("event_time") or m.get("updated_at") or m.get("created_at") or ""), f"{mid}.event_time", errors)
            evs = m.get("evidences") or []
            if not evs:
                errors.append(f"Memory {mid} has no evidences")
            for ev in evs:
                enid = str(ev.get("note_id") or "")
                if enid not in note_map:
                    errors.append(f"Memory {mid} cites missing note_id {enid!r} in {sid}")
            if mtype == "task":
                p = m.get("payload") or {}
                if p.get("task_status") not in {"todo", "done"}:
                    errors.append(f"Task {mid} invalid task_status: {p.get('task_status')!r}")
            if mtype == "preference":
                p = m.get("payload") or {}
                if not p.get("target"):
                    errors.append(f"Preference {mid} missing payload.target")

        for v in versions:
            vmid = str(v.get("memory_id") or "")
            vnum = int(v.get("version") or 0)
            if vmid not in mem_map:
                errors.append(f"Version cites missing memory_id {vmid!r} in {sid}")
            if vnum < 1:
                errors.append(f"Invalid version number at {vmid}: {vnum}")
            if (vmid, vnum) in ver_pairs:
                errors.append(f"Duplicate memory_version ({vmid}, v{vnum})")
            ver_pairs.add((vmid, vnum))
            total_versions += 1
            _check_iso(str(v.get("created_at") or ""), f"{vmid}.v{vnum}.created_at", errors)
            for ev in v.get("evidences") or []:
                enid = str(ev.get("note_id") or "")
                if enid not in note_map:
                    errors.append(f"Version ({vmid}, v{vnum}) cites missing note_id {enid!r}")

        space_index[sid] = {
            "notes": note_map,
            "memories": mem_map,
            "versions": ver_pairs,
        }

    seen_qids: set[str] = set()
    category_counts: Counter[str] = Counter()
    space_q_counts: Counter[str] = Counter()
    answerable_count = 0
    negative_count = 0

    for q in questions:
        qid = str(q.get("question_id") or "")
        if not OPAQUE_QUESTION_ID_RE.match(qid):
            errors.append(f"Non-opaque question_id: {qid!r}")
        if qid in seen_qids:
            errors.append(f"Duplicate question_id: {qid!r}")
        seen_qids.add(qid)

        sid = str(q.get("space_id") or "")
        if sid not in space_index:
            errors.append(f"Question {qid} references unknown space_id {sid!r}")
            continue
        sp_idx = space_index[sid]
        space_q_counts[sid] += 1

        cat = str(q.get("category") or "")
        if cat not in VALID_QUESTION_CATEGORIES:
            errors.append(f"Question {qid} has invalid category {cat!r}")
        category_counts[cat] += 1

        qtext = str(q.get("question") or "")
        if not qtext.strip():
            errors.append(f"Question {qid} has empty text")
        if contains_sensitive_data(qtext):
            errors.append(f"Question {qid} triggers sensitive data filter")

        expect_abstain = bool(q.get("expect_abstain", False))
        gold = q.get("gold") or {}
        if expect_abstain:
            negative_count += 1
            if gold.get("required_fact_groups"):
                errors.append(f"Negative question {qid} should not have required_fact_groups")
            if gold.get("evidence_groups"):
                errors.append(f"Negative question {qid} should not have gold evidence_groups")
        else:
            answerable_count += 1
            ev_groups = gold.get("evidence_groups") or []
            if not ev_groups:
                errors.append(f"Answerable question {qid} missing gold.evidence_groups")
            for g_i, grp in enumerate(ev_groups):
                m_any = list(grp.get("memory_ids") or [])
                n_any = list(grp.get("note_ids") or [])
                if not m_any and not n_any:
                    errors.append(f"Question {qid} evidence_group[{g_i}] is empty")
                for mid in m_any:
                    if mid not in sp_idx["memories"]:
                        errors.append(f"Question {qid} gold memory_id {mid!r} not in {sid}")
                for nid in n_any:
                    if nid not in sp_idx["notes"]:
                        errors.append(f"Question {qid} gold note_id {nid!r} not in {sid}")
            fact_groups = gold.get("required_fact_groups") or []
            if not fact_groups:
                errors.append(f"Answerable question {qid} missing gold.required_fact_groups")
            for f_i, fg in enumerate(fact_groups):
                if not (fg.get("any_of") or []):
                    errors.append(f"Question {qid} required_fact_groups[{f_i}] is empty")

        for allowed_mid in gold.get("acceptable_memory_ids") or []:
            if allowed_mid not in sp_idx["memories"]:
                errors.append(f"Question {qid} acceptable_memory_id {allowed_mid!r} not in {sid}")
        for allowed_nid in gold.get("acceptable_note_ids") or []:
            if allowed_nid not in sp_idx["notes"]:
                errors.append(f"Question {qid} acceptable_note_id {allowed_nid!r} not in {sid}")

    if enforce_minimums:
        for req_cat in VALID_QUESTION_CATEGORIES:
            if category_counts[req_cat] < 2:
                errors.append(f"Category {req_cat} has fewer than 2 questions ({category_counts[req_cat]})")

    seen_pids: set[str] = set()
    profile_space_counts: Counter[str] = Counter()
    for p in profiles:
        pid = str(p.get("profile_id") or "")
        if not OPAQUE_PROFILE_ID_RE.match(pid):
            errors.append(f"Non-opaque profile_id: {pid!r}")
        if pid in seen_pids:
            errors.append(f"Duplicate profile_id: {pid!r}")
        seen_pids.add(pid)

        sid = str(p.get("space_id") or "")
        if sid not in space_index:
            errors.append(f"Profile check {pid} references unknown space_id {sid!r}")
            continue
        sp_idx = space_index[sid]
        profile_space_counts[sid] += 1

        if not str(p.get("subject") or "").strip():
            errors.append(f"Profile check {pid} has empty subject")
        for mid in p.get("expected_memory_ids") or []:
            if mid not in sp_idx["memories"]:
                errors.append(f"Profile check {pid} expected_memory_id {mid!r} not in {sid}")
        for mid in p.get("forbidden_memory_ids") or []:
            if mid not in global_memory_ids:
                errors.append(f"Profile check {pid} forbidden_memory_id {mid!r} not in dataset")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "dataset": str(dataset.get("dataset") or ""),
        "version": str(dataset.get("version") or ""),
        "counts": {
            "spaces": len(spaces),
            "raw_notes": total_notes,
            "forgotten_notes": forgotten_notes,
            "memories": total_memories,
            "memory_versions": total_versions,
            "questions_total": len(questions),
            "questions_answerable": answerable_count,
            "questions_negative": negative_count,
            "profile_checks": len(profiles),
            "questions_by_category": dict(sorted(category_counts.items())),
            "questions_by_space": dict(sorted(space_q_counts.items())),
            "profiles_by_space": dict(sorted(profile_space_counts.items())),
        },
    }
