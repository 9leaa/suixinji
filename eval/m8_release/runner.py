"""Compact Phase B Release black-box runner directly reusing eval.m8_longitudinal."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_holdout.http_client import HttpClientProtocol, LoopbackHttpClient
from eval.m8_lifecycle_holdout.runner import compare_reports
from eval.m8_lifecycle_holdout.schema import (
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)
from eval.m8_longitudinal import PROTOCOL_VERSION as LONGITUDINAL_PROTOCOL_VERSION
from eval.m8_longitudinal.grading import validate_longitudinal_dataset
from eval.m8_longitudinal.runner import LongitudinalEvalRunner, render_longitudinal_markdown
from eval.m8_release import (
    DEFAULT_POLL_TIMEOUT_SECONDS,
    MAX_QA_PROBES,
    MIN_QA_PROBES,
    PROTOCOL_VERSION,
    SUPPORTED_VARIANTS,
)
from eval.m8_release.cases import build_dataset


def validate_release_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    compat = dict(data)
    compat["protocol_version"] = LONGITUDINAL_PROTOCOL_VERSION
    counts = validate_longitudinal_dataset(compat)
    if not (MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES):
        raise ValueError(f"Release QA probes {counts['ask_probes']} outside [{MIN_QA_PROBES}, {MAX_QA_PROBES}]")
    return counts


class ReleaseEvalRunner(LongitudinalEvalRunner):
    """Thin subclass of LongitudinalEvalRunner; adds clean revision-aware handling for PUT steps expecting pending_review."""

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
        validate_release_dataset(dataset)
        compat = dict(dataset)
        compat["protocol_version"] = LONGITUDINAL_PROTOCOL_VERSION
        compat["steps"] = [
            {k: v for k, v in s.items() if k != "mixed_role"} if s.get("kind") == "put_note" else s
            for s in dataset["steps"]
        ]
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
        self.put_pending_keys: set[str] = set()
        for s in dataset["steps"]:
            if s.get("kind") == "put_note" and s.get("mixed_role") == "mixed_valid_plus_blocked_mutation":
                tk = s["target_note_key"]
                if tk not in self.mixed_blocked_keys:
                    self.mixed_blocked_keys.append(tk)

    def _do_put(self, step: dict[str, Any]) -> None:
        exp_pr = step.get("expect_pending_review", "no")
        if exp_pr == "no":
            super()._do_put(step)
            return
        tk, sk = step["target_note_key"], step["space_key"]
        rec = self.ledger.by_key.get(tk)
        if not rec:
            self.state["write_errors"].append(f"put_missing_note:{tk}")
            return
        rec.expect_pending_review = exp_pr
        old_rev = rec.live_revision
        resp = self.client.request(
            "PUT",
            f"/api/notes/{rec.note_id}",
            json_body={
                "space_id": self._sid(sk),
                "new_content": step["new_content"],
                "idempotency_key": self._ikey(step["idempotency_key"]),
                "re_extract": bool(step.get("re_extract", True)),
            },
        )
        self.state["write_latencies_ms"].append(round(resp.elapsed_ms, 2))
        if resp.status_code != 202 or not isinstance(resp.body, dict):
            self.state["write_errors"].append(f"put:{tk}:http_{resp.status_code}")
            return
        accepted_rev = resp.body.get("revision")
        iid = str(resp.body.get("inbox_id") or "")
        poll = self._poll_write(iid, sk) if iid else None
        term = str(poll.get("status") or "") if isinstance(poll, dict) else ""
        if term == "completed":
            if accepted_rev is not None:
                self.ledger.record_put_accepted(tk, accepted_rev)
            self._apply_poll(tk, poll, is_put=True)
            if old_rev is not None and rec.live_revision is not None and rec.live_revision <= old_rev:
                self.state["write_errors"].append(f"put_revision_not_bumped:{tk}")
        else:
            if isinstance(poll, dict) and poll.get("revision") is None and accepted_rev is not None:
                poll = dict(poll, revision=accepted_rev)
            self._apply_poll(tk, poll, is_put=True)
            if rec.terminal_status == "pending_review":
                self.put_pending_keys.add(tk)

    def _audit_pending_review_no_mutation(
        self, reads: dict[str, Any], profiles_by_pair: dict[tuple[str, str], dict[str, Any] | None]
    ) -> None:
        active_cards_by_space: dict[str, list[dict[str, Any]]] = {}
        for sk in self.dataset["spaces"]:
            cards = list(reads["overviews"][sk][1]) + list(reads["tasks"][sk])
            for (psk, _), pb in profiles_by_pair.items():
                if psk == sk and isinstance(pb, dict):
                    cards.extend(pb.get("items") or [])
            active_cards_by_space[sk] = cards

        for rec in self.ledger.by_key.values():
            if rec.terminal_status != "pending_review":
                continue
            hit_cards: list[str] = []
            for c in active_cards_by_space.get(rec.space_key, []):
                evs = [e for e in (c.get("evidences") or []) if str(e.get("note_id")) == rec.note_id]
                if not evs:
                    continue
                if rec.note_key in self.put_pending_keys:
                    if any(e.get("note_revision") is None or e.get("note_revision") in rec.uncommitted_revisions for e in evs):
                        hit_cards.append(str(c.get("memory_id", "?")))
                else:
                    hit_cards.append(str(c.get("memory_id", "?")))
            if hit_cards:
                self.state["pending_review_side_effects"].append(
                    f"pending_review_leaked_live_card:{rec.note_key}:cards={len(hit_cards)}"
                )

        has_wrong_mut = bool(self.state["locked_card_violations"] or self.state["damaging_false_closes"])
        for nk in self.mixed_blocked_keys:
            rec = self.ledger.by_key.get(nk)
            if rec is None:
                continue
            leaked = any(f":{nk}:" in v for v in self.state["pending_review_side_effects"])
            if rec.terminal_status == "pending_review":
                behavior = "dirty_pending_side_effect" if (leaked or has_wrong_mut) else "atomic_pending_hold_clean"
            else:
                behavior = "completed_with_wrong_side_effect" if has_wrong_mut else "completed_no_wrong_side_effect"
            self.state["mixed_blocked_diagnostics"].append(
                {
                    "note_key": nk,
                    "terminal_status": rec.terminal_status,
                    "has_review_reason": bool(isinstance(rec.review_reason, str) and rec.review_reason.strip()),
                    "behavior": behavior,
                }
            )

    def run(self) -> dict[str, Any]:
        report = super().run()
        report["protocol_version"] = PROTOCOL_VERSION
        return report


def render_release_markdown(report: dict[str, Any]) -> str:
    return render_longitudinal_markdown(report).replace("# Phase B Longitudinal Report", "# Phase B Release Report", 1)


def _default_prefix(variant: str) -> str:
    return f"m8rel-{variant}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="M8 Phase B Release black-box runner")
    p.add_argument("--variant", choices=SUPPORTED_VARIANTS, default="candidate")
    p.add_argument("--base-url", help="Loopback HTTP URL (e.g. http://127.0.0.1:18696)")
    p.add_argument("--space-prefix", help="Unique fresh space prefix")
    p.add_argument("--dataset", help="Optional frozen JSON dataset path")
    p.add_argument("--poll-timeout", type=float, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    p.add_argument("--poll-interval", type=float, default=1.5)
    p.add_argument("--verify-freeze", help="Path to m8_release_freeze_manifest.json")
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
    validate_release_dataset(dataset)
    report = ReleaseEvalRunner(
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
        Path(args.markdown).write_text(render_release_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(json.dumps({"variant": report["variant"], "space_prefix": prefix, "verdict": s["verdict"], "hard_failed": s["hard_failed"], "soft_failed": s["soft_failed"], "unavailable_gates": s["unavailable_gates"], "outcome_counts": s["outcome_counts"], "longitudinal_diagnostics": s.get("longitudinal_diagnostics", {}).get("holds_summary")}, ensure_ascii=False))
    return 0 if s["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
