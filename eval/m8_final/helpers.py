"""Strict literal-quote helper guaranteeing every non-forgotten evidence quote is an exact substring."""

from __future__ import annotations

from typing import Any


def visible_text(note_obj: dict[str, Any]) -> str:
    if note_obj.get("is_forgotten"):
        return ""
    txt = str(note_obj.get("content") or "")
    for span in note_obj.get("forgotten_spans") or ():
        if span:
            txt = txt.replace(str(span), "[REDACTED]")
    return txt


def ev_exact(notes_by_id: dict[str, dict[str, Any]], nid: str, quote: str) -> dict[str, Any]:
    """Create EvidenceRef while enforcing exact live-revision & literal-substring invariants."""
    if nid not in notes_by_id:
        raise ValueError(f"Unknown note_id {nid!r}")
    n = notes_by_id[nid]
    q = str(quote or "")
    if not q.strip():
        raise ValueError(f"Empty quote for {nid!r}")
    if not n.get("is_forgotten"):
        vis = visible_text(n)
        if q not in vis:
            raise ValueError(f"Non-substring quote for {nid!r}: {q!r} not in {vis!r}")
    return {"note_id": nid, "note_revision": int(n.get("revision") or 1), "quote": q}
