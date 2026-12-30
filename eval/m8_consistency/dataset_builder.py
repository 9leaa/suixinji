"""Assemble and validate the frozen M8 blinded paired consistency JSON."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_consistency import CONSISTENCY_VERSION
from eval.m8_consistency.fixtures_s41 import build_space_41
from eval.m8_consistency.fixtures_s42 import build_space_42
from eval.m8_consistency.fixtures_s43 import build_space_43
from eval.m8_consistency.fixtures_s44 import build_space_44
from eval.m8_consistency.profiles_c1 import build_consistency_profiles
from eval.m8_consistency.questions_c1 import build_questions_c1
from eval.m8_consistency.questions_c2 import build_questions_c2
from eval.m8_consistency.questions_c3 import build_questions_c3
from eval.m8_consistency.questions_c4 import build_questions_c4
from eval.m8_consistency.questions_c5_extra import build_questions_c5
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_consistency_zh.json"


def build_consistency_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_consistency_paired_zh_v1",
        "version": CONSISTENCY_VERSION,
        "language": "zh-CN",
        "synthetic": True,
        "as_of_reference": "2026-12-29T12:00:00+08:00",
        "spaces": [build_space_41(), build_space_42(), build_space_43(), build_space_44()],
        "questions": [
            *build_questions_c1(),
            *build_questions_c2(),
            *build_questions_c3(),
            *build_questions_c4(),
            *build_questions_c5(),
        ],
        "profile_checks": build_consistency_profiles(),
    }


def write_frozen_consistency(output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    data = build_consistency_dataset()
    report = validate_dataset(data, enforce_minimums=True)
    if not report["ok"]:
        raise ValueError(f"Consistency dataset validation failed: {report['errors']}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output.write_bytes(raw)
    return {"output": str(output), "sha256": sha256(raw).hexdigest(), "bytes": len(raw), "validation": report}


if __name__ == "__main__":
    print(json.dumps(write_frozen_consistency(), ensure_ascii=False, indent=2))
