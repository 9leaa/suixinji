"""Assemble and validate the frozen M8 cross-domain transfer generalization JSON."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_system.schema import validate_dataset
from eval.m8_transfer import TRANSFER_VERSION
from eval.m8_transfer.fixtures_s31 import build_space_31
from eval.m8_transfer.fixtures_s32 import build_space_32
from eval.m8_transfer.fixtures_s33 import build_space_33
from eval.m8_transfer.profiles_t1 import build_transfer_profiles
from eval.m8_transfer.questions_t1 import build_questions_t1
from eval.m8_transfer.questions_t2 import build_questions_t2
from eval.m8_transfer.questions_t3 import build_questions_t3

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_transfer_zh.json"


def build_transfer_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_transfer_crossdomain_zh_v1",
        "version": TRANSFER_VERSION,
        "language": "zh-CN",
        "synthetic": True,
        "as_of_reference": "2026-12-29T12:00:00+08:00",
        "spaces": [build_space_31(), build_space_32(), build_space_33()],
        "questions": [*build_questions_t1(), *build_questions_t2(), *build_questions_t3()],
        "profile_checks": build_transfer_profiles(),
    }


def write_frozen_transfer(output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    data = build_transfer_dataset()
    report = validate_dataset(data, enforce_minimums=True)
    if not report["ok"]:
        raise ValueError(f"Transfer dataset validation failed: {report['errors']}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output.write_bytes(raw)
    return {"output": str(output), "sha256": sha256(raw).hexdigest(), "bytes": len(raw), "validation": report}


if __name__ == "__main__":
    print(json.dumps(write_frozen_transfer(), ensure_ascii=False, indent=2))
