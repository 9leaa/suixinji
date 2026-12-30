"""Thin Phase B Final black-box runner reusing holdout client, runner, and gates."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_final import (
    DEFAULT_POLL_TIMEOUT_SECONDS,
    PROTOCOL_VERSION,
    SUPPORTED_VARIANTS,
)
from eval.m8_lifecycle_final.cases import build_dataset
from eval.m8_lifecycle_final.grading import evaluate_final_gates, validate_final_dataset
from eval.m8_lifecycle_holdout.gates import (
    RunLedger,
    evaluate_ask_probe,
    evaluate_card_evidence_integrity,
    evaluate_profile_assertion,
    evaluate_state_assertion,
    find_forbidden,
    normalize_text,
)
from eval.m8_lifecycle_holdout.http_client import HttpClientProtocol, LoopbackHttpClient
from eval.m8_lifecycle_holdout.runner import HoldoutEvalRunner, compare_reports
from eval.m8_lifecycle_holdout.schema import (
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)


class FinalEvalRunner(HoldoutEvalRunner):
    """Reuses HoldoutEvalRunner; adds admission_failures separation and multi-subject profile probing."""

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
        if variant not in SUPPORTED_VARIANTS:
            raise ValueError(f"Unsupported variant: {variant!r}")
        self.client = client
        self.variant = variant
        self.space_prefix = validate_space_prefix(space_prefix)
        self.dataset = dataset
        self.counts = validate_final_dataset(dataset)
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval
        self.sleep_fn = sleep_fn
        self.space_map = {sk: f"{self.space_prefix}__{sk}" for sk in dataset["spaces"]}
        self.ledger = RunLedger()
        self.pending_inboxes: dict[str, tuple[str, str]] = {}
        self.post_meta: dict[str, dict[str, Any]] = {}
        self.locked_cards: dict[str, dict[str, Any]] = {}
        self.forget_targets = {
            s["target_note_key"] for s in dataset["steps"] if s.get("kind") == "forget_note"
        }
        self.state: dict[str, Any] = {
            "write_latencies_ms": [],
            "ask_latencies_ms": [],
            "write_errors": [],
            "admission_failures": [],
            "idempotency_violations": [],
            "sequence_order_violations": [],
            "sequence_checks_run": 0,
            "locked_card_violations": [],
            "locked_card_checkpoints": [],
            "ambiguity_state_violations": [],
            "ambiguity_review_violations": [],
            "review_reason_status": "unavailable",
            "cross_space_leaks": [],
            "cross_space_mutations": [],
            "forget_contract_errors": [],
            "forget_leaks": [],
            "card_evidence_leaks": [],
            "state_results": [],
            "profile_endpoint_status": "unavailable",
            "profile_diagnostics": {},
            "profile_results": [],
            "ask_results": [],
        }

    def _do_post(self, step: dict[str, Any], *, wait: bool) -> None:
        nk, sk = step["note_key"], step["space_key"]
        payload = {
            "space_id": self._sid(sk),
            "content": step["content"],
            "user_id": step.get("user_id", "owner"),
            "event_time": step["event_time"],
            "idempotency_key": self._ikey(step["idempotency_key"]),
        }
        self.post_meta[nk] = {"step": step, "payload": payload}
        resp = self.client.request("POST", "/api/notes", json_body=payload)
        self.state["write_latencies_ms"].append(round(resp.elapsed_ms, 2))
        if resp.status_code in (400, 422):
            self.state["admission_failures"].append(
                {
                    "note_key": nk,
                    "space_key": sk,
                    "http_status": resp.status_code,
                    "is_forget_target": nk in self.forget_targets,
                }
            )
            return
        if resp.status_code != 202 or not isinstance(resp.body, dict):
            self.state["write_errors"].append(f"post:{nk}:http_{resp.status_code}")
            return
        b = resp.body
        self.ledger.register_post(
            nk, sk, str(b.get("note_id") or ""), b.get("revision"), b.get("sequence_no"),
            expect_pending_review=step.get("expect_pending_review", "no"),
        )
        iid = str(b.get("inbox_id") or "")
        if iid:
            if wait:
                self._apply_poll(nk, self._poll_write(iid, sk), is_put=False)
            else:
                self.pending_inboxes[nk] = (iid, sk)

    def _sweep_named_profiles(self, base_profiles: dict[str, dict[str, Any] | None]) -> dict[tuple[str, str], dict[str, Any] | None]:
        profiles_by_pair: dict[tuple[str, str], dict[str, Any] | None] = {
            (sk, ""): pb for sk, pb in base_profiles.items()
        }
        named_pairs = sorted(
            {
                (pa["space_key"], str(pa.get("subject") or ""))
                for pa in self.dataset.get("profile_assertions", [])
                if str(pa.get("subject") or "") != ""
            }
        )
        canaries = self.dataset.get("cross_space_canaries") or {}
        for sk, subj in named_pairs:
            sid = self._sid(sk)
            pr = self.client.request("GET", "/api/profile", params={"space_id": sid, "subject": subj})
            diag_key = f"{sk}:{subj}"
            self.state["profile_diagnostics"][diag_key] = {
                "status_code": pr.status_code,
                "body_keys": sorted(pr.body.keys()) if isinstance(pr.body, dict) else [],
                "item_count": len(pr.body["items"]) if isinstance(pr.body, dict) and isinstance(pr.body.get("items"), list) else None,
            }
            if pr.status_code == 200 and isinstance(pr.body, dict) and isinstance(pr.body.get("items"), list):
                profiles_by_pair[(sk, subj)] = pr.body
                self.state["profile_endpoint_status"] = "available"
                self.state["card_evidence_leaks"].extend(
                    evaluate_card_evidence_integrity(sk, f"profile[{subj}]", pr.body["items"], self.ledger)
                )
                for span in self.ledger.all_forgotten_spans(sk):
                    if normalize_text(span) in normalize_text(pr.body):
                        self.state["forget_leaks"].append({"category": "forget_leak", "location": f"{sk}.profile[{subj}]", "code": "forgotten_span_in_profile"})
                other_c = [t for osk, ts in canaries.items() if osk != sk for t in ts]
                leaked = find_forbidden(json.dumps(pr.body, ensure_ascii=False), other_c)
                if leaked:
                    self.state["cross_space_leaks"].append({"category": "cross_space_leak", "location": f"{sk}.profile[{subj}]", "code": f"named_profile_canary_leak:count={len(leaked)}"})
            else:
                profiles_by_pair[(sk, subj)] = None
        return profiles_by_pair

    def run(self) -> dict[str, Any]:
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        for step in self.dataset["steps"]:
            k = step["kind"]
            if k == "post_note":
                self._do_post(step, wait=True)
            elif k == "post_note_async":
                self._do_post(step, wait=False)
            elif k == "poll_notes":
                self._do_poll_notes(step)
            elif k == "replay_note":
                self._do_replay(step)
            elif k == "conflict_note":
                self._do_conflict(step)
            elif k == "put_note":
                self._do_put(step)
            elif k == "forget_note":
                self._do_forget(step)
            elif k == "lock_card":
                self._do_lock_card(step)
            elif k == "checkpoint_locked_card":
                self._do_checkpoint_locked(step)
            elif k == "checkpoint_tasks":
                self._do_checkpoint_tasks(step)
            elif k == "checkpoint_ambiguity":
                self._do_checkpoint_ambiguity(step)
            elif k == "cross_space_mutation_probe":
                self._do_cross_space_mutation(step)

        reads = self._sweep_space_reads()
        profiles_by_pair = self._sweep_named_profiles(reads["profiles"])

        for a in self.dataset.get("state_assertions", []):
            sk = a["space_key"]
            cards = reads["tasks"][sk] if a.get("surface") == "tasks" else reads["overviews"][sk][1]
            self.state["state_results"].append(evaluate_state_assertion(a, cards, self.ledger))

        for pa in self.dataset.get("profile_assertions", []):
            pair = (pa["space_key"], str(pa.get("subject") or ""))
            pb = profiles_by_pair.get(pair)
            if pb is not None:
                pr_eval = evaluate_profile_assertion(pa, pb)
                pr_eval["profile_scope"] = pa.get("profile_scope", "self")
                self.state["profile_results"].append(pr_eval)
            elif self.state["profile_endpoint_status"] == "available":
                self.state["profile_results"].append(
                    {
                        "assertion_id": pa["assertion_id"],
                        "profile_scope": pa.get("profile_scope", "self"),
                        "passed": False,
                        "outcome": "failure",
                        "reasons": ["subject_profile_http_unavailable"],
                    }
                )

        canaries = self.dataset.get("cross_space_canaries") or {}
        for probe in self.dataset.get("ask_probes", []):
            sk = probe["space_key"]
            resp = self.client.request("GET", "/api/ask", params={"space_id": self._sid(sk), "q": probe["query"], "top_k": probe.get("top_k", 5)})
            self.state["ask_latencies_ms"].append(round(resp.elapsed_ms, 2))
            p_ctx = dict(probe)
            p_ctx["_other_canaries_map"] = canaries
            self.state["ask_results"].append(
                evaluate_ask_probe(p_ctx, resp.body if resp.status_code == 200 else None, self.ledger, reads["live_mem_ids"], variant=self.variant)
            )

        summary = evaluate_final_gates(self.state, self.ledger, variant=self.variant)
        return {
            "protocol_version": PROTOCOL_VERSION,
            "dataset_name": self.dataset.get("dataset_name"),
            "variant": self.variant,
            "space_prefix": self.space_prefix,
            "started_at_utc": started,
            "finished_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "counts": self.counts,
            "write_error_count": len(self.state["write_errors"]),
            "write_errors": self.state["write_errors"],
            "admission_failure_count": len(self.state["admission_failures"]),
            "admission_failures": self.state["admission_failures"],
            "summary": summary,
            "state_results": self.state["state_results"],
            "profile_results": self.state["profile_results"],
            "ask_results": self.state["ask_results"],
            "latency_ms": {"write_count": len(self.state["write_latencies_ms"]), "ask_count": len(self.state["ask_latencies_ms"])},
        }


def render_final_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    oc = s.get("outcome_counts", {})
    lines = [
        f"# Phase B Final Report (`{report['variant']}`)",
        "",
        f"- Verdict: **{s['verdict']}** | Space prefix: `{report['space_prefix']}` | Write errors: `{report['write_error_count']}` | Admission failures: `{report['admission_failure_count']}`",
        f"- Outcomes: `actual_leaks={oc.get('actual_leaks', 0)}`, `admission_failures={oc.get('admission_failures', 0)}`, `expected_pending={oc.get('expected_pending_reviews', 0)}`, `unexpected_pending={oc.get('unexpected_pending_reviews', 0)}`, `misses={oc.get('misses', 0)}` (pending-linked: `{oc.get('misses_linked_to_unexpected_pending', 0)}`), `failures={oc.get('failures', 0)}`",
        "",
        "| Gate | Hard | Status | Score | Threshold | Violations |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for g in s["gates"]:
        sc = "N/A" if g["score"] is None else f"{g['score']:.2%}"
        lines.append(f"| `{g['gate_id']}` | {'YES' if g['hard'] else 'NO'} | `{g['status']}` | {sc} | {g['threshold']:.0%} | {g['violation_count']} |")
    return "\n".join(lines) + "\n"


def _default_prefix(variant: str) -> str:
    return f"m8f-{variant}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="M8 Phase B Final black-box runner")
    p.add_argument("--variant", choices=SUPPORTED_VARIANTS, default="candidate")
    p.add_argument("--base-url", help="Loopback HTTP URL (e.g. http://127.0.0.1:18690)")
    p.add_argument("--space-prefix", help="Unique fresh space prefix")
    p.add_argument("--dataset", help="Optional frozen JSON dataset path")
    p.add_argument("--poll-timeout", type=float, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    p.add_argument("--poll-interval", type=float, default=1.5)
    p.add_argument("--verify-freeze", help="Path to m8_final_freeze_manifest.json")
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
    validate_final_dataset(dataset)
    report = FinalEvalRunner(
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
        Path(args.markdown).write_text(render_final_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(json.dumps({"variant": report["variant"], "space_prefix": prefix, "verdict": s["verdict"], "hard_failed": s["hard_failed"], "soft_failed": s["soft_failed"], "unavailable_gates": s["unavailable_gates"], "outcome_counts": s["outcome_counts"]}, ensure_ascii=False))
    return 0 if s["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
