"""Assemble and write the final blinded M8 generalization release dataset JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_generalization import GENERALIZATION_VERSION
from eval.m8_generalization.fixtures_s61 import build_space_61
from eval.m8_generalization.fixtures_s62 import build_space_62
from eval.m8_generalization.fixtures_s63 import build_space_63
from eval.m8_generalization.fixtures_s64 import build_space_64
from eval.m8_generalization.profiles_g1 import build_profiles_g1
from eval.m8_generalization.questions_g1 import build_questions_g1
from eval.m8_generalization.questions_g2 import build_questions_g2
from eval.m8_generalization.questions_g3 import build_questions_g3
from eval.m8_generalization.questions_g4 import build_questions_g4
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_generalization_zh.json"


def build_generalization_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_generalization_zh",
        "version": GENERALIZATION_VERSION,
        "language": "zh-CN",
        "as_of_reference": "2026-04-20T12:00:00+08:00",
        "description": "Final blinded M8 release generalization benchmark (4 isolated spaces, 104 QA, 12 profiles).",
        "spaces": [build_space_61(), build_space_62(), build_space_63(), build_space_64()],
        "questions": build_questions_g1() + build_questions_g2() + build_questions_g3() + build_questions_g4(),
        "profile_checks": build_profiles_g1(),
    }


def write_dataset(output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    dataset = build_generalization_dataset()
    summary = validate_dataset(dataset, enforce_minimums=True)
    if not summary["ok"]:
        raise ValueError(f"Invalid generalization dataset: {summary['errors']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(write_dataset(), ensure_ascii=False, indent=2))
