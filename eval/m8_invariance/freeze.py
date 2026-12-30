"""Generate and verify SHA-256 freeze manifest for the M8 sealed metamorphic invariance suite."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_invariance import INVARIANCE_VERSION, PAIR_METRIC_VERSION
from eval.m8_invariance.pairs_spec import build_pair_specs
from eval.m8_system import PROTOCOL_VERSION
from eval.m8_system.schema import load_dataset, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = Path(__file__).resolve().parent
DEFAULT_MANIFEST = ROOT / "docs/reports/m8-invariance/m8_invariance_freeze_manifest.json"
DEFAULT_DATASET = PKG_DIR / "dataset_m8_invariance_zh.json"

FROZEN_FILES = (
    "eval/m8_invariance/__init__.py",
    "eval/m8_invariance/helpers.py",
    "eval/m8_invariance/fixtures_s71.py",
    "eval/m8_invariance/fixtures_s72.py",
    "eval/m8_invariance/fixtures_s73.py",
    "eval/m8_invariance/questions_i1.py",
    "eval/m8_invariance/questions_i2.py",
    "eval/m8_invariance/questions_i3.py",
    "eval/m8_invariance/questions_i4_balance.py",
    "eval/m8_invariance/profiles_i1.py",
    "eval/m8_invariance/pairs_spec.py",
    "eval/m8_invariance/pair_metric.py",
    "eval/m8_invariance/dataset_builder.py",
    "eval/m8_invariance/dataset_m8_invariance_zh.json",
    "eval/m8_invariance/test_invariance_offline.py",
    "eval/m8_invariance/freeze.py",
)


def compute_hashes() -> dict[str, dict[str, Any]]:
    return {
        rel: {"sha256": sha256((ROOT / rel).read_bytes()).hexdigest(), "bytes": (ROOT / rel).stat().st_size}
        for rel in FROZEN_FILES
    }


def write_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    val = validate_dataset(load_dataset(DEFAULT_DATASET), enforce_minimums=True)
    if not val["ok"]:
        raise ValueError(f"Cannot freeze invalid invariance dataset: {val['errors']}")
    pairs = build_pair_specs()
    pair_counts = dict(sorted(Counter(p["pair_type"] for p in pairs).items()))
    manifest = {
        "frozen_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "invariance_version": INVARIANCE_VERSION,
        "pair_metric_version": PAIR_METRIC_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "reuses_scorer_suite": "eval/m8_system (unchanged)",
        "dataset": val["dataset"],
        "counts": {
            **val["counts"],
            "metamorphic_pairs_total": len(pairs),
            "paired_questions_total": len(pairs) * 2,
            "standalone_balance_questions": val["counts"]["questions_total"] - len(pairs) * 2,
            "pairs_by_type": pair_counts,
        },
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
    parser = argparse.ArgumentParser(description="Write or verify M8 invariance freeze manifest.")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    if args.verify:
        bad = verify_manifest(args.manifest)
        print(json.dumps({"verified": not bad, "mismatches": bad}, indent=2))
        return 0 if not bad else 2
    m = write_manifest(args.manifest)
    print(json.dumps({
        "manifest": str(args.manifest),
        "file_count": len(m["files"]),
        "dataset_sha256": m["files"]["eval/m8_invariance/dataset_m8_invariance_zh.json"]["sha256"],
        "counts": m["counts"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
