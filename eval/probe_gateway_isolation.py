"""Measure cross-shard interference with balanced, read-only synthetic traffic."""
import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack
from hashlib import sha256
import json
from math import ceil
from time import monotonic
from uuid import uuid4

import httpx


def spaces(n):
    prefix = "probe_" + uuid4().hex
    groups = [[], []]
    for i in range(100 * n):
        sid = f"{prefix}_{i}"
        slot = sha256(sid.encode()).digest()[0]
        group = groups[slot // 128]
        if len(group) < n:
            group.append((sid, slot))
        if all(len(g) == n for g in groups):
            return groups
    raise RuntimeError("could not populate both slot ranges")


async def measure(clients, groups, port, rounds):
    base = f"http://127.0.0.1:{port}"
    assert (await clients[0].get(base + "/health")).raise_for_status().json()["shards"] == 2
    samples = [[], []]
    failures = Counter()

    async def request(client, group, sid, slot):
        sent = monotonic()
        try:
            r = await client.get(base + "/api/profile", params={"space_id": sid, "subject": "self"})
        except httpx.HTTPError as exc:
            failures[type(exc).__name__] += 1
            return
        if r.status_code != 200:
            failures[str(r.status_code)] += 1
        elif r.headers.get("x-write-slot") != str(slot) or r.json()["items"]:
            failures["routing_or_content"] += 1
        else:
            samples[group].append((monotonic() - sent) * 1000)

    started = monotonic()
    for i in range(rounds):
        # Alternate the first client between the two routes.
        jobs = [request(clients[2 * j + group], group, *groups[group][j])
                for j in range(len(groups[0])) for group in (i % 2, 1 - i % 2)]
        await asyncio.gather(*jobs)
    elapsed = monotonic() - started
    summary = []
    for values in samples:
        values.sort()
        summary.append(dict(n=len(values), **{
            f"p{p}_ms": round(values[ceil(p * len(values) / 100) - 1], 2) if values else None
            for p in (50, 95, 99)
        }))
    return dict(port=port, clients=len(clients), rounds=rounds, slots=summary, errors=dict(failures),
                rps=round(sum(map(len, samples)) / elapsed, 2))


async def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--alternate-port", type=int, required=True)
    parser.add_argument("--clients", type=int, default=256)
    parser.add_argument("--rounds", type=int, default=3)
    a = parser.parse_args()
    if a.clients < 2 or a.clients % 2 or a.rounds < 1:
        parser.error("use an even client count and at least one round")
    groups = spaces(a.clients // 2)
    async with AsyncExitStack() as stack:
        clients = [await stack.enter_async_context(httpx.AsyncClient(timeout=20, trust_env=False))
                   for _ in range(a.clients)]
        failed = False
        for port in (a.port, a.alternate_port, a.alternate_port, a.port):
            result = await measure(clients, groups, port, a.rounds)
            print(json.dumps(result), flush=True)
            failed |= bool(result["errors"])
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(run())
