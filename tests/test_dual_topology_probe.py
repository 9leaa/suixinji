"""Offline contracts for the bounded two-shard Qwen probe. No service calls."""
from hashlib import sha256

import pytest

from eval.probe_dual_topology import SCENARIOS, messages, new_space, recheck, run, timings, verify


def test_probe_limits_unique_inputs_and_balances_both_owners():
    assert len(SCENARIOS) == 16
    texts = {t for i in range(len(SCENARIOS)) for t in messages(i)}
    assert len(texts) == 48
    for owner in [0, 1]:
        sid, slot = new_space(owner)
        assert sha256(sid.encode()).digest()[0] == slot
        assert slot // 128 == owner
    for count in (0, 3, 17):
        with pytest.raises(ValueError):
            run(1, count)
    assert timings([.008, .020, .001]) == {"p50_ms": 8, "p95_ms": 20, "p99_ms": 20}


def test_read_only_recheck_rejects_duplicates_unrelated_spaces_and_wrong_shards_before_reads(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("invalid recheck must not open a connection")

    monkeypatch.setattr("eval.probe_dual_topology.httpx.Client", reject)
    cases = [dict(owner=i % 2, space_id=new_space(i % 2)[0]) for i in range(4)]
    for wrong in (cases[1], dict(cases[3], owner=0), dict(cases[3], space_id="another_space"),
                  dict(cases[3], space_id=new_space(0)[0])):
        with pytest.raises(ValueError):
            recheck(1, {"cases": cases[:3] + [wrong]})


def test_probe_rejects_a_matching_answer_with_the_wrong_revision_or_source():
    _, old, new, title = SCENARIOS[0]
    docs = messages(0)
    receipts = [dict(note_id=str(i), revision=1, sequence_no=i+1) for i in range(3)]
    task = dict(title=title, version=3, task_status="done",
                payload=dict(close_reason="completed", due_at="2026-12-23T16:00:00+08:00"))
    def supplied(answer, *indices):
        sources = [dict(note_id=str(i), note_revision=1, quote=docs[i]) for i in indices]
        return dict(has_sufficient_evidence=True, answer=answer,
                    answer_citations=dict(sources=sources, note_ids=[s["note_id"] for s in sources]))

    user = "不喜欢桂花茶"
    answers = [supplied(new, 1), supplied(old, 0), supplied(user, 2), supplied(title+"已完成 2026-12-23", 0, 1, 2)]
    def score():
        return verify(0, receipts, [task], {"summary": new}, {"summary": user}, answers)

    assert all(score().values())
    answers[0]["answer_citations"]["sources"][0]["note_revision"] = 2
    answers[1]["answer_citations"]["sources"][0]["quote"] = docs[1]
    answers[3]["answer_citations"]["sources"].pop()
    assert {k for k, ok in score().items() if not ok} == {"current", "past", "task_qa"}
