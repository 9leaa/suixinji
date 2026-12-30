"""Read-only reconciliation for synthetic load_distributed_write spaces on one shard."""
import argparse
from bisect import bisect_right
from hashlib import sha256
import json
from math import ceil
import os
import re

from sqlalchemy import create_engine, text

from runtime.streams.client import StreamClient


def progress_curve(events, interval_s):
    """Timings for immutable, one-note/one-card synthetic writes on a single DB clock."""
    if not events:
        return {}
    start = min(t for t, *_ in events)
    series = [[], [], []]
    latency = []
    for received, committed, note, card in events:
        series[0].append((received - start).total_seconds())
        if committed is not None:
            series[1].append((committed - start).total_seconds())
            if note is not None and card is not None:
                last = max(committed, note, card)
                series[2].append((last - start).total_seconds())
                latency.append((last - received).total_seconds())
    for values in series:
        values.sort()
    end = max(values[-1] for values in series if values)
    curve = []
    for t in [*range(interval_s, ceil(end), interval_s), end]:
        admitted, applied, ready = (bisect_right(values, t) for values in series)
        curve.append(dict(at_s=round(t, 3), received=admitted, committed=applied, indexed=ready,
                          awaiting_commit=admitted-applied, awaiting_index=applied-ready))
    latency.sort()
    return dict(samples=curve, indexed_count=len(latency), received_to_index_s={
        f"p{p}": round(latency[ceil(p * len(latency) / 100) - 1], 3)
        for p in (50, 95, 99) if latency
    })


