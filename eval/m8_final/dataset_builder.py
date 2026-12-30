"""Assemble and validate the frozen M8 final unseen Chinese QA holdout JSON."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_final import FINAL_VERSION
from eval.m8_final.fixtures_s21 import build_space_21
from eval.m8_final.fixtures_s22 import build_space_22
from eval.m8_final.fixtures_s23 import build_space_23
from eval.m8_final.profiles_f1 import build_final_profiles
from eval.m8_final.questions_f1 import build_questions_f1
from eval.m8_final.questions_f2 import build_questions_f2
from eval.m8_final.questions_f3 import build_questions_f3
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_final_zh.json"


def build_final_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_final_unseen_zh_v1",
        "version": FINAL_VERSION,
        "language": "zh-CN",
        "synthetic": True,
        "as_of_reference": "2026-12-29T12:00:00+08:00",
        "spaces": [build_space_21(), build_space_22(), build_space_23()],
        "questions": [*build_questions_f1(), *build_questions_f2(), *build_questions_f3()],
        "profile_checks": build_final_profiles(),
    }


def write_frozen_final(output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    data = build_final_dataset()
    report = validate_dataset(data, enforce_minimums=True)
    if not report["ok"]:
        raise ValueError(f"Final holdout validation failed: {report['errors']}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output.write_bytes(raw)
    return {"output": str(output), "sha256": sha256(raw).hexdigest(), "bytes": len(raw), "validation": report}


if __name__ == "__main__":
    print(json.dumps(write_frozen_final(), ensure_ascii=False, indent=2))
