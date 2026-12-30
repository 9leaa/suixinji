"""Shared data contracts and permalink utilities for memory extraction and storage."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any

_SLUG_CLEAN_RE = re.compile(r"[^\w\u4e00-\u9fff\-]+", re.UNICODE)
_MULTI_DASH_RE = re.compile(r"-{2,}")


@dataclass(frozen=True)
class ExtractedRelation:
    relation_type: str
    target: str
    context: str = ""


@dataclass(frozen=True)
class ExtractedMemoryCandidate:
    memory_type: str  # "task" | "preference" | "semantic" | "episodic"
    title: str
    summary: str
    canonical_key: str
    payload: dict[str, Any]
    mutation_hint: str = "upsert"  # "upsert" | "complete_task" | "cancel_task" | "reopen_task"
    tags: tuple[str, ...] = field(default_factory=tuple)
    assertion_kind: str = "stated"
    relations: tuple[ExtractedRelation, ...] = field(default_factory=tuple)
    event_time: str = ""
    quote: str = ""


def extract_round_marker(val: str) -> str:
    m = re.search(r"第([一二三四五六七八九十\d]+)(?:轮|期|版|次)", val)
    if not m:
        return ""
    return {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5"}.get(m.group(1), m.group(1))


def slugify_permalink(memory_type: str, title: str, fallback_suffix: str = "") -> str:
    prefix_map = {
        "task": "tasks",
        "preference": "preferences",
        "semantic": "facts",
        "episodic": "episodes",
    }
    folder = prefix_map.get(memory_type, "notes")
    raw = _SLUG_CLEAN_RE.sub("-", title.strip().lower()).strip("-")
    raw = _MULTI_DASH_RE.sub("-", raw)
    if not raw:
        raw = f"item-{hashlib.sha1(title.encode('utf-8')).hexdigest()[:8]}"
    if len(raw) > 48:
        raw = raw[:48].rstrip("-")
    if fallback_suffix:
        raw = f"{raw}-{fallback_suffix}"
    return f"{folder}/{raw}"