def trace_writes(conn, prefix, interval_s):
    events = conn.execute(text("""
        WITH jobs AS MATERIALIZED (
          SELECT space_id, payload_json->>'kind' AS kind, payload_json->>'oid' AS oid,
                 max(completed_at) FILTER (WHERE status='completed') AS indexed
          FROM tasks WHERE task_type='write_embed' AND starts_with(space_id, :prefix)
          GROUP BY 1,2,3
        )
        SELECT i.received_at, i.memory_completed_at, n.indexed,
               CASE WHEN count(s.memory_id)=1 THEN max(m.indexed) END
        FROM inbox_messages i JOIN write_events w ON w.inbox_id=i.id AND w.space_id=i.space_id
        LEFT JOIN memory_sources s ON s.note_id=w.note_id AND s.note_revision=w.revision
        LEFT JOIN jobs n ON n.space_id=w.space_id AND n.kind='note' AND n.oid=w.note_id
        LEFT JOIN jobs m ON m.space_id=w.space_id AND m.kind='card' AND m.oid=s.memory_id
        WHERE starts_with(i.space_id, :prefix)
        GROUP BY i.id, i.received_at, i.memory_completed_at, n.indexed
    """), {"prefix": prefix + "_"}).all()
    return progress_curve(events, interval_s)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prefix")
    parser.add_argument("--slots", required=True, help="Inclusive interval assigned to this shard")
    parser.add_argument("--model", default="BAAI/bge-m3", help="Expected model, including for offline controls")
    parser.add_argument("--timeline", type=int, metavar="SECONDS",
                        help="Also audit end-to-end latency for the one-note/one-card meeting workload")
    args = parser.parse_args()
    if args.timeline is not None and args.timeline < 1:
        parser.error("timeline interval must be positive")
    if not re.fullmatch(r"bench_[0-9a-f]{12}", args.prefix):
        parser.error("use the prefix printed by load_distributed_write")
    low, high = map(int, args.slots.split("-"))
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT space_id, received, applied,
              (SELECT count(*) FROM write_events e WHERE e.space_id=c.space_id
                 AND phase='completed' AND seq BETWEEN 1 AND received) AS completed,
              (SELECT count(*) FROM notes n JOIN note_embeddings v ON v.note_id=n.id
                 WHERE n.space_id=c.space_id AND v.model=:model AND v.dimensions=1024) AS indexed_notes,
              (SELECT count(*) FROM memories m WHERE m.space_id=c.space_id) AS cards,
              (SELECT count(*) FROM memories m JOIN memory_vectors v ON v.memory_id=m.id
                 WHERE m.space_id=c.space_id AND v.model=:model
                   AND v.dimension=1024 AND v.status='ready') AS indexed_cards,
              (SELECT count(*) FROM tasks t WHERE t.space_id=c.space_id
                 AND t.task_type IN ('write_embed','write_extract','write_commit')
                 AND t.status <> 'completed') AS unfinished
            FROM write_counters c JOIN write_heads USING(space_id)
            WHERE starts_with(space_id, :prefix) ORDER BY space_id
        """), {"prefix": args.prefix + "_", "model": args.model}).mappings().all()
        timing = conn.execute(text("""
            WITH receipts AS (
              SELECT min(received_at) AS start_at, max(memory_completed_at) AS committed,
                     percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM memory_completed_at-received_at)) AS p95
              FROM inbox_messages WHERE starts_with(space_id, :prefix)
            ), jobs AS (
              SELECT max(completed_at) FILTER (WHERE task_type='write_embed') AS indexed,
                     percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM started_at-created_at))
                         FILTER (WHERE task_type='write_embed') AS embed_wait_p95_s,
                     percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM completed_at-started_at))
                         FILTER (WHERE task_type='write_embed') AS embed_run_p95_s,
                     percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM completed_at-created_at))
                         FILTER (WHERE task_type='write_embed') AS embed_total_p95_s,
                     sum(failure_count) AS failures FROM tasks WHERE starts_with(space_id, :prefix)
            )
            SELECT extract(epoch FROM committed-start_at) AS commit_s, p95 AS commit_p95_s,
                   embed_wait_p95_s, embed_run_p95_s, embed_total_p95_s,
                   extract(epoch FROM greatest(committed,indexed)-start_at) AS drained_s, failures
            FROM receipts CROSS JOIN jobs
        """), {"prefix": args.prefix + "_"}).mappings().one()
        # Compare queueing with execution time. The last updating transaction
        # is shared by vector tasks that the worker completed in one commit.
        stages = conn.execute(text("""
            SELECT task_type, count(*) AS jobs, count(*) FILTER (WHERE status='completed') AS completed,
                   count(DISTINCT xmin::text) FILTER (WHERE status='completed') AS completion_xids,
                   percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM started_at-created_at)) AS wait_p95_s,
                   percentile_cont(.95) WITHIN GROUP (ORDER BY extract(epoch FROM completed_at-started_at)) AS run_p95_s,
                   sum(failure_count) AS failures, sum(defer_count) AS deferrals
            FROM tasks WHERE starts_with(space_id, :prefix) AND task_type IN ('write_extract','write_commit','write_embed')
            GROUP BY task_type ORDER BY task_type
        """), {"prefix": args.prefix + "_"}).mappings().all()
        trace = trace_writes(conn, args.prefix, args.timeline) if args.timeline else {}
    client = StreamClient()
    pending = {}
    for role in ("write_extract", "write_commit", "write_embed"):
        # Do not create missing streams or consumer groups during an audit.
        stream = client.keys.stream(role)
        pending[role] = client.client.xpending(stream, "cg-" + role)["pending"]
    totals = {key: sum(row[key] for row in rows) for key in
              ("received", "applied", "completed", "indexed_notes", "cards", "indexed_cards", "unfinished")}
    misplaced = [r["space_id"] for r in rows if not low <= sha256(r["space_id"].encode()).digest()[0] <= high]
    print(json.dumps(dict(prefix=args.prefix, slots=args.slots, model=args.model, spaces=len(rows), **totals,
                          timing={k: round(float(v), 3) if v is not None else None for k, v in timing.items()},
                          stages={r["task_type"]: {k: round(v, 3) if isinstance(v, float) else v
                                                  for k, v in r.items() if k != "task_type"} for r in stages},
                          misplaced=misplaced, stream_pending=pending, **({"timeline": trace} if args.timeline else {}))))
    if (not rows or misplaced or any(pending.values()) or
            (args.timeline and trace.get("indexed_count") != totals["received"]) or
            any(r["received"] != r["applied"] or r["applied"] != r["completed"]
                or r["indexed_notes"] != r["received"] or r["cards"] != r["indexed_cards"]
                or r["unfinished"] for r in rows)):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
