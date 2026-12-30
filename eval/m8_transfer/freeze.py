"""Generate and verify SHA-256 freeze manifest for the M8 cross-domain transfer suite."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_system import PROTOCOL_VERSION
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_transfer import TRANSFER_VERSION

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = Path(__file__).resolve().parent
DEFAULT_MANIFEST = ROOT / "docs/reports/m8-transfer/m8_transfer_freeze_manifest.json"
DEFAULT_DATASET = PKG_DIR / "dataset_m8_transfer_zh.json"

FROZEN_FILES = (
    "eval/m8_transfer/__init__.py",
    "eval/m8_transfer/helpers.py",
    "eval/m8_transfer/fixtures_s31.py",
    "eval/m8_transfer/fixtures_s32.py",
    "eval/m8_transfer/fixtures_s33.py",
    "eval/m8_transfer/questions_t1.py",
    "eval/m8_transfer/questions_t2.py",
    "eval/m8_transfer/questions_t3.py",
    "eval/m8_transfer/profiles_t1.py",
    "eval/m8_transfer/dataset_builder.py",
    "eval/m8_transfer/dataset_m8_transfer_zh.json",
    "eval/m8_transfer/test_transfer_offline.py",
    "eval/m8_transfer/freeze.py",
)


def compute_hashes() -> dict[str, dict[str, Any]]:
    return {
        rel: {"sha256": sha256((ROOT / rel).read_bytes()).hexdigest(), "bytes": (ROOT / rel).stat().st_size}
        for rel in FROZEN_FILES
    }


def write_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    val = validate_dataset(load_dataset(DEFAULT_DATASET), enforce_minimums=True)
    if not val["ok"]:
        raise ValueError(f"Cannot freeze invalid transfer dataset: {val['errors']}")
    manifest = {
        "frozen_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "transfer_version": TRANSFER_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "reuses_scorer_suite": "eval/m8_system (unchanged)",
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
    return [rel for rel, meta in expected["files"].items() if (actual.get(rel) or {}).get("sha256") != meta["sha256"]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Write or verify M8 transfer freeze manifest.")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    if args.verify:
        bad = verify_manifest(args.manifest)
        print(json.dumps({"verified": not bad, "mismatches": bad}, indent=2))
        return 0 if not bad else 2
    m = write_manifest(args.manifest)
    print(json.dumps({"manifest": str(args.manifest), "file_count": len(m["files"]), "dataset_sha256": m["files"]["eval/m8_transfer/dataset_m8_transfer_zh.json"]["sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
