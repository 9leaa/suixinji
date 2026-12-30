"""Drop the first HTTP reply *after* each durable test write and check the retry.

The only upstream is the specified loopback distributed test API. All writes
use one fresh synthetic space. No production routing table is read.
"""

import argparse
import asyncio
from collections import defaultdict
from http.client import parse_headers
from io import BytesIO
import json
import os
from unittest.mock import patch
from uuid import uuid4

import httpx

from apps import space_gateway


async def probe(port):
    sid = "receipt_test_" + uuid4().hex
    replies = defaultdict(list)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as upstream:
        if not (await upstream.get("/health")).raise_for_status().json().get("distributed"):
            raise RuntimeError("use a distributed test API")

        async def drop_first(reader, writer):
            try:
                method, path, _ = (await reader.readline()).decode().split()
                headers = parse_headers(BytesIO(await reader.readuntil(b"\r\n\r\n")))
                body = json.loads(await reader.readexactly(int(headers["Content-Length"])))
                if body["space_id"] != sid or path not in routes:
                    return
                result = (await upstream.request(method, path, json=body)).raise_for_status()
                replies[method].append(result.json())
                if len(replies[method]) > 1:
                    writer.write(b"HTTP/1.1 202 Accepted\r\nContent-Type: application/json\r\n"
                                 b"Connection: close\r\n\r\n" + result.content)
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        routes = {"/api/notes"}
        async with await asyncio.start_server(drop_first, "127.0.0.1", 0) as server:
            owner = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            with patch.dict(os.environ, WRITE_SHARDS=f"0-255={owner}"):
                async with space_gateway.lifespan(space_gateway.app), httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=space_gateway.app), base_url="http://gateway",
                ) as client:
                    created = (await client.post("/api/notes", json=dict(
                        space_id=sid, idempotency_key="first", content="我今天参加了园艺交流会",
                    ))).raise_for_status().json()
                    path = "/api/notes/" + created["note_id"]
                    routes.add(path)
                    edited = (await client.put(path, json=dict(
                        space_id=sid, idempotency_key="edit", new_content="我今天参加了盆景交流会",
                    ))).raise_for_status().json()
                    stats = (await client.get("/health")).json()
        state = (await upstream.get("/api/writes/" + edited["inbox_id"], params={"space_id": sid})).raise_for_status().json()
        fields = ("inbox_id", "note_id", "sequence_no", "revision")

        def same_receipts(method, receipt):
            return len(replies[method]) == 2 and all(
                r[f] == receipt[f] for r in replies[method] for f in fields
            )

        checks = {
            "same_receipts": same_receipts("POST", created) and same_receipts("PUT", edited),
            "same_note": created["note_id"] == edited["note_id"],
            "two_sequences": created["sequence_no"] == 1 and edited["sequence_no"] == state["note_watermark"] == 2,
            "two_revisions": created["revision"] == 1 and edited["revision"] == 2,
            "one_retry_each": stats["transport_retries"] == {"POST": 1, "PUT": 1},
        }
        print(json.dumps({"checks": checks, "transport_errors": stats["transport_errors"]}))
        if not all(checks.values()):
            raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(probe(parser.parse_args().port))
