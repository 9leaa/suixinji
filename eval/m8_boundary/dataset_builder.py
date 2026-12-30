"""Assemble and write the blinded M8 generalization & safety boundary dataset JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_boundary import BOUNDARY_VERSION
from eval.m8_boundary.fixtures_s51 import build_space_51
from eval.m8_boundary.fixtures_s52 import build_space_52
from eval.m8_boundary.fixtures_s53 import build_space_53
from eval.m8_boundary.fixtures_s54 import build_space_54
from eval.m8_boundary.profiles_b1 import build_profiles_b1
from eval.m8_boundary.questions_b1 import build_questions_b1
from eval.m8_boundary.questions_b2 import build_questions_b2
from eval.m8_boundary.questions_b3 import build_questions_b3
from eval.m8_boundary.questions_b4 import build_questions_b4
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_boundary_zh.json"


def build_boundary_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_boundary_zh",
        "version": BOUNDARY_VERSION,
        "language": "zh-CN",
        "as_of_reference": "2026-04-20T12:00:00+08:00",
        "description": "Blinded M8 generalization & safety boundary benchmark (4 isolated spaces, 90 QA, 12 profiles).",
        "spaces": [build_space_51(), build_space_52(), build_space_53(), build_space_54()],
        "questions": build_questions_b1() + build_questions_b2() + build_questions_b3() + build_questions_b4(),
        "profile_checks": build_profiles_b1(),
    }


def write_dataset(output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    dataset = build_boundary_dataset()
    summary = validate_dataset(dataset, enforce_minimums=True)
    if not summary["ok"]:
        raise ValueError(f"Invalid boundary dataset: {summary['errors']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(write_dataset(), ensure_ascii=False, indent=2))
