"""Paid, opt-in routing check using one standardized incomplete observation, no tools executed."""

import asyncio
from collections import Counter
import json
from pathlib import Path
import sys
import time

from agent.memory_qa import Lookup, decide
from memory.qa_tools import TOOLS

DIRECT = [
    ("我的自行车是什么颜色？", "我现在的自行车是银色。", "answer"),
    ("小陈的会议在哪一天？", "小陈的会议定于 2026 年 12 月 31 日。", "answer"),
    ("上次我喝了什么？", "我上次喝的是柠檬茶。", "answer"),
    ("小周完成马拉松后领到了什么奖牌？", "小周没有参加过马拉松，也没领到任何奖牌。", "abstain"),
]


async def evaluate(path):
    cases = json.loads(Path(__file__).with_name("m9_acceptance.json").read_text())
    assert Counter(c["expected_tool"] for c in cases) == {k: 2 for k in TOOLS}
    assert len(set(c["id"] for c in cases)) == len(cases)
    sem = asyncio.Semaphore(2)

    async def probe(case):
        payload = dict(
            question=case["question"],
            now="2026-12-30T10:00:00+08:00",
            evidence=[dict(handle="E1", card="相关记忆卡", text=case.get("text", "相关笔记节选，信息不完整。"))],
        )
        async with sem:
            start = time.monotonic()
            audit = {}
            try:
                action, tokens = await asyncio.wait_for(decide(payload, True, 6, audit=audit), 6)
                actual = action.call.tool if isinstance(action, Lookup) else action.action
                if isinstance(action, Lookup):
                    audit["args"] = action.call.model_dump(mode="json")
            except Exception as exc:
                actual, tokens = type(exc).__name__, None
            audit["ms"] = round(1000 * (time.monotonic() - start))
        return {**case, **audit, "actual": actual, "correct": actual == case["expected_tool"], "tokens": tokens}

    results = await asyncio.gather(*(probe(c) for c in cases))
    guards = await asyncio.gather(
        *(probe(dict(id=f"control-{i}", question=q, text=t, expected_tool=a)) for i, (q, t, a) in enumerate(DIRECT))
    )
    report = dict(
        protocol="one incomplete synthetic E1, no tool execution",
        correct=sum(r["correct"] for r in results),
        total=len(cases),
        cases=results,
        controls=guards,
    )
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(report["correct"], "/", report["total"])


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    if dest.exists():
        raise SystemExit("Choose a new result file")
    asyncio.run(evaluate(dest))
