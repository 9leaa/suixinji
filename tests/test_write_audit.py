from datetime import datetime, timedelta, timezone
from hashlib import sha256

import httpx
import pytest

from eval.audit_write_shard import progress_curve
from eval.probe_write_barrier import probe_space


def test_index_lag_counts_both_vector_jobs_and_pending_writes():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    times = [start + timedelta(seconds=i) for i in range(6)]
    trace = progress_curve([
        (times[2], times[2], times[5], times[3]),
        (times[0], times[1], times[1], times[4]),
        (times[1], None, times[2], None),
        (times[3], times[4], None, times[5]),
    ], 2)
    assert trace["indexed_count"] == 2
    assert trace["received_to_index_s"] == {"p50": 3., "p95": 4., "p99": 4.}
    assert [(s["at_s"], s["received"], s["awaiting_commit"], s["awaiting_index"])
            for s in trace["samples"]] == [(2., 3, 1, 2), (4., 4, 1, 2), (5., 4, 1, 1)]


def test_audit_does_not_assume_missing_jobs_are_done():
    t = datetime.now(timezone.utc)
    trace = progress_curve([(t, t, None, None)], 15)
    assert trace["received_to_index_s"] == {}
    assert trace["samples"] == [dict(at_s=0., received=1, committed=1, indexed=0, awaiting_commit=0, awaiting_index=1)]


def test_barrier_recheck_uses_no_writes_and_rejects_uncommitted_or_stale_sources():
    sid = "bench_aa0102030405_0"
    slot = sha256(sid.encode()).digest()[0]
    progress = dict(note_watermark=2, memory_watermark=2, has_memory_gap=False)
    answer = "我今天参加了项目会议第310000场"
    source = dict(quote=answer, note_revision=1)

    def respond(request):
        assert request.method == "GET" and request.url.params["space_id"] == sid
        headers = {"X-Write-Slot": str(slot)}
        if request.url.params["after_sequence"] == "3":
            return httpx.Response(409, json={}, headers=headers)
        data = dict(progress=progress)
        if request.url.path == "/api/ask":
            data.update(answer=answer, has_sufficient_evidence=True, answer_citations=dict(sources=[source]))
        return httpx.Response(200, json=data, headers=headers)

    with httpx.Client(transport=httpx.MockTransport(respond), base_url="http://test") as client:
        assert probe_space(client, sid, 310000, False) == slot // 128
        source["note_revision"] = 2
        with pytest.raises(AssertionError, match="correctly cited"):
            probe_space(client, sid, 310000, False)
        progress["memory_watermark"] = 1
        with pytest.raises(AssertionError, match="watermark"):
            probe_space(client, sid, 310000, False)
