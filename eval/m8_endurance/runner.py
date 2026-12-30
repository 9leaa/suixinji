"""Thin Phase B Endurance runner directly reusing unchanged eval.m8_liveness revision-aware logic."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from eval.m8_endurance import (
    DEFAULT_POLL_TIMEOUT_SECONDS,
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
    SUPPORTED_VARIANTS,
)
from eval.m8_endurance.cases import build_dataset
from eval.m8_lifecycle_holdout.http_client import HttpClientProtocol, LoopbackHttpClient
from eval.m8_lifecycle_holdout.runner import compare_reports
from eval.m8_lifecycle_holdout.schema import (
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)
from eval.m8_liveness import PROTOCOL_VERSION as LIVENESS_PROTOCOL_VERSION
from eval.m8_liveness.runner import (
    LivenessEvalRunner,
    render_liveness_markdown,
    validate_liveness_dataset,
)


def validate_endurance_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    compat = dict(data)
    compat["protocol_version"] = LIVENESS_PROTOCOL_VERSION
    counts = validate_liveness_dataset(compat)
    if not (MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT):
        raise ValueError(f"Endurance writes {counts['total_synthetic_writes']} outside [{MIN_WRITES_PER_VARIANT}, {MAX_WRITES_PER_VARIANT}]")
    if not (MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES):
        raise ValueError(f"Endurance QA probes {counts['ask_probes']} outside [{MIN_QA_PROBES}, {MAX_QA_PROBES}]")
    return counts


class EnduranceEvalRunner(LivenessEvalRunner):
    """Zero-duplication subclass directly reusing unchanged LivenessEvalRunner & LivenessLedger."""

    def __init__(
        self,
        client: HttpClientProtocol,
        *,
        variant: str,
        space_prefix: str,
        dataset: dict[str, Any],
        poll_timeout: float = DEFAULT_POLL_TIMEOUT_SECONDS,
        poll_interval: float = 1.5,
        sleep_fn: Any = time.sleep,
    ) -> None:
        validate_endurance_dataset(dataset)
        compat = dict(dataset)
        compat["protocol_version"] = LIVENESS_PROTOCOL_VERSION
        super().__init__(
            client,
            variant=variant,
            space_prefix=space_prefix,
            dataset=compat,
            poll_timeout=poll_timeout,
            poll_interval=poll_interval,
            sleep_fn=sleep_fn,
        )
        self.dataset = dataset

    def run(self) -> dict[str, Any]:
        report = super().run()
        report["protocol_version"] = PROTOCOL_VERSION
        return report


def render_endurance_markdown(report: dict[str, Any]) -> str:
    return render_liveness_markdown(report).replace("# Phase B Liveness Report", "# Phase B Endurance Report", 1)


def _default_prefix(variant: str) -> str:
    return f"m8en-{variant}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="M8 Phase B Endurance black-box runner")
    p.add_argument("--variant", choices=SUPPORTED_VARIANTS, default="candidate")
    p.add_argument("--base-url", help="Loopback HTTP URL (e.g. http://127.0.0.1:18692)")
    p.add_argument("--space-prefix", help="Unique fresh space prefix")
    p.add_argument("--dataset", help="Optional frozen JSON dataset path")
    p.add_argument("--poll-timeout", type=float, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    p.add_argument("--poll-interval", type=float, default=1.5)
    p.add_argument("--verify-freeze", help="Path to m8_endurance_freeze_manifest.json")
    p.add_argument("--verify-only", action="store_true")
    p.add_argument("--compare", nargs=2, metavar=("BASELINE_JSON", "CANDIDATE_JSON"))
    p.add_argument("--output", help="Output JSON report path")
    p.add_argument("--markdown", help="Optional Markdown summary path")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parents[2]
    if args.verify_freeze:
        chk = verify_freeze_manifest(Path(args.verify_freeze), repo_root)
        print(json.dumps({"freeze_check": chk["ok"], "checked_files": chk["checked_files"], "mismatches": chk["mismatches"]}, ensure_ascii=False))
        if not chk["ok"]:
            return 2
        if args.verify_only:
            return 0
    elif args.verify_only:
        raise SystemExit("--verify-only requires --verify-freeze")

    if args.compare:
        b = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        c = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        cmp_res = compare_reports(b, c)
        cmp_res["protocol_version"] = PROTOCOL_VERSION
        cmp_res["baseline_longitudinal"] = b["summary"].get("longitudinal_diagnostics", {})
        cmp_res["candidate_longitudinal"] = c["summary"].get("longitudinal_diagnostics", {})
        cmp_res["baseline_mixed_salvage"] = b["summary"].get("mixed_salvage_diagnostics", {})
        cmp_res["candidate_mixed_salvage"] = c["summary"].get("mixed_salvage_diagnostics", {})
        cmp_res["baseline_liveness"] = b["summary"].get("liveness_diagnostics", {})
        cmp_res["candidate_liveness"] = c["summary"].get("liveness_diagnostics", {})
        if args.output:
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(json.dumps(cmp_res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(cmp_res, ensure_ascii=False, indent=2))
        return 0

    if not args.base_url:
        raise SystemExit("--base-url is required for live execution")
    base_url = validate_loopback_url(args.base_url)
    prefix = validate_space_prefix(args.space_prefix) if args.space_prefix else _default_prefix(args.variant)
    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8")) if args.dataset else build_dataset()
    validate_endurance_dataset(dataset)
    report = EnduranceEvalRunner(
        LoopbackHttpClient(base_url),
        variant=args.variant,
        space_prefix=prefix,
        dataset=dataset,
        poll_timeout=args.poll_timeout,
        poll_interval=args.poll_interval,
    ).run()
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.markdown:
        Path(args.markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(args.markdown).write_text(render_endurance_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(json.dumps({"variant": report["variant"], "space_prefix": prefix, "verdict": s["verdict"], "hard_failed": s["hard_failed"], "soft_failed": s["soft_failed"], "unavailable_gates": s["unavailable_gates"], "outcome_counts": s["outcome_counts"], "longitudinal_diagnostics": s.get("longitudinal_diagnostics", {}).get("holds_summary"), "liveness_diagnostics": s.get("liveness_diagnostics")}, ensure_ascii=False))
    return 0 if s["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
