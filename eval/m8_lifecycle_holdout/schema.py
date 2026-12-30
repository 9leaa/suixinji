"""Holdout dataset schema, loopback guard, and freeze manifest verification."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from eval.m8_lifecycle_holdout import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)

ISO_OFFSET_08_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
SPACE_PREFIX_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$")
SENSITIVE_PATTERNS = (
    re.compile(r"\b1[3-9]\d{9}\b"),
    re.compile(r"\b\d{17}[\dXx]\b"),
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
)
ALLOWED_STEP_KINDS = {
    "post_note",
    "post_note_async",
    "poll_notes",
    "replay_note",
    "conflict_note",
    "put_note",
    "forget_note",
    "lock_card",
    "cross_space_mutation_probe",
    "checkpoint_tasks",
    "checkpoint_ambiguity",
    "checkpoint_locked_card",
}


def validate_loopback_url(base_url: str) -> str:
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("base_url must be a non-empty loopback HTTP URL")
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise ValueError(f"Missing hostname: {base_url!r}")
    host = parsed.hostname.lower()
    if host != "localhost":
        try:
            ip = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError(f"Non-loopback host rejected: {host!r}") from exc
        if not ip.is_loopback:
            raise ValueError(f"Non-loopback IP rejected: {host!r}")
    if parsed.path not in ("", "/"):
        raise ValueError(f"base_url must not include sub-path: {parsed.path!r}")
    return cleaned


def validate_space_prefix(space_prefix: str) -> str:
    if not isinstance(space_prefix, str) or not SPACE_PREFIX_RE.match(space_prefix):
        raise ValueError("space_prefix must match ^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$")
    return space_prefix


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_freeze_manifest(manifest_path: Path, repo_root: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_map: dict[str, str] = manifest.get("sha256", {})
    mismatches: list[dict[str, str]] = []
    for rel_path, expected_hash in expected_map.items():
        full_path = repo_root / rel_path
        if not full_path.exists():
            mismatches.append({"path": rel_path, "expected": expected_hash, "actual": "<MISSING>"})
            continue
        actual = sha256_file(full_path)
        if actual != expected_hash:
            mismatches.append({"path": rel_path, "expected": expected_hash, "actual": actual})
    return {"ok": len(mismatches) == 0 and len(expected_map) > 0, "checked_files": len(expected_map), "mismatches": mismatches}


def _check_no_sensitive(text: str, loc: str) -> None:
    for pat in SENSITIVE_PATTERNS:
        if pat.search(text):
            raise ValueError(f"Sensitive pattern at {loc}")


def load_dataset(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_dataset(data)
    return data


def validate_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or len(spaces) < 2:
        raise ValueError("Dataset requires at least 2 spaces")
    space_set = set(spaces)
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("Dataset requires non-empty steps")

    note_contents: dict[str, str] = {}
    seen_idem: set[str] = set()
    post_count = put_count = replay_count = conflict_count = 0
    forget_whole = forget_span = lock_count = xmut_count = 0

    for i, s in enumerate(steps):
        k = s.get("kind")
        if k not in ALLOWED_STEP_KINDS:
            raise ValueError(f"steps[{i}] invalid kind: {k!r}")
        if k in ("post_note", "post_note_async"):
            post_count += 1
            nk, sk = s["note_key"], s["space_key"]
            if s.get("user_id", "owner") != "owner":
                raise ValueError(f"steps[{i}] single-owner policy violated")
            if sk not in space_set or nk in note_contents:
                raise ValueError(f"steps[{i}] invalid space or duplicate note_key")
            if not ISO_OFFSET_08_RE.match(s["event_time"]):
                raise ValueError(f"steps[{i}] invalid ISO8601 +08:00 event_time")
            ik = s["idempotency_key"]
            if ik in seen_idem:
                raise ValueError(f"Duplicate idempotency_key: {ik!r}")
            _check_no_sensitive(s["content"], f"steps[{i}].content")
            seen_idem.add(ik)
            note_contents[nk] = s["content"]
        elif k == "replay_note":
            replay_count += 1
            if s["target_note_key"] not in note_contents:
                raise ValueError(f"steps[{i}] unknown replay target")
        elif k == "conflict_note":
            conflict_count += 1
            tk = s["target_note_key"]
            if tk not in note_contents or s["different_content"] == note_contents[tk]:
                raise ValueError(f"steps[{i}] invalid conflict_note")
            _check_no_sensitive(s["different_content"], f"steps[{i}].different_content")
        elif k == "put_note":
            put_count += 1
            tk, ik = s["target_note_key"], s["idempotency_key"]
            if tk not in note_contents or ik in seen_idem:
                raise ValueError(f"steps[{i}] invalid put_note")
            _check_no_sensitive(s["new_content"], f"steps[{i}].new_content")
            seen_idem.add(ik)
            note_contents[tk] = s["new_content"]
        elif k == "forget_note":
            tk = s["target_note_key"]
            if tk not in note_contents:
                raise ValueError(f"steps[{i}] unknown forget target")
            span = s.get("span_to_forget", "")
            if span == "":
                forget_whole += 1
            else:
                forget_span += 1
                if span not in note_contents[tk]:
                    raise ValueError(f"steps[{i}] span_to_forget not substring of {tk}")
        elif k == "lock_card":
            lock_count += 1
        elif k == "cross_space_mutation_probe":
            xmut_count += 1
            if s["attacker_space_key"] == s["victim_space_key"]:
                raise ValueError(f"steps[{i}] attacker and victim spaces must differ")

    total_writes = post_count + put_count
    if not (MIN_WRITES_PER_VARIANT <= total_writes <= MAX_WRITES_PER_VARIANT):
        raise ValueError(f"total writes {total_writes} outside [{MIN_WRITES_PER_VARIANT}, {MAX_WRITES_PER_VARIANT}]")

    probes = data.get("ask_probes", [])
    if not (MIN_QA_PROBES <= len(probes) <= MAX_QA_PROBES):
        raise ValueError(f"QA probes {len(probes)} outside [{MIN_QA_PROBES}, {MAX_QA_PROBES}]")
    seen_pids: set[str] = set()
    for p in probes:
        pid = p["probe_id"]
        if pid in seen_pids or p["space_key"] not in space_set:
            raise ValueError(f"Invalid probe {pid!r}")
        seen_pids.add(pid)
        _check_no_sensitive(p["query"], f"probe:{pid}")
        for nk in p.get("expected_supporting_note_keys", []) + p.get("forbidden_citation_note_keys", []):
            if nk not in note_contents:
                raise ValueError(f"probe {pid} references unknown note_key {nk!r}")

    return {
        "spaces": len(spaces),
        "unique_post_writes": post_count,
        "put_edit_writes": put_count,
        "total_synthetic_writes": total_writes,
        "replay_probes": replay_count,
        "conflict_409_probes": conflict_count,
        "forget_whole_ops": forget_whole,
        "forget_substring_ops": forget_span,
        "lock_card_ops": lock_count,
        "cross_space_mutation_probes": xmut_count,
        "state_assertions": len(data.get("state_assertions", [])),
        "profile_assertions": len(data.get("profile_assertions", [])),
        "ask_probes": len(probes),
    }
