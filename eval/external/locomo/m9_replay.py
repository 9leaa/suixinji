"""Replay public LoCoMo questions against the service. No model-side re-answer or self-judging."""

import json
import time
from pathlib import Path

import httpx


def replay(url, token, space, indices, path: Path):
    sample = json.loads(Path(__file__).with_name("locomo10.json").read_text())[0]
    assert sample["sample_id"] == "conv-26"
    rows = []
    with httpx.Client(base_url=url, headers={"Authorization": "Bearer " + token}, trust_env=False, timeout=18) as client:
        for index in indices:
            q = sample["qa"][index]
            started = time.monotonic()
            try:
                response = client.post("/api/ask/agent", json={"space_id": space, "question": q["question"], "after_sequence": 75})
                data = response.json()
                status = response.status_code
            except httpx.HTTPError as exc:
                data, status = {"detail": type(exc).__name__}, 0
            elapsed = round(1000 * (time.monotonic() - started))
            rows.append(dict(orig_idx=index, question=q["question"], http_status=status, ms=elapsed, **data))
            print(index, status, data.get("status", data.get("detail")), elapsed, "ms", flush=True)
            path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    return rows
