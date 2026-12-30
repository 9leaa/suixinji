"""Dataset schema, loopback URL guard, and freeze integrity validation."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from eval.m8_lifecycle import (
    MAX_MESSAGES_PER_VARIANT,
    MIN_MESSAGES_PER_VARIANT,
    PROTOCOL_VERSION,
)

ISO_OFFSET_08_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$"
)
SPACE_PREFIX_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$")
SENSITIVE_PATTERNS = (
    re.compile(r"\b1[3-9]\d{9}\b"),  # CN mobile phone
    re.compile(r"\b\d{17}[\dXx]\b"),  # CN resident ID
    re.compile(r"sk-[A-Za-z0-9]{16,}"),  # API key-like token
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),  # email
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
    """Strictly enforce loopback-only HTTP URLs (no LAN/remote/production)."""
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("base_url must be a non-empty loopback HTTP URL")
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if not parsed.hostname:
        raise ValueError(f"Missing hostname in URL: {base_url!r}")
    host = parsed.hostname.lower()
    if host != "localhost":
        try:
            ip = ipaddress.ip_address(host)
        except ValueError as exc:
            raise ValueError(
                f"Non-loopback host rejected for black-box safety: {host!r}"
            ) from exc
        if not ip.is_loopback:
            raise ValueError(
                f"Non-loopback IP rejected for black-box safety: {host!r}"
            )
    if parsed.path not in ("", "/"):
        raise ValueError(
            f"base_url must not include a sub-path (got {parsed.path!r})"
        )
    return cleaned


def validate_space_prefix(space_prefix: str) -> str:
    """Validate unique fresh space prefix."""
    if not isinstance(space_prefix, str) or not SPACE_PREFIX_RE.match(space_prefix):
        raise ValueError(
            "space_prefix must match ^[A-Za-z0-9][A-Za-z0-9._-]{1,63}$"
        )
    return space_prefix


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_freeze_manifest(manifest_path: Path, repo_root: Path) -> dict[str, Any]:
    """Verify every SHA-256 entry in a freeze manifest against disk."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_map: dict[str, str] = manifest.get("sha256", {})
    mismatches: list[dict[str, str]] = []
    verified: dict[str, str] = {}
    for rel_path, expected_hash in expected_map.items():
        full_path = repo_root / rel_path
        if not full_path.exists():
            mismatches.append(
                {
                    "path": rel_path,
                    "expected": expected_hash,
                    "actual": "<MISSING>",
                }
            )
            continue
        actual_hash = sha256_file(full_path)
        verified[rel_path] = actual_hash
        if actual_hash != expected_hash:
            mismatches.append(
                {
                    "path": rel_path,
                    "expected": expected_hash,
                    "actual": actual_hash,
                }
            )
    return {
        "ok": len(mismatches) == 0 and len(expected_map) > 0,
        "checked_files": len(expected_map),
        "mismatches": mismatches,
        "verified": verified,
    }


def load_dataset(path: Path) -> dict[str, Any]:
    """Load and strictly validate a Phase B lifecycle dataset."""
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_dataset(data)
    return data


def _check_no_sensitive_text(text: str, location: str) -> None:
    for pat in SENSITIVE_PATTERNS:
        if pat.search(text):
            raise ValueError(f"Sensitive/PII pattern found at {location}")


