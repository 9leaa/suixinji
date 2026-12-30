"""Concurrent cold misses against a loopback inference service, without a database."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import math
from threading import Barrier
from time import monotonic, sleep
from uuid import uuid4

import httpx


def probe(clients, pool, role, workers, rounds, distinct, stagger_ms=0):
    """Alternate queries over identical documents to detect swapped CE rows."""
    def counters():
        return clients[0].get("/health").raise_for_status().json()["stats"]

    def run(i):
        variant = i % distinct
        query = ("展会在哪天举办", "护照放在哪里")[variant % 2]
        documents = [f"本次展会安排在下周三，登记号{tag}。", f"我把护照放在书桌抽屉里，记录号{tag}。"]
        if role == "rerank":
            payload = {"query": f"{query}？查询单{tag}-{variant}", "documents": documents}
        else:
            payload = {"texts": [*documents, f"{query}？查询单{tag}-{variant}"]}
        start.wait()
        if stagger_ms and i >= workers // 2:
            sleep(stagger_ms / 1000)
        t = monotonic()
        data = clients[i].post("/" + role, json=payload).raise_for_status().json()
        elapsed = (monotonic() - t) * 1000
        if role == "rerank":
            scores = data["scores"]
            assert len(scores) == 2 and scores[variant % 2] > scores[1-variant % 2]
            return elapsed, variant, scores
        vectors = data["vectors"]
        assert len(vectors) == 3
        for v in vectors:
            assert len(v) == 1024 and abs(math.sqrt(sum(x*x for x in v)) - 1.) < .01
        return elapsed, variant, vectors

    before = counters()
    times = []
    for _ in range(rounds):
        tag = uuid4().hex[:10]
        start = Barrier(workers, timeout=15)
        rows = list(pool.map(run, range(workers)))
        times.extend(row[0] for row in rows)
        for i, (_, idx, values) in enumerate(rows):
            assert idx == i % distinct
            for left, right in zip(values, rows[idx][2], strict=True):
                if role == "rerank":
                    assert abs(left - right) < .01
                else:
                    assert sum(a*b for a, b in zip(left, right, strict=True)) > .999
        if role == "embed":
            assert sum(a*b for a, b in zip(rows[0][2][2], rows[1][2][2], strict=True)) < .99
    after = counters()
    times.sort()
    return dict(role=role, distinct=distinct, workers=workers, rounds=rounds, stagger_ms=stagger_ms, verified=len(times),
                p50_ms=round(times[(len(times)-1)//2], 2), p95_ms=round(times[math.ceil(.95*len(times))-1], 2),
                counters={k: after[k]-before[k] for k in after if k.startswith(role + "_")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--stagger-ms", type=int, default=0, help="Delay the second half of each wave")
    args = parser.parse_args()
    if args.workers < 2 or args.rounds < 1 or args.stagger_ms < 0:
        parser.error("use at least two workers and one round, with nonnegative stagger")
    with ExitStack() as stack, ThreadPoolExecutor(args.workers) as pool:
        clients = [stack.enter_context(httpx.Client(base_url=f"http://127.0.0.1:{args.port}",
                                                    timeout=45, trust_env=False)) for _ in range(args.workers)]
        health = clients[0].get("/health").raise_for_status().json()
        assert health["dimension"] == 1024 and health["embed_model"] == "BAAI/bge-m3"
        for role in ("embed", "rerank"):
            for distinct in dict.fromkeys([2, args.workers]):
                probe(clients, pool, role, args.workers, 1, distinct, args.stagger_ms)
                result = probe(clients, pool, role, args.workers, args.rounds, distinct, args.stagger_ms)
                print(json.dumps(dict(device=health["device"], **result)), flush=True)


if __name__ == "__main__":
    main()
