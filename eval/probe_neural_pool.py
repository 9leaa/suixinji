"""Compare BGE replicas using a synthetic query. No database writes."""
import json
import math
import os
import uuid

import httpx

from apps.neural_pool import validate


def compare(role, client, nodes, payload):
    outputs = []
    devices = []
    for node in nodes.split(","):
        base = node.strip().rstrip("/")
        devices.append(client.get(base + "/health").raise_for_status().json()["device"])
        data = client.post(base + "/" + role, json=payload).raise_for_status().json()
        validate(role, data, 2)
        outputs.append(data)
    if len(outputs) < 2:
        raise ValueError("at least two replicas required")
    if role == "embed":
        cosines = [sum(a*b for a, b in zip(u, v)) / (math.hypot(*u) * math.hypot(*v))
                   for output in outputs[1:] for u, v in zip(outputs[0]["vectors"], output["vectors"])]
        print(json.dumps(dict(devices=devices, min_cosine=min(cosines))))
        if min(cosines) < 0.99:
            raise SystemExit("embeddings disagree")
    else:
        scores = [o["scores"] for o in outputs]
        print(json.dumps(dict(devices=devices, scores=scores)))
        if any(positive <= negative for positive, negative in scores):
            raise SystemExit("unexpected rerank order")


if __name__ == "__main__":
    tag = uuid.uuid4().hex[:8]
    docs = [f"会议{tag}安排在明天上午十点。", "我喜欢在公园散步。"]
    with httpx.Client(trust_env=False, timeout=30) as client:
        compare("embed", client, os.environ["EMBED_REPLICAS"], {"texts": docs})
        compare("rerank", client, os.environ["CE_REPLICAS"],
                {"query": f"会议{tag}几点开始？", "documents": docs})
