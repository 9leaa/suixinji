"""Loopback-only integration probe for two shard owners and real dual extraction.

Submits three synthetic messages and one replay per space. Uses the configured
backend (which may bill inference calls). No provider key or DB access here.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
from time import monotonic, sleep
from uuid import uuid4

import httpx


SCENARIOS = [
    ("小奚", "扬州", "绍兴", "决算报告"),
    ("小奕", "湖州", "芜湖", "投标书"),
    ("小河", "杭州", "宁波", "报销单"),
    ("小白", "漳州", "珠海", "汇报材料"),
    ("小禾", "嘉兴", "泉州", "结项清单"),
    ("小柯", "赣州", "青岛", "采购计划"),
    ("小澜", "大同", "金华", "验收单"),
    ("小聂", "咸阳", "保定", "预算表"),
    ("小夏", "南京", "温州", "盘点记录"),
    ("小冯", "潮州", "武汉", "场地申请表"),
    ("小康", "苏州", "广安", "审查意见"),
    ("小孟", "桂林", "威海", "巡检记录"),
    ("小宁", "厦门", "福州", "项目周报"),
    ("小唐", "长治", "无锡", "用车申请"),
    ("小江", "包头", "大连", "会议纪要"),
    ("小乔", "哈尔滨", "成都", "调研报告"),
]


def new_space(owner):
    while True:
        sid = "dualcheck_" + uuid4().hex[:12]
        slot = sha256(sid.encode()).digest()[0]
        if slot // 128 == owner:
            return sid, slot


def messages(index):
    name, old, new, title = SCENARIOS[index]
    return [
        f"请提醒我明天下午四点交{title}，我喜欢桂花茶。{name}目前住在{old}。",
        f"把{title}往后推两天。{name}已经从{old}搬到了{new}。",
        f"{title}标记完成。我现在不喜欢桂花茶了。",
    ]


def verify(index, receipts, tasks, person, user, answers):
    _, old, new, title = SCENARIOS[index]
    texts = messages(index)
    ids = [r["note_id"] for r in receipts]
    originals = {r["note_id"]: (r["revision"], message) for r, message in zip(receipts, texts, strict=True)}
    checks = {
        "sequences": [r["sequence_no"] for r in receipts] == [1, 2, 3] and len(originals) == 3,
        "one_task": len(tasks) == 1 and tasks[0]["version"] == 3 and title in tasks[0]["title"],
        "deadline": len(tasks) == 1 and tasks[0]["payload"].get("due_at") == "2026-12-23T16:00:00+08:00",
        "status": len(tasks) == 1 and tasks[0]["task_status"] == "done" and tasks[0]["payload"].get("close_reason") == "completed",
        "profile": new in person.get("summary", "") and old not in person["summary"],
        "preference": "不喜欢桂花茶" in user.get("summary", ""),
    }
    for label, answer, terms, sources in zip(
        ("current", "past", "preference_qa", "task_qa"), answers,
        ((new,), (old,), ("不喜欢桂花茶",), (title, "已完成", "2026-12-23")),
        ([ids[1]], [ids[0]], [ids[2]], ids), strict=True,
    ):
        refs = answer.get("answer_citations", {})
        quotes = refs.get("sources", [])
        checks[label] = bool(
            answer.get("has_sufficient_evidence")
            and all(w in answer.get("answer", "") for w in terms)
            and set(refs.get("note_ids", [])) == {s["note_id"] for s in quotes} == set(sources)
            and all(s["note_revision"] == originals[s["note_id"]][0] and s["quote"]
                    and s["quote"] in originals[s["note_id"]][1] for s in quotes)
        )
    return checks


def timings(seconds):
    values = sorted(seconds)
    return {f"p{p}_ms": round(values[ceil(len(values) * p / 100) - 1] * 1000, 2) for p in (50, 95, 99)}


def read_checks(i, get, receipts):
    name, _, _, title = SCENARIOS[i]
    tasks = get("tasks", task_status="all").get("tasks", [])
    person, user = get("profile", subject=name), get("profile", subject="我")
    answers = [get("ask", q=q, top_k=5) for q in (
        name+"现在住在哪里？", name+"以前住在哪里？", "我喜欢桂花茶吗？", title+"任务完成了吗？",
    )]
    return verify(i, receipts, tasks, person, user, answers)


def recheck(port, prior):
    """Re-run reads on the same two owners, without resubmitting or re-extracting notes."""
    cases = prior["cases"]
    if len(cases) not in (4, 8, 16) or len({c["space_id"] for c in cases}) != len(cases):
        raise ValueError("one prior two-shard run required")
    for i, case in enumerate(cases):
        sid = case["space_id"]
        if (not re.fullmatch(r"dualcheck_[0-9a-f]{12}", sid)
                or sha256(sid.encode()).digest()[0] // 128 != i % 2 or case["owner"] != i % 2):
            raise ValueError("not a synthetic probe space on its original owner")
    results = []
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
        for i, case in enumerate(cases):
            sid = case["space_id"]

            def get(path, space=sid, **params):
                res = client.get("/api/" + path, params=dict(space_id=space, **params)).raise_for_status()
                if int(res.headers["X-Write-Slot"]) != sha256(space.encode()).digest()[0]:
                    raise ValueError("read owner changed")
                return res.json()

            notes = sorted(get("overview")["notes"], key=lambda r: r["sequence_no"])
            if ([n["content"] for n in notes] != messages(i)
                    or any(n["space_id"] != sid or n["revision"] != 1 for n in notes)):
                raise ValueError("stored probe inputs have changed")
            results.append(read_checks(i, get, notes))
    print(json.dumps(dict(spaces=len(cases), checks_passed=sum(sum(c.values()) for c in results),
                          checks_total=sum(map(len, results)), checks=results)))
    if not all(all(c.values()) for c in results):
        raise SystemExit(1)


def run(port, count=4):
    if count not in (4, 8, 16):
        raise ValueError("choose 4, 8, or 16 spaces")
    spaces = [new_space(i % 2) for i in range(count)]
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
        health = client.get("/health").raise_for_status().json()
        if not health.get("distributed") or health.get("shards") != 2:
            raise RuntimeError("expected the isolated two-shard gateway")

        def send(i):
            sid, slot = spaces[i]
            receipts, elapsed = [], []
            for k, content in enumerate(messages(i)):
                payload = dict(space_id=sid, user_id="owner", content=content, idempotency_key=str(k),
                               event_time=f"2026-12-{20+k:02}T14:00:00+08:00")
                started = monotonic()
                response = client.post("/api/notes", json=payload)
                elapsed.append(monotonic()-started)
                assert response.status_code == 202 and int(response.headers["X-Write-Slot"]) == slot
                receipts.append(response.json())
            replay = client.post("/api/notes", json=payload).raise_for_status().json()
            assert replay["inbox_id"] == receipts[-1]["inbox_id"]
            return receipts, elapsed

        def check(i):
            sid, slot = spaces[i]
            def get(path, **params):
                return client.get("/api/" + path, params=dict(space_id=sid, **params)).raise_for_status().json()

            states = []
            for r in events[i][0]:
                while True:
                    status = get("writes/" + r["inbox_id"])["status"]
                    if status in ("completed", "pending_review", "failed", "superseded") or monotonic()-start > 240:
                        states.append(status)
                        break
                    sleep(0.7)
            finished = round(monotonic()-start, 3)
            return dict(owner=slot // 128, space_id=sid, elapsed_s=finished, statuses=states,
                        checks=read_checks(i, get, events[i][0]))

        with ThreadPoolExecutor(len(spaces)) as executor:
            start = monotonic()
            events = list(executor.map(send, range(len(spaces))))
            ack = round(monotonic()-start, 3)
            cases = list(executor.map(check, range(len(spaces))))
    result = dict(writes=count*3, replays=count, ack_s=ack, spaces=count,
                  new_ack=timings(t for _, elapsed in events for t in elapsed),
                  terminal_s=max(c["elapsed_s"] for c in cases), total_s=round(monotonic()-start, 3),
                  checks_passed=sum(sum(c["checks"].values()) for c in cases),
                  checks_total=sum(len(c["checks"]) for c in cases), cases=cases)
    print(json.dumps(result))
    if not all(all(c["checks"].values()) and c["statuses"] == ["completed"]*3 for c in cases):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", required=True, type=int)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--spaces", type=int, choices=(4, 8, 16), default=4)
    mode.add_argument("--recheck", type=Path, metavar="PRIOR_JSON", help="GET only, using a previous run's spaces")
    args = parser.parse_args()
    if args.recheck:
        recheck(args.port, json.loads(args.recheck.read_text()))
    else:
        run(args.port, args.spaces)
