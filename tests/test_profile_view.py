"""Contract tests for profile projection, subject aliases, and current view rendering."""

from dataclasses import replace

from memory import profile_view as pv
from memory.pg_evidence_store import EvidenceRef, MemoryCardView


def card(key, text, kind="semantic", **payload):
    return MemoryCardView(
        key,
        "s",
        kind,
        text,
        text,
        payload,
        event_time="2024-06-15",
        evidences=(EvidenceRef("n-" + key, 1, text),),
    )


def test_subject_labels_and_nicknames_require_explicit_quoted_support():
    decorated = "表弟吴浩（大家都喊他阿浩）"
    assert pv.person_labels(decorated) == {"表弟吴浩", "表弟", "吴浩"}
    assert pv.explicit_alias(decorated, decorated + "在码头值班") == "阿浩"
    assert not pv.explicit_alias(decorated, "他今天在码头值班")
    for other in ("吴浩（二组）", "吴浩（不再叫小明）", "吴浩（外号可能是小明）"):
        assert pv.person_name(other) == other


def test_profile_keeps_current_assertion_without_old_move_history():
    c = card("addr", "白杨从兰州搬到平凉", subject="白杨", predicate="residence", value="平凉")
    old = EvidenceRef("n-origin", quote="白杨住兰州")
    c = replace(c, evidences=(old, *c.evidences), scope={"current_source_note_id": "n-addr"})
    view = pv.current_view(c)
    assert view.summary == "白杨的居住地是平凉"
    assert [e.note_id for e in view.evidences] == ["n-addr"]


def test_profile_assertions_suppress_withdrawn_and_conflict_on_equal_timestamps():
    a = card("r1", "我住杭州", subject="user", predicate="residence", value="杭州")
    b = card("r2", "我住苏州", subject="user", predicate="residence", value="苏州")
    active, conflicts = pv.profile_assertions([a, b])
    assert not active and len(conflicts) == 1
    newer = replace(b, event_time="2025-01-01")
    active, conflicts = pv.profile_assertions([a, newer])
    assert not conflicts and [c.memory_id for c in active] == ["r2"]
