"""Assemble and validate the frozen M8 blind holdout benchmark JSON."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_holdout import HOLDOUT_VERSION
from eval.m8_holdout.fixtures_s11 import build_space_11
from eval.m8_holdout.fixtures_s12 import build_space_12
from eval.m8_holdout.fixtures_s13 import build_space_13
from eval.m8_holdout.profiles_h1 import build_holdout_profiles
from eval.m8_holdout.questions_h1 import build_questions_h1
from eval.m8_holdout.questions_h2 import build_questions_h2
from eval.m8_holdout.questions_h3 import build_questions_h3
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_holdout_zh.json"


def build_holdout_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_holdout_generalization_zh_v1",
        "version": HOLDOUT_VERSION,
        "language": "zh-CN",
        "synthetic": True,
        "as_of_reference": "2026-12-29T12:00:00+08:00",
        "spaces": [
            build_space_11(),
            build_space_12(),
            build_space_13(),
        ],
        "questions": [
            *build_questions_h1(),
            *build_questions_h2(),
            *build_questions_h3(),
        ],
        "profile_checks": build_holdout_profiles(),
    }


def write_frozen_holdout(output: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    data = build_holdout_dataset()
    report = validate_dataset(data, enforce_minimums=True)
    if not report["ok"]:
        raise ValueError(f"Holdout validation failed: {report['errors']}")
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    output.write_bytes(raw)
    return {
        "output": str(output),
        "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw),
        "validation": report,
    }


if __name__ == "__main__":
    print(json.dumps(write_frozen_holdout(), ensure_ascii=False, indent=2))
