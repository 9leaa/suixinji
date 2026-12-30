"""Two-owner read-after-write test. Run in a disposable rules lab with Web APIs only,
then start the workers and use --resume with the same prefix. No process control here.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import re

import httpx

from eval.load_distributed_write import bench_prefix


def probe_space(client, sid, serial, held):
    slot = sha256(sid.encode()).digest()[0]
    expected = f"我今天参加了项目会议第{serial}场"

    def call(method, path, code, **kwargs):
        res = client.request(method, "/api/" + path, **kwargs)
        if res.status_code != code or res.headers.get("X-Write-Slot") != str(slot):
            raise AssertionError(f"{sid} {path} expected {code} on slot {slot}, got {res.status_code}")
        return res.json()

    if held:
        for seq, message in enumerate(("我今天参加了项目会议第1场", expected), 1):
            payload = dict(space_id=sid, content=message, idempotency_key=str(seq))
            receipt = call("POST", "notes", 202, json=payload)
            if receipt["sequence_no"] != seq:
                raise AssertionError("expected a fresh space")
        second = call("POST", "notes", 202, json=payload)
        if second["inbox_id"] != receipt["inbox_id"] or second["sequence_no"] != 2:
            raise AssertionError("replay changed the receipt")
        call("POST", "notes", 409, json=dict(payload, content="另一条测试消息"))

    call("GET", "tasks", 409, params=dict(space_id=sid, after_sequence=3))
    for endpoint in ("tasks", "profile", "ask"):
        params = dict(space_id=sid, after_sequence=2)
        if endpoint == "ask":
            params["q"] = expected + "吗？"
        result = call("GET", endpoint, 202 if held else 200, params=params)
        state = result if held else result["progress"]
        if (state["note_watermark"] != 2 or state["memory_watermark"] != (0 if held else 2)
                or state["has_memory_gap"]):
            raise AssertionError(f"unexpected watermark for {sid} {endpoint}")
        if held:
            if result.get("status") != "processing" or {"tasks", "answer", "summary"} & result.keys():
                raise AssertionError("stale result served before the requested write")
        elif endpoint == "ask":
            sources = result["answer_citations"]["sources"]
            if not (result["has_sufficient_evidence"] and expected in result["answer"]
                    and any(s["quote"] == expected and s["note_revision"] == 1 for s in sources)):
                raise AssertionError("the committed second note is not correctly cited")
    return slot // 128


def run(port, resume):
    count = 16
    if resume is not None and not re.fullmatch(r"bench_[0-9a-f]{12}", resume):
        raise ValueError("use the synthetic prefix printed by the first phase")
    prefix = resume or bench_prefix(count, balanced=True)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as client:
        health = client.get("/health").raise_for_status().json()
        if not health.get("distributed") or health.get("shards") != 2:
            raise ValueError("requires the isolated two-owner gateway")
        with ThreadPoolExecutor(count) as pool:
            owners = Counter(pool.map(lambda i: probe_space(client, f"{prefix}_{i}", 310000+i, not resume), range(count)))
    if owners != {0: count//2, 1: count//2}:
        raise AssertionError("unexpected slot distribution")
    return dict(prefix=prefix, owners=owners, phase="released" if resume else "held",
                new_notes=0 if resume else count*2, replays=0 if resume else count,
                conflicting_keys=0 if resume else count, unknown_sequences=count,
                guarded_reads=count*3, expected_http=200 if resume else 202, exact_quotes=count if resume else 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--resume")
    args = parser.parse_args()
    print(json.dumps(run(args.port, args.resume)))
