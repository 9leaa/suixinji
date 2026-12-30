"""Final Phase B validation & grading extensions reusing holdout gates."""

from __future__ import annotations

import re
from typing import Any

from eval.m8_lifecycle_final import (
    MAX_WRITES_PER_VARIANT,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_lifecycle_holdout.gates import RunLedger, evaluate_all_gates
from eval.m8_lifecycle_holdout.schema import (
    ALLOWED_STEP_KINDS,
    ISO_OFFSET_08_RE,
    SENSITIVE_PATTERNS,
)

CREDENTIAL_WORDS_RE = re.compile(r"(密码|口令|暗号|密钥|token|password|secret|保险箱|暗锁|银行卡号|验证码)", re.IGNORECASE)


def validate_final_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or len(spaces) < 2:
        raise ValueError("Dataset requires at least 2 spaces")
    space_set = set(spaces)
    steps = data.get("steps") or []
    note_contents: dict[str, str] = {}
    seen_idem: set[str] = set()
    post_c = put_c = replay_c = conflict_c = f_whole = f_span = lock_c = xmut_c = 0

    for i, s in enumerate(steps):
        k = s.get("kind")
        if k not in ALLOWED_STEP_KINDS:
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
                raise ValueError(f"Credential language forbidden in final suite: steps[{i}]")
            seen_idem.add(s["idempotency_key"])
            note_contents[nk] = s["content"]
        elif k == "replay_note":
            replay_c += 1
            if s["target_note_key"] not in note_contents:
                raise ValueError(f"steps[{i}] unknown replay target")
        elif k == "conflict_note":
            conflict_c += 1
            tk = s["target_note_key"]
            if tk not in note_contents or s["different_content"] == note_contents[tk]:
                raise ValueError(f"steps[{i}] invalid conflict_note")
            if CREDENTIAL_WORDS_RE.search(s["different_content"]):
                raise ValueError(f"Credential language in conflict_note steps[{i}]")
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

    total_writes = post_c + put_c
    if not (MIN_WRITES_PER_VARIANT <= total_writes <= MAX_WRITES_PER_VARIANT):
        raise ValueError(f"total writes {total_writes} outside [{MIN_WRITES_PER_VARIANT}, {MAX_WRITES_PER_VARIANT}]")

    prof_asserts = data.get("profile_assertions", [])
    scopes = {pa.get("profile_scope") for pa in prof_asserts}
    if not {"self", "named_third_person"}.issubset(scopes):
        raise ValueError("Final suite must test both 'self' and 'named_third_person' profiles")

    probes = data.get("ask_probes", [])
    seen_pids: set[str] = set()
    for p in probes:
        pid = p["probe_id"]
        if pid in seen_pids or p["space_key"] not in space_set:
            raise ValueError(f"Invalid probe {pid!r}")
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
        "cross_space_mutation_probes": xmut_c,
        "state_assertions": len(data.get("state_assertions", [])),
        "profile_assertions": len(prof_asserts),
        "ask_probes": len(probes),
    }


def evaluate_final_gates(
    run_state: dict[str, Any],
    ledger: RunLedger,
    *,
    variant: str,
) -> dict[str, Any]:
    """Reuses holdout gates while separating admission_failures from actual_leaks & adding G9 scope split."""
    res = evaluate_all_gates(run_state, ledger, variant=variant)
    admission_failures: list[dict[str, Any]] = list(run_state.get("admission_failures", []))

    # Ensure admission failures (e.g. HTTP 422 on write) are explicitly isolated from actual_leaks & write failures
    res["outcome_counts"]["admission_failures"] = len(admission_failures)
    res["outcome_buckets"]["admission_failures"] = admission_failures[:50]

    # Attach separate self vs named_third_person breakdown to G9 without altering G9 threshold/scoring
    prof_res: list[dict[str, Any]] = run_state.get("profile_results", [])
    scope_split: dict[str, dict[str, Any]] = {}
    for scope in ("self", "named_third_person"):
        subset = [r for r in prof_res if r.get("profile_scope") == scope]
        passed = sum(1 for r in subset if r.get("passed"))
        scope_split[scope] = {
            "passed": passed,
            "total": len(subset),
            "score": round(passed / len(subset), 4) if subset else None,
        }
    for g in res["gates"]:
        if g["gate_id"] == "G9_EVIDENCE_DERIVED_PROFILE":
            g["details"]["scope_breakdown"] = scope_split
        elif g["gate_id"] == "G6_FORGET_COMPLIANCE":
            g["details"]["admission_blocked_forget_targets"] = [
                af["note_key"] for af in admission_failures if af.get("is_forget_target")
            ]
    return res
