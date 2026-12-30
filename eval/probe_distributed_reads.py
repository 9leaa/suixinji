"""Exact-item read probe for load_distributed_write's synthetic uniform workload.

This tests distributed routing, queueing and grounded read latency. It is not
a benchmark of natural conversation understanding. No user text is accepted.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import math
import re
from time import monotonic

import httpx


def summarize(samples):
    latencies = sorted(row["ms"] for row in samples)
    timings = {}
    for key in ("retrieval_ms", "outside_retrieval_ms"):
        durations = sorted(row[key] for row in samples if row.get(key) is not None)
        if durations:
            timings["p95_" + key] = round(durations[math.ceil(.95 * len(durations)) - 1], 2)
    return {
        "n": len(samples),
        "http": dict(Counter(row["http"] for row in samples)),
        "transport_errors": dict(Counter(row["error"] for row in samples if "error" in row)),
        "with_ce": sum(row["ce"] for row in samples),
        "correct_citation": sum(row["exact"] for row in samples),
        "wrong_space": sum(row["wrong_space"] for row in samples),
        **timings,
        **{f"p{p}_ms": round(latencies[math.ceil(p*len(samples)/100)-1], 2) for p in (50, 95, 99)},
    }


def inspect(client, prefix, spaces, i, serial_base):
    sid = f"{prefix}_{i % spaces}"
    expected = f"我今天参加了项目会议第{i + serial_base}场"
    t = monotonic()
    try:
        response = client.get("/api/ask", params={"space_id": sid, "q": expected + "吗？", "top_k": 5})
    except httpx.HTTPError as exc:
        return dict(shard="unknown", ms=(monotonic()-t)*1000, http="transport_error",
                    ce=False, exact=False, wrong_space=False, error=type(exc).__name__)
    elapsed = (monotonic() - t) * 1000
    data = response.json() if response.status_code == 200 else {}
    ctx = data.get("context", {})
    sources = data.get("answer_citations", {}).get("sources", [])
    exact = data.get("has_sufficient_evidence") and expected in data["answer"] and any(
        src["quote"] == expected and src["note_revision"] == 1 for src in sources
    )
    ce = data.get("pools", {}).get("memories", {}).get("rerank_applied")
    retrieval = data.get("trace", {}).get("total_duration_ms")
    return dict(shard=int(response.headers.get("X-Write-Slot", -1)) // 128,
                ms=elapsed, http=str(response.status_code), ce=bool(ce), exact=bool(exact),
                retrieval_ms=retrieval,
                outside_retrieval_ms=elapsed - retrieval if retrieval is not None else None,
                wrong_space=any(row["space_id"] != sid for key in ("memories", "notes") for row in ctx.get(key, [])))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("prefix")
    p.add_argument("--count", type=int, default=128)
    p.add_argument("--serial-base", type=int, default=0)
    p.add_argument("--spaces", type=int, default=16)
    p.add_argument("--clients", type=int, default=4)
    p.add_argument("--dedicated", action="store_true", help="Use independent client connections instead of one shared pool")
    p.add_argument("--port", type=int, default=19684)
    a = p.parse_args()
    if not re.fullmatch(r"bench_[0-9a-f]{12}", a.prefix) or min(a.count, a.spaces, a.clients) < 1:
        p.error("use the synthetic write prefix and positive sizes")
    with ExitStack() as stack:
        clients = [stack.enter_context(httpx.Client(base_url=f"http://127.0.0.1:{a.port}", timeout=25, trust_env=False))
                   for _ in range(a.clients if a.dedicated else 1)]
        assert clients[0].get("/health").raise_for_status().json()["distributed"]
        start = monotonic()
        with ThreadPoolExecutor(a.clients) as workers:
            if a.dedicated:
                indices = iter(range(a.count))

                def consume(client):
                    return [inspect(client, a.prefix, a.spaces, i, a.serial_base) for i in indices]

                rows = [row for batch in workers.map(consume, clients) for row in batch]
            else:
                rows = list(workers.map(lambda i: inspect(clients[0], a.prefix, a.spaces, i, a.serial_base), range(a.count)))
        duration = monotonic()-start
    shards = {str(s): summarize([r for r in rows if r["shard"] == s]) for s in {r["shard"] for r in rows}}
    total = summarize(rows)
    print(json.dumps(dict(prefix=a.prefix, clients=a.clients, dedicated=a.dedicated, elapsed_s=round(duration, 3),
                          rps=round(a.count / duration, 2), shards=shards, **total)))
    if total["wrong_space"] or total["correct_citation"] < a.count or total["with_ce"] < a.count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
