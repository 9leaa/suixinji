"""Paired OLD dual vs NEW dual evaluation harness for sealed M7 holdout.

Guarantees:
  - Uses the exact frozen M6 `scorer.py` and `run_eval.py` without modifying either file.
  - Runs `old_dual` and `new_dual` in completely separate Python subprocesses.
  - Loads the read-only frozen OLD T2 module via `importlib` override into `sys.modules["memory.dual_extraction"]`
    before importing `eval.m5_extraction.run_eval` — zero source swaps, zero writes outside eval/report paths.
  - Verifies SHA-256 hashes of frozen scorer, runner, dataset, and OLD dual module before executing.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import importlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_OLD_MODULE = Path(__file__).resolve().parent / "frozen" / "m6_dual.py"
EXPECTED_OLD_MODULE_SHA256 = "4e3860cdb37642546f095c83c9c7afa98ef2ccc149dcb5acd058b5e0f9b46c99"
EXPECTED_FROZEN_M6_HASHES = {
    "eval/m5_extraction/scorer.py": "4c217ad37ff2c2cf1bfc394f477c709e026d440356c1ce9b6dae970d252bbe7a",
    "eval/m5_extraction/run_eval.py": "fe005bfb8a6af86dae3846f15774d54388da22ab873ffdfbeb89d2b9bb8cb83f",
    "eval/m5_extraction/schema.py": "1aa7b371878c776cf61b1cb4894e7730481eb279c1077a43e92f0427eb25ee43",
}


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _verify_frozen_m6_infrastructure() -> dict[str, str]:
    actual: dict[str, str] = {}
    for rel, want in EXPECTED_FROZEN_M6_HASHES.items():
        got = _file_sha256(ROOT / rel)
        if got != want:
            raise RuntimeError(f"Frozen M6 infrastructure hash mismatch for {rel}: got={got}, want={want}")
        actual[rel] = got
    return actual


def _inject_old_dual_module(old_module_path: Path, expected_sha256: str) -> tuple[str, str]:
    """Load read-only frozen OLD dual_extraction.py into sys.modules before importing run_eval."""
    if not old_module_path.exists():
        raise FileNotFoundError(f"Frozen old dual module not found: {old_module_path}")
    got_sha = _file_sha256(old_module_path)
    if expected_sha256 and got_sha != expected_sha256:
        raise RuntimeError(f"Frozen old dual SHA256 mismatch: got={got_sha}, want={expected_sha256}")

    # Ensure parent package `memory` is imported first, then bind exact module spec into sys.modules.
    mem_pkg = importlib.import_module("memory")
    spec = importlib.util.spec_from_file_location("memory.dual_extraction", str(old_module_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to build import spec for {old_module_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["memory.dual_extraction"] = mod
    spec.loader.exec_module(mod)
    setattr(mem_pkg, "dual_extraction", mod)
    return str(Path(mod.__file__).resolve()), got_sha


class _OfflineFakeLLM:
    """Offline deterministic stub used ONLY when --offline-fake-llm is explicitly set for isolation tests."""

    model = "offline-fake-dual"
    enabled = True

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        cb = kwargs.get("on_usage")
        if callable(cb):
            cb({"total_tokens": 100})
        return json.dumps({"candidates": [], "pending_fragments": []}, ensure_ascii=False)


def _extract_primary_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    ov = metrics["overall"]
    b1 = metrics["bucket1_independent"]
    b2 = metrics["bucket2_deferred_and_mixed"]
    b3 = metrics["bucket3_t2_empty"]
    qb = metrics["quality_and_boundaries"]
    perf = metrics["performance"]
    return {
        "full_case_pass": f"{ov['case_pass_count']}/{metrics['total_cases']}",
        "full_case_pass_rate": ov["case_pass_rate"],
        "strict_hits_tp": ov["strict_independent"]["tp"],
        "strict_fp": ov["strict_independent"]["fp"],
        "strict_fn": ov["strict_independent"]["fn"],
        "strict_f1": ov["strict_independent"]["f1"],
        "span_hits_tp": b1["tp"],
        "span_fp": b1["fp"],
        "span_fn": b1["fn"],
        "span_f1": b1["f1"],
        "indep_gold_total": b1["denominator_gold_items"],
        "defer_hits": b2["dependent_correctly_deferred"],
        "defer_gold_total": b2["defer_gold_total"],
        "defer_pred_total": b2["defer_pred_total"],
        "defer_precision": b2["defer_precision"],
        "needs_context_pass": f"{b2['needs_context_pass']}/{b2['needs_context_cases']}",
        "mixed_pass": f"{b2['mixed_pass']}/{b2['mixed_cases']}",
        "mixed_integrity_rate": b2["mixed_integrity_rate"],
        "t2_empty_true_rate": b3["true_empty_rate"],
        "core_slot_accuracy": qb["structured_core_slot_accuracy"],
        "due_normalized_accuracy": qb["due_normalized_accuracy"],
        "total_tokens": perf["total_tokens"],
        "avg_llm_calls_per_msg": perf["avg_llm_calls_per_msg"],
        "error_cases": ov["error_cases"],
        "latency_p50_ms": perf["latency_p50_ms"],
        "latency_p95_ms": perf["latency_p95_ms"],
        "avg_branch_overlap_ratio": perf["avg_branch_overlap_ratio"],
    }


def _run_single_arm(args: argparse.Namespace) -> int:
    infra_hashes = _verify_frozen_m6_infrastructure()
    dataset_bytes = args.dataset.read_bytes()
    dataset_sha256 = sha256(dataset_bytes).hexdigest()
    dataset = json.loads(dataset_bytes.decode("utf-8"))

    if args.arm == "old_dual":
        mod_path, mod_sha = _inject_old_dual_module(args.old_module, args.old_module_sha256)
    else:
        import memory.dual_extraction as new_mod

        mod_path = str(Path(new_mod.__file__).resolve())
        mod_sha = _file_sha256(Path(mod_path))

    # Import frozen M6 run_eval & scorer AFTER module binding so DualExtractor points strictly to the target arm.
    from eval.m5_extraction import run_eval as frozen_run_eval
    from eval.m5_extraction.scorer import PROTOCOL_VERSION, score_predictions

    actual_loaded = str(Path(sys.modules["memory.dual_extraction"].__file__).resolve())
    if actual_loaded != mod_path:
        raise RuntimeError(f"Module isolation check failed: expected {mod_path}, loaded {actual_loaded}")

    if args.offline_fake_llm:
        llm: Any = _OfflineFakeLLM()
        llm_status = "offline_fake_llm(isolation_test_only)"
    else:
        if args.test_env_file is None:
            raise ValueError("--test-env-file is required for live execution")
        llm, llm_status = frozen_run_eval._load_whitelisted_test_env(
            args.test_env_file, provider=args.provider, model_override=args.model
        )
        if llm is None:
            raise RuntimeError(llm_status)
        ok, probe = frozen_run_eval._probe_llm_connectivity(llm)
        llm_status = f"{llm_status} | probe={probe}"
        if not ok:
            raise RuntimeError(llm_status)

    preds = frozen_run_eval.run_merged_dual_llm(dataset, llm)
    metrics = score_predictions(dataset, preds)

    out_payload = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "arm": args.arm,
        "protocol_version": PROTOCOL_VERSION,
        "dataset": dataset["dataset"],
        "dataset_sha256": dataset_sha256,
        "case_count": len(dataset["cases"]),
        "dual_module_path": mod_path,
        "dual_module_sha256": mod_sha,
        "frozen_m6_hashes": infra_hashes,
        "model": getattr(llm, "model", ""),
        "llm_status": llm_status,
        "primary_summary": _extract_primary_summary(metrics),
        "metrics": metrics,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


def _run_paired(args: argparse.Namespace) -> int:
    infra_hashes = _verify_frozen_m6_infrastructure()
    dataset_sha256 = _file_sha256(args.dataset)
    stem = args.output.stem
    old_out = args.output.parent / f"{stem}_old_dual.json"
    new_out = args.output.parent / f"{stem}_new_dual.json"

    base_cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--dataset",
        str(args.dataset),
        "--old-module",
        str(args.old_module),
        "--old-module-sha256",
        str(args.old_module_sha256),
        "--provider",
        str(args.provider),
        "--model",
        str(args.model),
    ]
    if args.offline_fake_llm:
        base_cmd.append("--offline-fake-llm")
    elif args.test_env_file is not None:
        base_cmd.extend(["--test-env-file", str(args.test_env_file)])

    for arm, arm_out in (("old_dual", old_out), ("new_dual", new_out)):
        cmd = [*base_cmd, "--arm", arm, "--output", str(arm_out)]
        proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Arm {arm} subprocess failed with exit code {proc.returncode}")

    old_data = json.loads(old_out.read_text(encoding="utf-8"))
    new_data = json.loads(new_out.read_text(encoding="utf-8"))

    if old_data["dual_module_sha256"] != args.old_module_sha256:
        raise RuntimeError("Paired check failed: old_dual SHA256 mismatch")
    if Path(new_data["dual_module_path"]).resolve() != (ROOT / "memory/dual_extraction.py").resolve():
        raise RuntimeError("Paired check failed: new_dual did not load workspace memory/dual_extraction.py")

    old_s = old_data["primary_summary"]
    new_s = new_data["primary_summary"]
    tok_old = old_s["total_tokens"]
    tok_new = new_s["total_tokens"]
    tok_delta_pct = round(((tok_new - tok_old) / tok_old) * 100.0, 2) if tok_old else None

    paired = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "experiment": "m7_paired_old_vs_new_dual",
        "protocol_version": old_data["protocol_version"],
        "dataset": old_data["dataset"],
        "dataset_sha256": dataset_sha256,
        "case_count": old_data["case_count"],
        "frozen_m6_hashes": infra_hashes,
        "arms": {
            "old_dual": {
                "result_file": str(old_out.relative_to(ROOT)) if old_out.is_relative_to(ROOT) else str(old_out),
                "dual_module_path": old_data["dual_module_path"],
                "dual_module_sha256": old_data["dual_module_sha256"],
                "model": old_data["model"],
                "llm_status": old_data["llm_status"],
                "primary_summary": old_s,
            },
            "new_dual": {
                "result_file": str(new_out.relative_to(ROOT)) if new_out.is_relative_to(ROOT) else str(new_out),
                "dual_module_path": new_data["dual_module_path"],
                "dual_module_sha256": new_data["dual_module_sha256"],
                "model": new_data["model"],
                "llm_status": new_data["llm_status"],
                "primary_summary": new_s,
            },
        },
        "paired_delta_new_minus_old": {
            "full_case_pass_rate": round(new_s["full_case_pass_rate"] - old_s["full_case_pass_rate"], 4),
            "strict_hits_tp": new_s["strict_hits_tp"] - old_s["strict_hits_tp"],
            "strict_fp": new_s["strict_fp"] - old_s["strict_fp"],
            "strict_fn": new_s["strict_fn"] - old_s["strict_fn"],
            "strict_f1": round(new_s["strict_f1"] - old_s["strict_f1"], 4),
            "mixed_integrity_rate": round(new_s["mixed_integrity_rate"] - old_s["mixed_integrity_rate"], 4),
            "total_tokens": tok_new - tok_old,
            "total_tokens_pct": tok_delta_pct,
            "error_cases": new_s["error_cases"] - old_s["error_cases"],
            "latency_p50_ms": round(new_s["latency_p50_ms"] - old_s["latency_p50_ms"], 2),
            "latency_p95_ms": round(new_s["latency_p95_ms"] - old_s["latency_p95_ms"], 2),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(paired, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(paired, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run paired OLD dual vs NEW dual evaluation on sealed M7 holdout.")
    parser.add_argument("--arm", choices=("paired", "old_dual", "new_dual"), default="paired")
    parser.add_argument("--dataset", type=Path, default=Path(__file__).resolve().parent / "dataset_m7_holdout_zh.json")
    parser.add_argument("--old-module", type=Path, default=DEFAULT_OLD_MODULE)
    parser.add_argument("--old-module-sha256", default=EXPECTED_OLD_MODULE_SHA256)
    parser.add_argument("--test-env-file", type=Path, default=None)
    parser.add_argument("--provider", choices=("dashscope", "openai"), default="dashscope")
    parser.add_argument("--model", default="qwen-plus")
    parser.add_argument("--offline-fake-llm", action="store_true", default=False)
    parser.add_argument("--output", type=Path, default=ROOT / "docs/reports/m5-extraction/m7_paired_results.json")
    args = parser.parse_args()
    if args.arm == "paired":
        return _run_paired(args)
    return _run_single_arm(args)


if __name__ == "__main__":
    raise SystemExit(main())
