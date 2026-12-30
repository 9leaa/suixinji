"""Generate and verify SHA-256 freeze manifest for the M8 system benchmark suite."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_system import PROTOCOL_VERSION, SUITE_VERSION
from eval.m8_system.schema import load_dataset, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = Path(__file__).resolve().parent
DEFAULT_MANIFEST = ROOT / "docs/reports/m8-system/m8_freeze_manifest.json"
DEFAULT_DATASET = PKG_DIR / "dataset_m8_system_zh.json"

FROZEN_FILES = (
    "eval/m8_system/__init__.py",
    "eval/m8_system/env_guard.py",
    "eval/m8_system/schema.py",
    "eval/m8_system/fixtures_helpers.py",
    "eval/m8_system/fixtures_s01.py",
    "eval/m8_system/fixtures_s02.py",
    "eval/m8_system/fixtures_s03.py",
    "eval/m8_system/questions_b1.py",
    "eval/m8_system/questions_b2.py",
    "eval/m8_system/questions_b3.py",
    "eval/m8_system/profiles_b1.py",
    "eval/m8_system/dataset_builder.py",
    "eval/m8_system/dataset_m8_system_zh.json",
    "eval/m8_system/scorer_retrieval.py",
    "eval/m8_system/scorer_qa.py",
    "eval/m8_system/scorer_profile.py",
    "eval/m8_system/scorer.py",
    "eval/m8_system/run_eval.py",
    "eval/m8_system/test_scorer_adversarial.py",
    "eval/m8_system/test_dataset_and_runner.py",
    "eval/m8_system/freeze.py",
)


def compute_hashes() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for rel in FROZEN_FILES:
        p = ROOT / rel
        raw = p.read_bytes()
        out[rel] = {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)}
    return out


def write_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    val = validate_dataset(load_dataset(DEFAULT_DATASET), enforce_minimums=True)
    if not val["ok"]:
        raise ValueError(f"Cannot freeze invalid dataset: {val['errors']}")
    manifest = {
        "frozen_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "suite_version": SUITE_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "dataset": val["dataset"],
        "counts": val["counts"],
        "files": compute_hashes(),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> list[str]:
    expected = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual = compute_hashes()
    mismatches: list[str] = []
    for rel, meta in expected["files"].items():
        cur = actual.get(rel)
        if not cur or cur["sha256"] != meta["sha256"]:
            mismatches.append(rel)
    return mismatches


def main() -> int:
    parser = argparse.ArgumentParser(description="Write or verify M8 system benchmark freeze manifest.")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    if args.verify:
        bad = verify_manifest(args.manifest)
        print(json.dumps({"verified": not bad, "mismatches": bad}, indent=2))
        return 0 if not bad else 2
    manifest = write_manifest(args.manifest)
    print(json.dumps({"manifest": str(args.manifest), "file_count": len(manifest["files"]), "dataset_sha256": manifest["files"]["eval/m8_system/dataset_m8_system_zh.json"]["sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
