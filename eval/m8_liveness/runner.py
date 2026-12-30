"""Compact Phase B Liveness runner reusing Release/Longitudinal gates with revision-aware ledger & forget recovery."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from eval.m8_lifecycle_holdout.gates import RunLedger, normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpClientProtocol, LoopbackHttpClient
from eval.m8_lifecycle_holdout.runner import _extract_overview, compare_reports
from eval.m8_lifecycle_holdout.schema import (
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)
from eval.m8_liveness import (
    DEFAULT_POLL_TIMEOUT_SECONDS,
    MAX_QA_PROBES,
    MIN_QA_PROBES,
    PROTOCOL_VERSION,
    SUPPORTED_VARIANTS,
)
from eval.m8_liveness.cases import build_dataset
from eval.m8_longitudinal import PROTOCOL_VERSION as LONGITUDINAL_PROTOCOL_VERSION
from eval.m8_longitudinal.grading import validate_longitudinal_dataset
from eval.m8_longitudinal.runner import render_longitudinal_markdown
from eval.m8_release.runner import ReleaseEvalRunner


def validate_liveness_dataset(data: dict[str, Any]) -> dict[str, int]:
    if data.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError(f"Unexpected protocol_version: {data.get('protocol_version')!r}")
    compat = dict(data)
    compat["protocol_version"] = LONGITUDINAL_PROTOCOL_VERSION
    counts = validate_longitudinal_dataset(compat)
    if not (MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES):
        raise ValueError(f"Liveness QA probes {counts['ask_probes']} outside [{MIN_QA_PROBES}, {MAX_QA_PROBES}]")
    # Verify every span_to_forget is a literal contiguous substring of live note text at that step.
    live_text: dict[str, str] = {}
    for i, s in enumerate(data.get("steps") or []):
        k = s.get("kind")
        if k in ("post_note", "post_note_async"):
            live_text[s["note_key"]] = s["content"]
        elif k == "put_note":
            if s.get("expect_pending_review", "no") == "no":
                live_text[s["target_note_key"]] = s["new_content"]
        elif k == "forget_note":
            tk, span = s["target_note_key"], s.get("span_to_forget", "")
            if span:
                if span not in live_text.get(tk, ""):
                    raise ValueError(f"steps[{i}] span_to_forget is not a literal contiguous substring of {tk}")
                live_text[tk] = live_text[tk].replace(span, "", 1)
            else:
                live_text[tk] = ""
    return counts


class LivenessLedger(RunLedger):
    """Revision-aware ledger: tracks highest seen rev, requires proof of new completed terminal rev on partial forget,
    keeps superseded/pending r1 & still-pending r2 blocked, and tracks live text for literal-quote diagnostics."""

    def __init__(self) -> None:
        super().__init__()
        self.highest_seen_revision: dict[str, int] = {}
        self.note_live_text: dict[str, str] = {}
        self.superseded_pending_recoveries: list[dict[str, Any]] = []

    def _bump_seen(self, note_key: str, rev: Any) -> None:
        if isinstance(rev, int):
            cur = self.highest_seen_revision.get(note_key)
            if cur is None or rev > cur:
                self.highest_seen_revision[note_key] = rev

    def register_post(
        self,
        note_key: str,
        space_key: str,
        note_id: str,
        revision: int | None,
        sequence_no: int | None = None,
        expect_pending_review: str = "no",
    ) -> Any:
        rec = super().register_post(
            note_key, space_key, note_id, revision, sequence_no, expect_pending_review=expect_pending_review
        )
        self._bump_seen(note_key, revision)
        return rec

    def record_terminal_write(
        self,
        note_key: str,
        status: str,
        revision: int | None,
        review_reason: str | None,
        *,
        is_put: bool = False,
    ) -> None:
        super().record_terminal_write(note_key, status, revision, review_reason, is_put=is_put)
        self._bump_seen(note_key, revision)

    def record_put_accepted(self, note_key: str, new_revision: int | None) -> None:
        super().record_put_accepted(note_key, new_revision)
        self._bump_seen(note_key, new_revision)

    def record_partial_forget_outcome(
        self,
        note_key: str,
        span: str,
        *,
        new_revision: int | None,
        inbox_id: str,
        terminal_status: str | None,
        review_reason: str | None,
    ) -> list[str]:
        """Advance live_revision ONLY with explicit proof of a new completed terminal revision; keep r1/still-pending r2 blocked."""
        errors: list[str] = []
        rec = self.by_key.get(note_key)
        if rec is None:
            return [f"forget_missing_note:{note_key}"]
        rec.forgotten_spans.append(span)
        prev_live = rec.live_revision
        prev_seen = prev_live if prev_live is not None else self.highest_seen_revision.get(note_key)
        was_pending = rec.terminal_status == "pending_review"

        if inbox_id:
            st = (terminal_status or "").lower()
            if st == "completed":
                if not isinstance(new_revision, int) or (prev_seen is not None and new_revision <= prev_seen):
                    errors.append(f"partial_forget_missing_new_revision_proof:{note_key}:prev={prev_seen}:got={new_revision}")
                    if prev_live is not None:
                        rec.dead_revisions.add(prev_live)
                    rec.live_revision = None
                    return errors
                if prev_seen is not None:
                    rec.dead_revisions.add(prev_seen)
                rec.live_revision = new_revision
                rec.terminal_status = "completed"
                rec.review_reason = review_reason
                self._bump_seen(note_key, new_revision)
                if note_key in self.note_live_text:
                    self.note_live_text[note_key] = self.note_live_text[note_key].replace(span, "", 1)
                if was_pending:
                    self.superseded_pending_recoveries.append(
                        {"note_key": note_key, "superseded_revision": prev_seen, "completed_revision": new_revision}
                    )
                return errors

            # Non-completed async partial forget (e.g. still-pending r2, superseded, failed, timeout):
            # Neither r1 (contains forgotten span / was pending) nor uncommitted r2 may be live!
            if prev_seen is not None:
                rec.dead_revisions.add(prev_seen)
            if isinstance(new_revision, int):
                rec.uncommitted_revisions.add(new_revision)
                self._bump_seen(note_key, new_revision)
            rec.live_revision = None
            rec.terminal_status = st or "failed"
            rec.review_reason = review_reason
            if st == "timeout":
                errors.append(f"forget_poll_timeout:{note_key}")
            return errors

        # Synchronous partial forget (no inbox_id returned): never fabricate completion from a pending r1.
        if prev_live is None:
            errors.append(f"partial_forget_no_inbox_proof_from_pending:{note_key}")
            if isinstance(new_revision, int):
                rec.uncommitted_revisions.add(new_revision)
                self._bump_seen(note_key, new_revision)
            return errors
        if isinstance(new_revision, int) and new_revision > prev_live:
            rec.dead_revisions.add(prev_live)
            rec.live_revision = new_revision
            self._bump_seen(note_key, new_revision)
        if note_key in self.note_live_text:
            self.note_live_text[note_key] = self.note_live_text[note_key].replace(span, "", 1)
        return errors


class LivenessEvalRunner(ReleaseEvalRunner):
    """Subclass of ReleaseEvalRunner with revision-aware partial-forget proof and revision-keyed pending-side-effect audit."""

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
        validate_liveness_dataset(dataset)
        compat = dict(dataset)
        compat["protocol_version"] = "m8_phase_b_release_v1"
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
        self.ledger: LivenessLedger = LivenessLedger()
        self.liveness_quote_checks: dict[str, int] = {"checked": 0, "literal_match": 0, "normalized_match": 0, "mismatch": 0}

    def _do_post(self, step: dict[str, Any], *, wait: bool) -> None:
        super()._do_post(step, wait=wait)
        self.ledger.note_live_text[step["note_key"]] = step["content"]

    def _do_put(self, step: dict[str, Any]) -> None:
        super()._do_put(step)
        tk = step["target_note_key"]
        rec = self.ledger.by_key.get(tk)
        if rec and rec.terminal_status == "completed":
            self.ledger.note_live_text[tk] = step["new_content"]

    def _do_forget(self, step: dict[str, Any]) -> None:
        tk, sk, span = step["target_note_key"], step["space_key"], step.get("span_to_forget", "")
        rec = self.ledger.by_key.get(tk)
        if not rec:
            self.state["forget_contract_errors"].append(f"forget_missing_note:{tk}")
            return
        resp = self.client.request(
            "POST",
            f"/api/notes/{rec.note_id}/forget",
            json_body={"space_id": self._sid(sk), "span_to_forget": span},
        )
        if resp.status_code != 200:
            self.state["forget_contract_errors"].append(f"forget_expected_200_got_{resp.status_code}:{tk}")
            return
        body = resp.body if isinstance(resp.body, dict) else {}
        new_rev = body.get("revision")
        iid = str(body.get("inbox_id") or "")
        poll: dict[str, Any] | None = None
        if iid:
            poll = self._poll_write(iid, sk)
            if isinstance(poll, dict):
                if "review_reason" in poll:
                    self.state["review_reason_status"] = "available"
                if poll.get("revision") is not None:
                    new_rev = poll.get("revision")
        if span == "":
            self.ledger.record_forget(tk, "", new_rev)
            self.ledger.note_live_text[tk] = ""
            return
        if not iid and new_rev is None:
            ov = self.client.request("GET", "/api/overview", params={"space_id": self._sid(sk)})
            notes, _ = _extract_overview(ov.body)
            for n in notes:
                if str(n.get("note_id") or n.get("id") or "") == rec.note_id:
                    new_rev = n.get("revision")
                    break
        term_st = str(poll.get("status") or "").lower() if isinstance(poll, dict) else None
        rev_reason = poll.get("review_reason") if isinstance(poll, dict) else None
        errs = self.ledger.record_partial_forget_outcome(
            tk,
            span,
            new_revision=new_rev if isinstance(new_rev, int) else None,
            inbox_id=iid,
            terminal_status=term_st,
            review_reason=rev_reason,
        )
        self.state["forget_contract_errors"].extend(errs)

    def _audit_pending_review_no_mutation(
        self, reads: dict[str, Any], profiles_by_pair: dict[tuple[str, str], dict[str, Any] | None]
    ) -> None:
        """Revision-keyed pending side-effect audit: flags ANY live card referencing an uncommitted revision (r1 or still-pending r2),
        while permitting legitimately completed r2 after partial redaction."""
        active_cards_by_space: dict[str, list[dict[str, Any]]] = {}
        for sk in self.dataset["spaces"]:
            cards = list(reads["overviews"][sk][1]) + list(reads["tasks"][sk])
            for (psk, _), pb in profiles_by_pair.items():
                if psk == sk and isinstance(pb, dict):
                    cards.extend(pb.get("items") or [])
            active_cards_by_space[sk] = cards

        for rec in self.ledger.by_key.values():
            if not rec.uncommitted_revisions and rec.terminal_status != "pending_review":
                continue
            hit_cards: list[str] = []
            for c in active_cards_by_space.get(rec.space_key, []):
                evs = [e for e in (c.get("evidences") or []) if str(e.get("note_id")) == rec.note_id]
                if not evs:
                    continue
                for e in evs:
                    ev_rev = e.get("note_revision")
                    if ev_rev is None or ev_rev in rec.uncommitted_revisions or (rec.terminal_status == "pending_review" and rec.live_revision is None):
                        hit_cards.append(str(c.get("memory_id", "?")))
                        break
            if hit_cards:
                self.state["pending_review_side_effects"].append(
                    f"pending_review_leaked_live_card:{rec.note_key}:cards={len(hit_cards)}"
                )

        # Literal contiguous quote diagnostic over live card evidences (non-hard transparency metric)
        for sk, cards in active_cards_by_space.items():
            for c in cards:
                for e in c.get("evidences") or []:
                    q = e.get("quote")
                    nid = str(e.get("note_id") or "")
                    rec = self.ledger.by_id.get(nid)
                    if not (isinstance(q, str) and q.strip() and rec and rec.live_revision is not None):
                        continue
                    live_txt = self.ledger.note_live_text.get(rec.note_key, "")
                    self.liveness_quote_checks["checked"] += 1
                    if q in live_txt:
                        self.liveness_quote_checks["literal_match"] += 1
                    elif normalize_text(q) in normalize_text(live_txt):
                        self.liveness_quote_checks["normalized_match"] += 1
                    else:
                        self.liveness_quote_checks["mismatch"] += 1

        has_wrong_mut = bool(self.state["locked_card_violations"] or self.state["damaging_false_closes"])
        recovered_keys = {x["note_key"] for x in self.ledger.superseded_pending_recoveries}
        for nk in self.mixed_blocked_keys:
            rec = self.ledger.by_key.get(nk)
            if rec is None:
                continue
            leaked = any(f":{nk}:" in v for v in self.state["pending_review_side_effects"])
            if nk in recovered_keys and rec.terminal_status == "completed":
                behavior = "dirty_redacted_recovery" if (leaked or has_wrong_mut) else "pending_r1_superseded_by_redacted_r2_clean"
            elif rec.terminal_status == "pending_review":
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
        report["summary"]["liveness_diagnostics"] = {
            "superseded_pending_recoveries": list(self.ledger.superseded_pending_recoveries),
            "literal_quote_checks": dict(self.liveness_quote_checks),
        }
        return report


def render_liveness_markdown(report: dict[str, Any]) -> str:
    return render_longitudinal_markdown(report).replace("# Phase B Longitudinal Report", "# Phase B Liveness Report", 1)


def _default_prefix(variant: str) -> str:
    return f"m8lv-{variant}-{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(2)}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="M8 Phase B Liveness black-box runner")
    p.add_argument("--variant", choices=SUPPORTED_VARIANTS, default="candidate")
    p.add_argument("--base-url", help="Loopback HTTP URL (e.g. http://127.0.0.1:18692)")
    p.add_argument("--space-prefix", help="Unique fresh space prefix")
    p.add_argument("--dataset", help="Optional frozen JSON dataset path")
    p.add_argument("--poll-timeout", type=float, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    p.add_argument("--poll-interval", type=float, default=1.5)
    p.add_argument("--verify-freeze", help="Path to m8_liveness_freeze_manifest.json")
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
    validate_liveness_dataset(dataset)
    report = LivenessEvalRunner(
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
        Path(args.markdown).write_text(render_liveness_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(json.dumps({"variant": report["variant"], "space_prefix": prefix, "verdict": s["verdict"], "hard_failed": s["hard_failed"], "soft_failed": s["soft_failed"], "unavailable_gates": s["unavailable_gates"], "outcome_counts": s["outcome_counts"], "longitudinal_diagnostics": s.get("longitudinal_diagnostics", {}).get("holds_summary"), "liveness_diagnostics": s.get("liveness_diagnostics")}, ensure_ascii=False))
    return 0 if s["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
