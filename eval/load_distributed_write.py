"""Local-only synthetic HTTP load with receipt reconciliation."""

import argparse
import asyncio
from contextlib import AsyncExitStack
from collections import Counter
from hashlib import sha256
import json
import math
from time import monotonic
import uuid

import httpx


def bench_prefix(spaces, balanced):
    """Control placement variance across fresh runs of a two-owner benchmark."""
    while True:
        prefix = "bench_" + uuid.uuid4().hex[:12]
        if not balanced or sum(sha256(f"{prefix}_{i}".encode()).digest()[0] < 128 for i in range(spaces)) == spaces // 2:
            return prefix


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18082)
    parser.add_argument("--count", type=int, default=128)
    parser.add_argument("--spaces", type=int, default=8)
    parser.add_argument("--clients", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--rate", type=float, default=0, help="Target total arrivals per second, 0 for an unpaced burst")
    parser.add_argument("--serial-base", type=int, default=0, help="Change the synthetic text between cold runs")
    parser.add_argument("--skew", action="store_true", help="80 percent of requests to one of 100 spaces")
    parser.add_argument("--balanced", action="store_true", help="Equal traffic to slots 0-127 and 128-255 with fresh spaces")
    parser.add_argument("--retry-transport", action="store_true", help="Replay once with the original key and count both attempts")
    args = parser.parse_args()
    if min(args.count, args.clients, args.spaces, args.timeout) < 1:
        parser.error("count, clients, spaces and timeout must be positive")
    if args.rate < 0 or not math.isfinite(args.rate):
        parser.error("rate must be finite and nonnegative")
    if args.skew and (args.spaces != 100 or args.count < 495):
        parser.error("--skew requires --spaces 100 and --count >= 495")
    if args.balanced and (args.skew or args.spaces % 2 or args.count % args.spaces):
        parser.error("--balanced requires an even space count, full rounds, and no --skew")
    prefix = bench_prefix(args.spaces, args.balanced)
    async with AsyncExitStack() as stack:
        # One independent connection per logical client. Construct the
        # client pools outside the measurement interval.
        clients = [
            await stack.enter_async_context(httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{args.port}", timeout=20, trust_env=False,
                limits=httpx.Limits(max_connections=1, max_keepalive_connections=1),
            )) for _ in range(min(args.count, args.clients))
        ]
        assert (await clients[0].get("/health")).raise_for_status().json()["distributed"]
        errors = Counter()

        async def call(client, method, path, **kwargs):
            for attempt in range(2 if args.retry_transport else 1):
                try:
                    return await client.request(method, path, **kwargs)
                except httpx.TransportError as exc:
                    errors[f"{method}:{type(exc).__name__}"] += 1
                    if attempt or not args.retry_transport:
                        return None

        async def run_bounded(values, worker):
            # Keep at most one in-flight request per client, including
            # reconciliation. A timed-out POST may already be committed.
            it = iter(values)
            replies = []

            async def consume(client):
                for value in it:
                    replies.append((value, await worker(client, value)))

            await asyncio.gather(*(consume(client) for client in clients))
            return {key: result for key, result in replies}

        launch_lag = []

        async def submit(client, i):
            index = i % args.spaces
            if args.skew:
                index = 0 if i % 5 != 4 else 1 + (i // 5) % 99
            sid = f"{prefix}_{index}"
            if args.rate:
                # Use the original schedule even if a client falls behind.
                due = start + i / args.rate
                await asyncio.sleep(max(0, due - monotonic()))
                launch_lag.append(max(0, monotonic() - due) * 1000)
            sent = monotonic()
            r = await call(client, "POST", "/api/notes", json=dict(space_id=sid, idempotency_key=str(i),
                                                      content=f"我今天参加了项目会议第{i + args.serial_base}场"))
            if r is None:
                return "transport_error", None, None, None
            if r.status_code != 202:
                return r.status_code, None, None, None
            return 202, sid, r.json(), (monotonic() - sent) * 1000

        start = monotonic()
        responses = (await run_bounded(range(args.count), submit)).values()
        duration = monotonic() - start
        latencies = sorted(ms for _, _, _, ms in responses if ms is not None)
        report = dict(prefix=prefix, clients=args.clients, transport_errors=dict(errors), retry_transport=args.retry_transport,
                      http=dict(Counter(r[0] for r in responses)), accept_rps=round(len(latencies) / duration, 2))
        report.update(spaces=args.spaces, requests=args.count, balanced=args.balanced,
                      serial_base=args.serial_base, send_seconds=round(duration, 3))
        if launch_lag:
            report.update(target_rps=args.rate,
                          launch_p99_ms=round(sorted(launch_lag)[math.ceil(0.99 * len(launch_lag)) - 1], 2))
        if latencies:
            for quantile in (50, 95, 99):
                report[f"p{quantile}_ms"] = round(latencies[math.ceil(len(latencies) * quantile / 100) - 1], 2)
        if args.skew:
            for hot in [True, False]:
                group = sorted(ms for _, sid, _, ms in responses if sid and (sid == prefix + "_0") == hot)
                if group:
                    report["hot_p99_ms" if hot else "other_p99_ms"] = round(group[math.ceil(0.99 * len(group)) - 1], 2)
        print(json.dumps(report), flush=True)
        receipts = {(sid, r["inbox_id"]): r for _, sid, r, _ in responses if r}
        last = {}
        for (sid, iid), r in receipts.items():
            if sid not in last or r["sequence_no"] > last[sid][0]:
                last[sid] = (r["sequence_no"], iid)

        async def status(client, key):
            sid, iid = key
            response = await call(client, "GET", "/api/writes/" + iid, params={"space_id": sid})
            if response is None:
                return {"status": "transport_error", "memory_watermark": -1}
            if response.status_code != 200:
                return {"status": f"http_{response.status_code}", "memory_watermark": -1}
            return response.json()

        while monotonic() - start - duration < args.timeout:
            states = await run_bounded([(s, i) for s, (_, i) in last.items()], status)
            if all(states[s, iid]["memory_watermark"] >= n for s, (n, iid) in last.items()):
                break
            await asyncio.sleep(0.2)
        elapsed = monotonic() - start
        results = Counter(st["status"] for st in (await run_bounded(receipts, status)).values())
        print(json.dumps(dict(total_seconds=round(elapsed, 2), status_poll_s=round(monotonic() - start - elapsed, 2),
                              statuses=dict(results), transport_errors=dict(errors))), flush=True)
        if results["completed"] != args.count:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
