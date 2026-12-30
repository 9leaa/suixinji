"""Assemble and validate the frozen M8 unseen Chinese system benchmark JSON."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_system import SUITE_VERSION
from eval.m8_system.fixtures_s01 import build_space_01
from eval.m8_system.fixtures_s02 import build_space_02
from eval.m8_system.fixtures_s03 import build_space_03
from eval.m8_system.profiles_b1 import build_profile_checks
from eval.m8_system.questions_b1 import build_questions_b1
from eval.m8_system.questions_b2 import build_questions_b2
from eval.m8_system.questions_b3 import build_questions_b3
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_system_zh.json"


def build_m8_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_system_holdout_zh_v1",
        "version": SUITE_VERSION,
        "language": "zh-CN",
        "synthetic": True,
        "as_of_reference": "2026-12-29T12:00:00+08:00",
        "spaces": [
            build_space_01(),
            build_space_02(),
            build_space_03(),
        ],
        "questions": [
            *build_questions_b1(),
            *build_questions_b2(),
            *build_questions_b3(),
        ],
        "profile_checks": build_profile_checks(),
    }


def write_frozen_dataset(output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    data = build_m8_dataset()
    report = validate_dataset(data, enforce_minimums=True)
    if not report["ok"]:
        raise ValueError(f"M8 dataset validation failed: {report['errors']}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output.write_bytes(raw)
    return {
        "output": str(output),
        "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw),
        "validation": report,
    }


if __name__ == "__main__":
    summary = write_frozen_dataset()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