def validate_dataset(data: dict[str, Any]) -> dict[str, int]:
    """Validate dataset integrity and return structural counts."""
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(
            f"Unexpected protocol_version: {data.get('protocol_version')!r}"
        )
    spaces = data.get("spaces")
    if not isinstance(spaces, list) or len(spaces) < 2:
        raise ValueError("Dataset must define at least 2 logical spaces")
    space_set = set(spaces)

    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("Dataset must contain non-empty steps list")

    note_contents: dict[str, str] = {}
    note_spaces: dict[str, str] = {}
    idem_keys_by_note: dict[str, str] = {}
    seen_idem_keys: set[str] = set()
    post_count = 0
    put_count = 0
    forget_whole_count = 0
    forget_span_count = 0
    replay_count = 0
    conflict_count = 0
    lock_count = 0
    cross_space_probe_count = 0

    for idx, step in enumerate(steps):
        kind = step.get("kind")
        if kind not in ALLOWED_STEP_KINDS:
            raise ValueError(f"steps[{idx}] invalid kind: {kind!r}")

        if kind in ("post_note", "post_note_async"):
            post_count += 1
            note_key = step["note_key"]
            space_key = step["space_key"]
            content = step["content"]
            event_time = step["event_time"]
            idem_key = step["idempotency_key"]
            user_id = step.get("user_id", "owner")
            if user_id != "owner":
                raise ValueError(
                    f"steps[{idx}] single-owner policy violated: user_id={user_id!r}"
                )
            if space_key not in space_set:
                raise ValueError(f"steps[{idx}] unknown space_key: {space_key!r}")
            if note_key in note_contents:
                raise ValueError(f"Duplicate note_key: {note_key!r}")
            if not ISO_OFFSET_08_RE.match(event_time):
                raise ValueError(
                    f"steps[{idx}] event_time must be ISO8601 +08:00: {event_time!r}"
                )
            if idem_key in seen_idem_keys:
                raise ValueError(f"Duplicate idempotency_key on POST: {idem_key!r}")
            _check_no_sensitive_text(content, f"steps[{idx}].content")
            seen_idem_keys.add(idem_key)
            note_contents[note_key] = content
            note_spaces[note_key] = space_key
            idem_keys_by_note[note_key] = idem_key

        elif kind == "replay_note":
            replay_count += 1
            target = step["target_note_key"]
            if target not in note_contents:
                raise ValueError(f"steps[{idx}] unknown replay target: {target!r}")

        elif kind == "conflict_note":
            conflict_count += 1
            target = step["target_note_key"]
            if target not in note_contents:
                raise ValueError(f"steps[{idx}] unknown conflict target: {target!r}")
            alt_content = step["different_content"]
            if alt_content == note_contents[target]:
                raise ValueError(
                    f"steps[{idx}] conflict_note must supply different content"
                )
            _check_no_sensitive_text(alt_content, f"steps[{idx}].different_content")

        elif kind == "put_note":
            put_count += 1
            target = step["target_note_key"]
            if target not in note_contents:
                raise ValueError(f"steps[{idx}] unknown put target: {target!r}")
            new_content = step["new_content"]
            idem_key = step["idempotency_key"]
            if idem_key in seen_idem_keys:
                raise ValueError(f"Duplicate idempotency_key on PUT: {idem_key!r}")
            _check_no_sensitive_text(new_content, f"steps[{idx}].new_content")
            seen_idem_keys.add(idem_key)
            note_contents[target] = new_content

        elif kind == "forget_note":
            target = step["target_note_key"]
            if target not in note_contents:
                raise ValueError(f"steps[{idx}] unknown forget target: {target!r}")
            span = step.get("span_to_forget", "")
            if span == "":
                forget_whole_count += 1
            else:
                forget_span_count += 1
                if span not in note_contents[target]:
                    raise ValueError(
                        f"steps[{idx}] span_to_forget is not an exact substring of {target}"
                    )

        elif kind == "lock_card":
            lock_count += 1
            if step["space_key"] not in space_set:
                raise ValueError(f"steps[{idx}] unknown space_key")

        elif kind == "cross_space_mutation_probe":
            cross_space_probe_count += 1
            if step["attacker_space_key"] not in space_set:
                raise ValueError(f"steps[{idx}] unknown attacker_space_key")
            if step["victim_space_key"] not in space_set:
                raise ValueError(f"steps[{idx}] unknown victim_space_key")
            if step["attacker_space_key"] == step["victim_space_key"]:
                raise ValueError(f"steps[{idx}] attacker and victim spaces must differ")

    if not (MIN_MESSAGES_PER_VARIANT <= post_count <= MAX_MESSAGES_PER_VARIANT):
        raise ValueError(
            f"Unique POST message count {post_count} outside "
            f"[{MIN_MESSAGES_PER_VARIANT}, {MAX_MESSAGES_PER_VARIANT}]"
        )
    total_text_messages = post_count + put_count
    if not (MIN_MESSAGES_PER_VARIANT <= total_text_messages <= MAX_MESSAGES_PER_VARIANT):
        raise ValueError(
            f"Total synthetic message count (POST+PUT={total_text_messages}) outside "
            f"[{MIN_MESSAGES_PER_VARIANT}, {MAX_MESSAGES_PER_VARIANT}]"
        )

    ask_probes = data.get("ask_probes", [])
    if not isinstance(ask_probes, list) or not ask_probes:
        raise ValueError("Dataset must define non-empty ask_probes")
    seen_probe_ids: set[str] = set()
    for p_idx, probe in enumerate(ask_probes):
        pid = probe["probe_id"]
        if pid in seen_probe_ids:
            raise ValueError(f"Duplicate probe_id: {pid!r}")
        seen_probe_ids.add(pid)
        if probe["space_key"] not in space_set:
            raise ValueError(f"ask_probes[{p_idx}] unknown space_key")
        _check_no_sensitive_text(probe["query"], f"ask_probes[{p_idx}].query")
        for nk in probe.get("expected_supporting_note_keys", []):
            if nk not in note_contents:
                raise ValueError(
                    f"ask_probes[{p_idx}] unknown supporting note_key: {nk!r}"
                )
        for nk in probe.get("forbidden_citation_note_keys", []):
            if nk not in note_contents:
                raise ValueError(
                    f"ask_probes[{p_idx}] unknown forbidden note_key: {nk!r}"
                )

    return {
        "spaces": len(spaces),
        "unique_post_messages": post_count,
        "put_edit_messages": put_count,
        "total_synthetic_messages": total_text_messages,
        "replay_probes": replay_count,
        "conflict_409_probes": conflict_count,
        "forget_whole_ops": forget_whole_count,
        "forget_substring_ops": forget_span_count,
        "lock_card_ops": lock_count,
        "cross_space_mutation_probes": cross_space_probe_count,
        "state_assertions": len(data.get("state_assertions", [])),
        "profile_assertions": len(data.get("profile_assertions", [])),
        "ask_probes": len(ask_probes),
    }
