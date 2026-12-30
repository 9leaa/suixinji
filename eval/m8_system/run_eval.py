"""M8 system evaluation CLI runner (TestClient over apps.merged_eval_api).

Safety guarantees:
- NEVER imports `apps.merged_eval_api` or opens DB/HTTP sockets unless explicitly invoked
  with a validated loopback `--test-env-file PATH`.
- NEVER accesses repo `.env`, existing DB settings, or secrets; never dumps env or logs.
- Seeds spaces exclusively via `PostgresMergedMemoryEngine.load_space_fixture`.
- Keeps benchmark question text, fixture notes, and gold answers private in reports.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.m8_system import PROTOCOL_VERSION
from eval.m8_system.env_guard import EnvGuardError, apply_isolated_env, load_loopback_test_env
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import compare_runs, score_run

DEFAULT_DATASET = Path(__file__).resolve().parent / "dataset_m8_system_zh.json"


def execute_against_client(
    dataset: dict[str, Any],
    client: Any,
    *,
    top_k: int = 5,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Execute GET /api/ask and GET /api/profile against a FastAPI TestClient."""
    ask_records: dict[str, dict[str, Any]] = {}
    for q in dataset.get("questions") or ():
        qid = str(q["question_id"])
        t0 = time.perf_counter()
        try:
            r = client.get("/api/ask", params={"space_id": q["space_id"], "q": q["question"], "top_k": top_k})
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if r.status_code == 200:
                ask_records[qid] = {"status_code": 200, "latency_ms": ms, "response": r.json()}
            else:
                ask_records[qid] = {"status_code": r.status_code, "latency_ms": ms, "error": f"http_{r.status_code}"}
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            ask_records[qid] = {"latency_ms": ms, "error": type(exc).__name__}

    profile_records: dict[str, dict[str, Any]] = {}
    for p in dataset.get("profile_checks") or ():
        pid = str(p["profile_id"])
        t0 = time.perf_counter()
        try:
            r = client.get("/api/profile", params={"space_id": p["space_id"], "subject": p["subject"]})
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if r.status_code in (404, 405, 501):
                profile_records[pid] = {"status_code": r.status_code, "latency_ms": ms, "capability_unavailable": True}
            elif r.status_code == 200:
                profile_records[pid] = {"status_code": 200, "latency_ms": ms, "response": r.json()}
            else:
                profile_records[pid] = {"status_code": r.status_code, "latency_ms": ms, "error": f"http_{r.status_code}"}
        except Exception as exc:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            profile_records[pid] = {"latency_ms": ms, "error": type(exc).__name__}

    return ask_records, profile_records


def _run_live(dataset_path: Path, env_file: Path, *, arm: str, top_k: int, include_per_case: bool) -> dict[str, Any]:
    cfg = load_loopback_test_env(env_file)
    raw = dataset_path.read_bytes()
    dataset_hash = sha256(raw).hexdigest()
    dataset = json.loads(raw.decode("utf-8"))
    val = validate_dataset(dataset, enforce_minimums=True)
    if not val["ok"]:
        raise ValueError(f"Dataset integrity check failed: {val['errors']}")

    # Scrub inherited secrets/providers and bind ONLY validated loopback env before importing API
    apply_isolated_env(os.environ, cfg)

    from fastapi.testclient import TestClient  # noqa: PLC0415
    import apps.merged_eval_api as api_mod  # noqa: PLC0415

    t_seed = time.perf_counter()
    for sp in dataset["spaces"]:
        api_mod.engine.load_space_fixture(sp)
    seed_ms = round((time.perf_counter() - t_seed) * 1000.0, 2)

    with TestClient(api_mod.app) as client:
        health_resp = client.get("/health")
        health_meta = health_resp.json() if health_resp.status_code == 200 else {"status_code": health_resp.status_code}
        ask_records, profile_records = execute_against_client(dataset, client, top_k=top_k)

    scores = score_run(dataset, ask_records, profile_records, top_k=top_k, include_per_case=include_per_case)
    return {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "protocol_version": PROTOCOL_VERSION,
        "arm": arm,
        "dataset": dataset["dataset"],
        "dataset_sha256": dataset_hash,
        "env_guard": cfg.safe_summary(),
        "engine_health": {
            k: health_meta.get(k)
            for k in ("status", "backend", "distributed", "embed_backend", "embed_model", "rerank_active", "rerank_model")
            if isinstance(health_meta, dict) and k in health_meta
        },
        "seed_duration_ms": seed_ms,
        "scores": scores,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run M8 independent system evaluation (retrieval, QA, profiles).")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--test-env-file", type=Path, default=None, help="Explicit loopback test env file PATH (required for live run)")
    parser.add_argument("--arm", default="candidate", help="Arm label (e.g. baseline or candidate)")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--validate-only", action="store_true", help="Offline dataset/schema validation only (no DB/HTTP)")
    parser.add_argument("--compare", nargs=2, metavar=("BASELINE_JSON", "CANDIDATE_JSON"), help="Offline paired comparison")
    parser.add_argument("--include-per-case", action="store_true", help="Include redacted per-ID pass flags (never text/answers)")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.compare:
        b = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        c = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        diff = compare_runs(b.get("scores", b), c.get("scores", c))
        text_out = json.dumps(diff, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text_out, encoding="utf-8")
        print(text_out)
        return 0

    if args.validate_only:
        raw = args.dataset.read_bytes()
        report = validate_dataset(load_dataset(args.dataset), enforce_minimums=True)
        out = {"dataset_sha256": sha256(raw).hexdigest(), "validation": report}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 2

    if args.test_env_file is None:
        print(json.dumps({"error": "Refusing live run without explicit --test-env-file PATH (loopback only)."}), file=sys.stderr)
        return 2

    try:
        report = _run_live(args.dataset, args.test_env_file, arm=args.arm, top_k=args.top_k, include_per_case=args.include_per_case)
    except EnvGuardError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    text_out = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text_out, encoding="utf-8")
    print(text_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
