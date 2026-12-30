"""Assemble and write the compact sealed M8 metamorphic invariance dataset JSON."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_invariance import INVARIANCE_VERSION
from eval.m8_invariance.fixtures_s71 import build_space_71
from eval.m8_invariance.fixtures_s72 import build_space_72
from eval.m8_invariance.fixtures_s73 import build_space_73
from eval.m8_invariance.profiles_i1 import build_profiles_i1
from eval.m8_invariance.questions_i1 import build_questions_i1
from eval.m8_invariance.questions_i2 import build_questions_i2
from eval.m8_invariance.questions_i3 import build_questions_i3
from eval.m8_invariance.questions_i4_balance import build_questions_i4_balance
from eval.m8_system.schema import validate_dataset

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "dataset_m8_invariance_zh.json"


def build_invariance_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_invariance_zh",
        "version": INVARIANCE_VERSION,
        "language": "zh-CN",
        "as_of_reference": "2026-04-20T12:00:00+08:00",
        "description": "Sealed M8 metamorphic invariance suite (3 isolated spaces, 32 pairs + 16 controls = 80 QA, 8 profiles).",
        "spaces": [build_space_71(), build_space_72(), build_space_73()],
        "questions": (
            build_questions_i1()
            + build_questions_i2()
            + build_questions_i3()
            + build_questions_i4_balance()
        ),
        "profile_checks": build_profiles_i1(),
    }


def write_dataset(output_path: Path = DEFAULT_OUTPUT) -> dict[str, Any]:
    dataset = build_invariance_dataset()
    summary = validate_dataset(dataset, enforce_minimums=True)
    if not summary["ok"]:
        raise ValueError(f"Invalid invariance dataset: {summary['errors']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(write_dataset(), ensure_ascii=False, indent=2))
