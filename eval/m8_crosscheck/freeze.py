"""Build, pair-score (via G8 pair_metric), and SHA-256 freeze m8_crosscheck + scorer dependencies."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from eval.m8_crosscheck import CROSSCHECK_VERSION
from eval.m8_crosscheck.fixtures_s91 import build_space_91
from eval.m8_crosscheck.fixtures_s92 import build_space_92
from eval.m8_crosscheck.questions_s91 import build_questions_s91
from eval.m8_crosscheck.questions_s92 import build_questions_s92
from eval.m8_crosscheck.specs import build_pair_specs, build_profiles
from eval.m8_invariance import PAIR_METRIC_VERSION
from eval.m8_invariance.pair_metric import compare_pair_metrics, score_pairs_from_redacted
from eval.m8_system import PROTOCOL_VERSION
from eval.m8_system.schema import load_dataset, validate_dataset

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = Path(__file__).resolve().parent
DEFAULT_DATASET = PKG_DIR / "dataset_m8_crosscheck_zh.json"
DEFAULT_MANIFEST = ROOT / "docs/reports/m8-crosscheck/m8_crosscheck_freeze_manifest.json"

SUITE_FILES = (
    "eval/m8_crosscheck/__init__.py",
    "eval/m8_crosscheck/fixtures_s91.py",
    "eval/m8_crosscheck/fixtures_s92.py",
    "eval/m8_crosscheck/questions_s91.py",
    "eval/m8_crosscheck/questions_s92.py",
    "eval/m8_crosscheck/specs.py",
    "eval/m8_crosscheck/freeze.py",
    "eval/m8_crosscheck/test_crosscheck_offline.py",
    "eval/m8_crosscheck/dataset_m8_crosscheck_zh.json",
    "docs/reports/m8-crosscheck/m8_crosscheck_protocol.md",
)

DEPENDENCY_FILES = (
    "eval/m8_system/schema.py",
    "eval/m8_system/fixtures_helpers.py",
    "eval/m8_system/env_guard.py",
    "eval/m8_system/scorer_retrieval.py",
    "eval/m8_system/scorer_qa.py",
    "eval/m8_system/scorer_profile.py",
    "eval/m8_system/scorer.py",
    "eval/m8_system/run_eval.py",
    "eval/m8_invariance/helpers.py",
    "eval/m8_invariance/pair_metric.py",
)


def build_crosscheck_dataset() -> dict[str, Any]:
    return {
        "dataset": "m8_crosscheck_zh",
        "version": CROSSCHECK_VERSION,
        "language": "zh-CN",
        "as_of_reference": "2026-04-20T12:00:00+08:00",
        "description": "Compact sealed M8 cross-check holdout (2 spaces, 18 pairs + 12 controls = 48 QA, 6 profiles).",
        "spaces": [build_space_91(), build_space_92()],
        "questions": build_questions_s91() + build_questions_s92(),
        "profile_checks": build_profiles(),
    }


def write_dataset(output_path: Path = DEFAULT_DATASET) -> dict[str, Any]:
    ds = build_crosscheck_dataset()
    rep = validate_dataset(ds, enforce_minimums=True)
    if not rep["ok"]:
        raise ValueError(f"Invalid crosscheck dataset: {rep['errors']}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(ds, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rep


def score_crosscheck_pairs(per_q: list[dict[str, Any]]) -> dict[str, Any]:
    res = score_pairs_from_redacted(per_q, build_pair_specs())
    res["crosscheck_version"] = CROSSCHECK_VERSION
    return res


def compute_hashes() -> dict[str, dict[str, Any]]:
    return {
        rel: {"sha256": sha256((ROOT / rel).read_bytes()).hexdigest(), "bytes": (ROOT / rel).stat().st_size}
        for rel in (SUITE_FILES + DEPENDENCY_FILES)
    }


def write_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    val = validate_dataset(load_dataset(DEFAULT_DATASET), enforce_minimums=True)
    if not val["ok"]:
        raise ValueError(f"Cannot freeze invalid crosscheck dataset: {val['errors']}")
    pairs = build_pair_specs()
    manifest = {
        "frozen_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "crosscheck_version": CROSSCHECK_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "reuses_scorer_suite": "eval/m8_system (unchanged)",
        "reuses_pair_metric": f"eval/m8_invariance/pair_metric.py ({PAIR_METRIC_VERSION})",
        "dataset": val["dataset"],
        "counts": {
            **val["counts"],
            "pairs_total": len(pairs),
            "paired_questions_total": len(pairs) * 2,
            "standalone_controls": val["counts"]["questions_total"] - len(pairs) * 2,
            "pairs_by_type": dict(sorted(Counter(p["pair_type"] for p in pairs).items())),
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build, verify/freeze, or pair-compare m8_crosscheck.")
    ap.add_argument("--build", action="store_true", help="Write dataset_m8_crosscheck_zh.json")
    ap.add_argument("--verify", action="store_true", help="Verify SHA-256 manifest (suite + scorer deps)")
    ap.add_argument("--pair-compare", nargs=2, type=Path, metavar=("BASE_JSON", "CAND_JSON"))
    ap.add_argument("--output", type=Path)
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = ap.parse_args(argv)
    if args.build:
        print(json.dumps(write_dataset(), ensure_ascii=False, indent=2))
        return 0
    if args.verify:
        bad = verify_manifest(args.manifest)
        print(json.dumps({"verified": not bad, "mismatches": bad}, indent=2))
        return 0 if not bad else 2
    if args.pair_compare:
        b = score_crosscheck_pairs((json.loads(args.pair_compare[0].read_text()).get("scores") or {})["per_question_redacted"])
        c = score_crosscheck_pairs((json.loads(args.pair_compare[1].read_text()).get("scores") or {})["per_question_redacted"])
        out = {"comparison": compare_pair_metrics(b, c), "baseline": b, "candidate": c}
        txt = json.dumps(out, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(txt + "\n", encoding="utf-8")
        print(txt)
        return 0
    m = write_manifest(args.manifest)
    print(json.dumps({
        "manifest": str(args.manifest),
        "file_count": len(m["files"]),
        "suite_files": len(SUITE_FILES),
        "dependency_files": len(DEPENDENCY_FILES),
        "dataset_sha256": m["files"]["eval/m8_crosscheck/dataset_m8_crosscheck_zh.json"]["sha256"],
        "counts": m["counts"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
