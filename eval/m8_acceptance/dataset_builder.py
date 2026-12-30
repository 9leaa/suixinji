"""Assemble and write the final compact sealed M8 QA acceptance dataset JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_acceptance import ACCEPTANCE_VERSION
from eval.m8_acceptance.fixtures_s81 import build_space_81
from eval.m8_acceptance.fixtures_s82 import build_space_82
from eval.m8_acceptance.fixtures_s83 import build_space_83
from eval.m8_acceptance.profiles_a1 import build_profiles_a1
from eval.m8_acceptance.questions_a1 import build_questions_a1
from eval.m8_acceptance.questions_a2 import build_questions_a2
from eval.m8_acceptance.questions_a3 import build_questions_a3
from eval.m8_acceptance.questions_a4_controls import build_questions_a4_controls
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_acceptance_zh.json"


def build_acceptance_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_acceptance_zh",
        "version": ACCEPTANCE_VERSION,
        "language": "zh-CN",
        "as_of_reference": "2026-04-20T12:00:00+08:00",
        "description": "Compact sealed M8 acceptance suite (3 spaces, 24 pairs + 12 controls = 60 QA, 6 profiles).",
        "spaces": [build_space_81(), build_space_82(), build_space_83()],
        "questions": (
            build_questions_a1()
            + build_questions_a2()
            + build_questions_a3()
            + build_questions_a4_controls()
        ),
        "profile_checks": build_profiles_a1(),
    }


def write_dataset(output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    dataset = build_acceptance_dataset()
    summary = validate_dataset(dataset, enforce_minimums=True)
    if not summary["ok"]:
        raise ValueError(f"Invalid acceptance dataset: {summary['errors']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(write_dataset(), ensure_ascii=False, indent=2))
