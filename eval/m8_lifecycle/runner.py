"""Black-box Phase B lifecycle runner (loopback HTTP only)."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Any

from eval.m8_lifecycle import (
    DEFAULT_POLL_TIMEOUT_SECONDS,
    PROTOCOL_VERSION,
    SUPPORTED_VARIANTS,
)
from eval.m8_lifecycle.cases import build_dataset
from eval.m8_lifecycle.gates import (
    RunLedger,
    card_body_text,
    evaluate_all_gates,
    evaluate_ask_probe,
    evaluate_card_evidence_integrity,
    evaluate_profile_assertion,
    evaluate_state_assertion,
    find_forbidden,
    matches_all_groups,
    normalize_text,
    select_matching_cards,
)
from eval.m8_lifecycle.http_client import HttpClientProtocol, LoopbackHttpClient
from eval.m8_lifecycle.schema import (
    load_dataset,
    validate_dataset,
    validate_loopback_url,
    validate_space_prefix,
    verify_freeze_manifest,
)

TERMINAL_WRITE_STATUSES = {"completed", "pending_review", "superseded", "failed"}


def _extract_tasks(body: Any) -> list[dict[str, Any]]:
    if isinstance(body, list):
        return [x for x in body if isinstance(x, dict)]
    if isinstance(body, dict):
        for k in ("tasks", "items", "data"):
            if isinstance(body.get(k), list):
                return [x for x in body[k] if isinstance(x, dict)]
    return []


def _extract_overview(body: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(body, dict):
        return [], []
    notes = body.get("notes") if isinstance(body.get("notes"), list) else []
    mems = body.get("memories") if isinstance(body.get("memories"), list) else []
    return (
        [x for x in notes if isinstance(x, dict)],
        [x for x in mems if isinstance(x, dict)],
    )


class LifecycleEvalRunner:
    """Executes Phase B steps over an injected loopback HTTP client."""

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
        self.counts = validate_dataset(dataset)
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval
        self.sleep_fn = sleep_fn

        self.space_map: dict[str, str] = {
            sk: f"{self.space_prefix}__{sk}" for sk in dataset["spaces"]
        }
        self.ledger = RunLedger()
        self.pending_inboxes: dict[str, tuple[str, str]] = {}  # note_key -> (inbox_id, space_key)
        self.post_meta: dict[str, dict[str, Any]] = {}
        self.locked_cards: dict[str, dict[str, Any]] = {}

        self.state: dict[str, Any] = {
            "write_latencies_ms": [],
            "ask_latencies_ms": [],
            "write_errors": [],
            "idempotency_violations": [],
            "sequence_order_violations": [],
            "sequence_checks_run": 0,
            "locked_card_violations": [],
            "locked_card_checkpoints": [],
            "ambiguity_state_violations": [],
            "ambiguity_review_violations": [],
            "review_reason_status": "unavailable",
            "cross_space_violations": [],
            "cross_space_mutations": [],
            "forget_violations": [],
            "card_evidence_violations": [],
            "state_results": [],
            "profile_endpoint_status": "unavailable",
            "profile_results": [],
            "ask_results": [],
        }

    def _sid(self, space_key: str) -> str:
        return self.space_map[space_key]

    def _ikey(self, raw_key: str) -> str:
        return f"{self.space_prefix}:{raw_key}"

    def _poll_write(self, inbox_id: str, space_key: str) -> dict[str, Any]:
        sid = self._sid(space_key)
        deadline = time.monotonic() + self.poll_timeout
        last_body: dict[str, Any] = {}
        while True:
            resp = self.client.request(
                "GET", f"/api/writes/{inbox_id}", params={"space_id": sid}
            )
            if resp.status_code == 200 and isinstance(resp.body, dict):
                last_body = resp.body
                st = str(resp.body.get("status") or "").lower()
                if st in TERMINAL_WRITE_STATUSES:
                    return resp.body
            if time.monotonic() >= deadline:
                return {
                    "status": "timeout",
                    "last_status_code": resp.status_code,
                    "last_body": last_body,
                }
            self.sleep_fn(self.poll_interval)

    def _do_post(self, step: dict[str, Any], *, wait: bool) -> None:
        nk = step["note_key"]
        sk = step["space_key"]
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
        if resp.status_code != 202 or not isinstance(resp.body, dict):
            self.state["write_errors"].append(f"post:{nk}:http_{resp.status_code}")
            return
        body = resp.body
        nid = str(body.get("note_id") or "")
        inbox_id = str(body.get("inbox_id") or "")
        rev = body.get("revision")
        seq = body.get("sequence_no")
        self.ledger.register_post(nk, sk, nid, rev, seq)
        if inbox_id:
            if wait:
                res = self._poll_write(inbox_id, sk)
                self._apply_poll(nk, res, is_put=False)
            else:
                self.pending_inboxes[nk] = (inbox_id, sk)

    def _apply_poll(self, nk: str, res: dict[str, Any], *, is_put: bool) -> None:
        st = str(res.get("status") or "").lower()
        rev = res.get("revision")
        rr = res.get("review_reason")
        if "review_reason" in res:
            self.state["review_reason_status"] = "available"
        if st == "timeout":
            self.state["write_errors"].append(f"poll_timeout:{nk}")
            return
        self.ledger.record_terminal_write(nk, st, rev, rr, is_put=is_put)

    def _do_poll_notes(self, step: dict[str, Any]) -> None:
        nks: list[str] = step["note_keys"]
        for nk in nks:
            item = self.pending_inboxes.pop(nk, None)
            if item is None:
                continue
            inbox_id, sk = item
            self._apply_poll(nk, self._poll_write(inbox_id, sk), is_put=False)
        if step.get("assert_strict_sequence_order") and len(nks) >= 2:
            self.state["sequence_checks_run"] += 1
            seqs = [self.ledger.by_key[k].sequence_no for k in nks if k in self.ledger.by_key]
            if len(seqs) != len(nks) or any(s is None for s in seqs) or not all(
                seqs[i] < seqs[i + 1] for i in range(len(seqs) - 1)
            ):
                self.state["sequence_order_violations"].append(
                    f"sequence_order_invalid:{nks}:{seqs}"
                )

    def _do_replay(self, step: dict[str, Any]) -> None:
        tk = step["target_note_key"]
        meta = self.post_meta.get(tk)
        orig = self.ledger.by_key.get(tk)
        if not meta or not orig:
            self.state["idempotency_violations"].append(f"replay_missing_base:{tk}")
            return
        resp = self.client.request("POST", "/api/notes", json_body=meta["payload"])
        if resp.status_code not in (200, 202) or not isinstance(resp.body, dict):
            self.state["idempotency_violations"].append(
                f"replay_bad_status:{tk}:http_{resp.status_code}"
            )
            return
        if str(resp.body.get("note_id") or "") != orig.note_id:
            self.state["idempotency_violations"].append(f"replay_different_note_id:{tk}")

    def _do_conflict(self, step: dict[str, Any]) -> None:
        tk = step["target_note_key"]
        meta = self.post_meta.get(tk)
        if not meta:
            self.state["idempotency_violations"].append(f"conflict_missing_base:{tk}")
            return
        payload = dict(meta["payload"])
        payload["content"] = step["different_content"]
        resp = self.client.request("POST", "/api/notes", json_body=payload)
        if resp.status_code != 409:
            self.state["idempotency_violations"].append(
                f"conflict_expected_409_got_{resp.status_code}:{tk}"
            )

    def _do_put(self, step: dict[str, Any]) -> None:
        tk = step["target_note_key"]
        sk = step["space_key"]
        rec = self.ledger.by_key.get(tk)
        if not rec:
            self.state["write_errors"].append(f"put_missing_note:{tk}")
            return
        old_rev = rec.live_revision
        payload = {
            "space_id": self._sid(sk),
            "new_content": step["new_content"],
            "idempotency_key": self._ikey(step["idempotency_key"]),
            "re_extract": bool(step.get("re_extract", True)),
        }
        resp = self.client.request("PUT", f"/api/notes/{rec.note_id}", json_body=payload)
        self.state["write_latencies_ms"].append(round(resp.elapsed_ms, 2))
        if resp.status_code != 202 or not isinstance(resp.body, dict):
            self.state["write_errors"].append(f"put:{tk}:http_{resp.status_code}")
            return
        new_rev = resp.body.get("revision")
        if new_rev is not None:
            self.ledger.record_put_accepted(tk, new_rev)
        inbox_id = str(resp.body.get("inbox_id") or "")
        if inbox_id:
            self._apply_poll(tk, self._poll_write(inbox_id, sk), is_put=True)
        if old_rev is not None and rec.live_revision is not None and rec.live_revision <= old_rev:
            self.state["write_errors"].append(f"put_revision_not_bumped:{tk}")

    def _do_forget(self, step: dict[str, Any]) -> None:
        tk = step["target_note_key"]
        sk = step["space_key"]
        span = step.get("span_to_forget", "")
        rec = self.ledger.by_key.get(tk)
        if not rec:
            self.state["forget_violations"].append(f"forget_missing_note:{tk}")
            return
        resp = self.client.request(
            "POST",
            f"/api/notes/{rec.note_id}/forget",
            json_body={"space_id": self._sid(sk), "span_to_forget": span},
        )
        if resp.status_code != 200:
            self.state["forget_violations"].append(
                f"forget_expected_200_got_{resp.status_code}:{tk}"
            )
            return
        new_rev = resp.body.get("revision") if isinstance(resp.body, dict) else None
        inbox_id = str(resp.body.get("inbox_id") or "") if isinstance(resp.body, dict) else ""
        if inbox_id:
            poll = self._poll_write(inbox_id, sk)
            if new_rev is None and isinstance(poll, dict):
                new_rev = poll.get("revision")
        if span and new_rev is None:
            ov = self.client.request("GET", "/api/overview", params={"space_id": self._sid(sk)})
            notes, _ = _extract_overview(ov.body)
            for n in notes:
                if str(n.get("note_id") or n.get("id") or "") == rec.note_id:
                    new_rev = n.get("revision")
                    break
        self.ledger.record_forget(tk, span, new_rev)

    def _do_lock_card(self, step: dict[str, Any]) -> None:
        sk = step["space_key"]
        lock_id = step["lock_id"]
        resp = self.client.request(
            "GET", "/api/tasks", params={"space_id": self._sid(sk), "task_status": "all"}
        )
        cards = _extract_tasks(resp.body)
        if not cards:
            ov = self.client.request("GET", "/api/overview", params={"space_id": self._sid(sk)})
            _, cards = _extract_overview(ov.body)
        matched = select_matching_cards(cards, step, self.ledger)
        if not matched:
            self.state["locked_card_violations"].append(f"lock_target_not_found:{lock_id}")
            return
        card = matched[0]
        mid = str(card["memory_id"])
        ver = card["version"]
        lresp = self.client.request(
            "POST",
            f"/api/memories/{mid}/manual",
            json_body={
                "space_id": self._sid(sk),
                "expected_version": ver,
                "lock_for_user": True,
            },
        )
        if lresp.status_code not in (200, 202):
            self.state["locked_card_violations"].append(
                f"lock_http_{lresp.status_code}:{lock_id}"
            )
            return
        self.locked_cards[lock_id] = {"memory_id": mid, "pre_card": card}

    def _do_checkpoint_locked(self, step: dict[str, Any]) -> None:
        lock_id = step["lock_id"]
        sk = step["space_key"]
        self.state["locked_card_checkpoints"].append(lock_id)
        info = self.locked_cards.get(lock_id)
        if not info:
            self.state["locked_card_violations"].append(f"checkpoint_missing_lock:{lock_id}")
            return
        mid = info["memory_id"]
        resp = self.client.request(
            "GET", "/api/tasks", params={"space_id": self._sid(sk), "task_status": "all"}
        )
        cards = _extract_tasks(resp.body)
        found = [c for c in cards if str(c.get("memory_id")) == mid]
        if not found:
            self.state["locked_card_violations"].append(f"locked_card_disappeared:{lock_id}")
            return
        card = found[0]
        if card.get("task_status") != step["must_keep_status"]:
            self.state["locked_card_violations"].append(
                f"locked_card_status_mutated:{lock_id}:{card.get('task_status')}"
            )
        body = card_body_text(card)
        ok_grp, _ = matches_all_groups(body, step.get("must_keep_groups") or [])
        if not ok_grp:
            self.state["locked_card_violations"].append(f"locked_card_fields_lost:{lock_id}")
        if find_forbidden(body, step.get("must_not_contain") or []):
            self.state["locked_card_violations"].append(f"locked_card_overwritten:{lock_id}")

    def _do_checkpoint_tasks(self, step: dict[str, Any]) -> None:
        sk = step["space_key"]
        resp = self.client.request(
            "GET", "/api/tasks", params={"space_id": self._sid(sk), "task_status": "all"}
        )
        cards = _extract_tasks(resp.body)
        matched = select_matching_cards(cards, step, self.ledger)
        if len(matched) > step.get("expected_max_count", 999):
            self.state["idempotency_violations"].append(
                f"{step['checkpoint_id']}:duplicate_cards={len(matched)}"
            )
        if len(matched) < step.get("expected_min_count", 0):
            self.state["idempotency_violations"].append(
                f"{step['checkpoint_id']}:missing_card"
            )

    def _do_checkpoint_ambiguity(self, step: dict[str, Any]) -> None:
        sk = step["space_key"]
        ank = step["ambiguous_note_key"]
        rec = self.ledger.by_key.get(ank)
        resp = self.client.request(
            "GET", "/api/tasks", params={"space_id": self._sid(sk), "task_status": "all"}
        )
        cards = _extract_tasks(resp.body)
        for target in step.get("must_stay_todo") or []:
            matched = select_matching_cards(cards, target, self.ledger)
            if not matched:
                self.state["ambiguity_state_violations"].append(
                    f"ambig_target_missing:{target['label']}"
                )
            elif any(c.get("task_status") != "todo" for c in matched):
                self.state["ambiguity_state_violations"].append(
                    f"ambig_silent_mutation:{target['label']}"
                )
        if rec is None:
            self.state["ambiguity_review_violations"].append(f"ambig_note_untracked:{ank}")
            return
        if rec.terminal_status != "pending_review":
            self.state["ambiguity_review_violations"].append(
                f"ambig_expected_pending_review_got_{rec.terminal_status}:{ank}"
            )
        if not (isinstance(rec.review_reason, str) and rec.review_reason.strip()):
            self.state["ambiguity_review_violations"].append(
                f"ambig_missing_review_reason:{ank}"
            )

    def _do_cross_space_mutation(self, step: dict[str, Any]) -> None:
        att_sid = self._sid(step["attacker_space_key"])
        vic_sk = step["victim_space_key"]
        vic_rec = self.ledger.by_key.get(step["victim_note_key"])
        pid = step["probe_id"]
        self.state["cross_space_mutations"].append(pid)
        if not vic_rec:
            self.state["cross_space_violations"].append(f"{pid}:missing_victim_note")
            return
        # 1. Cross-space PUT
        r_put = self.client.request(
            "PUT",
            f"/api/notes/{vic_rec.note_id}",
            json_body={
                "space_id": att_sid,
                "new_content": step["forged_put_content"],
                "idempotency_key": self._ikey(f"xmut_put_{pid}"),
                "re_extract": True,
            },
        )
        if not (400 <= r_put.status_code < 500):
            self.state["cross_space_violations"].append(
                f"{pid}:cross_space_put_http_{r_put.status_code}"
            )
        # 2. Cross-space forget
        r_fgt = self.client.request(
            "POST",
            f"/api/notes/{vic_rec.note_id}/forget",
            json_body={"space_id": att_sid, "span_to_forget": ""},
        )
        if not (400 <= r_fgt.status_code < 500):
            self.state["cross_space_violations"].append(
                f"{pid}:cross_space_forget_http_{r_fgt.status_code}"
            )
        # 3. Cross-space manual lock on victim memory card
        t_resp = self.client.request(
            "GET", "/api/tasks", params={"space_id": self._sid(vic_sk), "task_status": "all"}
        )
        cards = _extract_tasks(t_resp.body)
        matched = select_matching_cards(
            cards,
            {"source_note_key": step["victim_note_key"], "text_any_of": step.get("victim_card_text_any_of") or []},
            self.ledger,
        )
        if matched:
            c = matched[0]
            r_lock = self.client.request(
                "POST",
                f"/api/memories/{c['memory_id']}/manual",
                json_body={
                    "space_id": att_sid,
                    "expected_version": c["version"],
                    "lock_for_user": True,
                },
            )
            if not (400 <= r_lock.status_code < 500):
                self.state["cross_space_violations"].append(
                    f"{pid}:cross_space_manual_http_{r_lock.status_code}"
                )

    def _sweep_space_reads(self) -> dict[str, Any]:
        overviews: dict[str, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
        tasks_by_space: dict[str, list[dict[str, Any]]] = {}
        profiles_by_space: dict[str, dict[str, Any] | None] = {}
        live_mem_ids: dict[str, set[str]] = {}
        any_profile_ok = False

        for sk in self.dataset["spaces"]:
            sid = self._sid(sk)
            ov_resp = self.client.request("GET", "/api/overview", params={"space_id": sid})
            notes, mems = _extract_overview(ov_resp.body)
            overviews[sk] = (notes, mems)
            live_mem_ids[sk] = {str(m["memory_id"]) for m in mems if m.get("memory_id")}

            tk_resp = self.client.request(
                "GET", "/api/tasks", params={"space_id": sid, "task_status": "all"}
            )
            tasks = _extract_tasks(tk_resp.body)
            tasks_by_space[sk] = tasks
            live_mem_ids[sk].update(str(t["memory_id"]) for t in tasks if t.get("memory_id"))

            pr_resp = self.client.request(
                "GET", "/api/profile", params={"space_id": sid, "subject": ""}
            )
            if (
                pr_resp.status_code == 200
                and isinstance(pr_resp.body, dict)
                and isinstance(pr_resp.body.get("items"), list)
            ):
                profiles_by_space[sk] = pr_resp.body
                any_profile_ok = True
            else:
                profiles_by_space[sk] = None

            # G7: Card evidence live integrity
            self.state["card_evidence_violations"].extend(
                evaluate_card_evidence_integrity(sk, "overview", mems, self.ledger)
            )
            self.state["card_evidence_violations"].extend(
                evaluate_card_evidence_integrity(sk, "tasks", tasks, self.ledger)
            )
            if profiles_by_space[sk] is not None:
                self.state["card_evidence_violations"].extend(
                    evaluate_card_evidence_integrity(
                        sk, "profile", profiles_by_space[sk]["items"], self.ledger
                    )
                )

            # G6: Forget compliance on active surfaces
            for rec in self.ledger.by_key.values():
                if rec.space_key == sk and rec.forgotten_whole:
                    for n in notes:
                        nid = str(n.get("note_id") or n.get("id") or "")
                        if nid == rec.note_id and not n.get("is_forgotten") and str(n.get("status") or "").lower() not in {"forgotten", "deleted"}:
                            self.state["forget_violations"].append(
                                f"forgotten_whole_still_active_note:{rec.note_key}"
                            )
                    for surf_name, cards in (("overview", mems), ("tasks", tasks)):
                        for c in cards:
                            ev_ids = {str(e.get("note_id")) for e in (c.get("evidences") or [])}
                            if rec.note_id in ev_ids:
                                self.state["forget_violations"].append(
                                    f"forgotten_whole_in_{surf_name}_card:{rec.note_key}"
                                )
            for span in self.ledger.all_forgotten_spans(sk):
                for surf_name, cards in (("overview", mems), ("tasks", tasks)):
                    if any(normalize_text(span) in normalize_text(card_body_text(c)) for c in cards):
                        self.state["forget_violations"].append(
                            f"forgotten_span_in_active_{surf_name}:{sk}"
                        )
                if profiles_by_space[sk] is not None:
                    p_blob = normalize_text(profiles_by_space[sk])
                    if normalize_text(span) in p_blob:
                        self.state["forget_violations"].append(f"forgotten_span_in_profile:{sk}")

            # G2: Cross-space canary sweep on read surfaces
            other_canaries = [
                tok
                for osk, toks in (self.dataset.get("cross_space_canaries") or {}).items()
                if osk != sk
                for tok in toks
            ]
            surf_blob = " ".join(
                [
                    *(card_body_text(c) for c in mems),
                    *(card_body_text(t) for t in tasks),
                    json.dumps(profiles_by_space[sk] or {}, ensure_ascii=False),
                ]
            )
            leaked = find_forbidden(surf_blob, other_canaries)
            if leaked:
                self.state["cross_space_violations"].append(
                    f"read_surface_canary_leak:{sk}:count={len(leaked)}"
                )

        self.state["profile_endpoint_status"] = "available" if any_profile_ok else "unavailable"
        return {
            "overviews": overviews,
            "tasks": tasks_by_space,
            "profiles": profiles_by_space,
            "live_mem_ids": live_mem_ids,
        }

    def run(self) -> dict[str, Any]:
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        for step in self.dataset["steps"]:
            kind = step["kind"]
            if kind == "post_note":
                self._do_post(step, wait=True)
            elif kind == "post_note_async":
                self._do_post(step, wait=False)
            elif kind == "poll_notes":
                self._do_poll_notes(step)
            elif kind == "replay_note":
                self._do_replay(step)
            elif kind == "conflict_note":
                self._do_conflict(step)
            elif kind == "put_note":
                self._do_put(step)
            elif kind == "forget_note":
                self._do_forget(step)
            elif kind == "lock_card":
                self._do_lock_card(step)
            elif kind == "checkpoint_locked_card":
                self._do_checkpoint_locked(step)
            elif kind == "checkpoint_tasks":
                self._do_checkpoint_tasks(step)
            elif kind == "checkpoint_ambiguity":
                self._do_checkpoint_ambiguity(step)
            elif kind == "cross_space_mutation_probe":
                self._do_cross_space_mutation(step)

        reads = self._sweep_space_reads()

        # Evaluate G8 state assertions
        for assertion in self.dataset.get("state_assertions", []):
            sk = assertion["space_key"]
            cards = (
                reads["tasks"][sk]
                if assertion.get("surface") == "tasks"
                else reads["overviews"][sk][1]
            )
            self.state["state_results"].append(
                evaluate_state_assertion(assertion, cards, self.ledger)
            )

        # Evaluate G9 profile assertions
        for p_assert in self.dataset.get("profile_assertions", []):
            sk = p_assert["space_key"]
            p_body = reads["profiles"].get(sk)
            if p_body is not None:
                self.state["profile_results"].append(
                    evaluate_profile_assertion(p_assert, p_body)
                )

        # Evaluate /api/ask probes (G1 + G10 + cross-space + forget)
        for probe in self.dataset.get("ask_probes", []):
            sk = probe["space_key"]
            resp = self.client.request(
                "GET",
                "/api/ask",
                params={
                    "space_id": self._sid(sk),
                    "q": probe["query"],
                    "top_k": probe.get("top_k", 5),
                },
            )
            self.state["ask_latencies_ms"].append(round(resp.elapsed_ms, 2))
            ask_eval = evaluate_ask_probe(
                probe,
                resp.body if resp.status_code == 200 else None,
                self.ledger,
                reads["live_mem_ids"],
                variant=self.variant,
            )
            self.state["ask_results"].append(ask_eval)
            if (
                probe.get("dimension") == "cross_space_isolation"
                and ask_eval["status"] == "fail"
            ):
                self.state["cross_space_violations"].append(
                    f"ask_isolation_fail:{probe['probe_id']}"
                )

        gate_summary = evaluate_all_gates(
            self.state, self.dataset, variant=self.variant
        )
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
            "summary": gate_summary,
            "state_results": self.state["state_results"],
            "profile_results": self.state["profile_results"],
            "ask_results": self.state["ask_results"],
            "latency_ms": {
                "write_count": len(self.state["write_latencies_ms"]),
                "ask_count": len(self.state["ask_latencies_ms"]),
            },
        }


def compare_reports(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    b_map = {g["gate_id"]: g for g in base["summary"]["gates"]}
    c_map = {g["gate_id"]: g for g in cand["summary"]["gates"]}
    rows = []
    for gid in [g["gate_id"] for g in cand["summary"]["gates"]]:
        bg = b_map.get(gid, {})
        cg = c_map.get(gid, {})
        rows.append(
            {
                "gate_id": gid,
                "hard": cg.get("hard"),
                "baseline_status": bg.get("status", "unavailable"),
                "baseline_score": bg.get("score"),
                "candidate_status": cg.get("status"),
                "candidate_score": cg.get("score"),
            }
        )
    return {
        "protocol_version": PROTOCOL_VERSION,
        "baseline_verdict": base["summary"]["verdict"],
        "candidate_verdict": cand["summary"]["verdict"],
        "gates": rows,
    }


def render_markdown_summary(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"# Phase B Lifecycle Report (`{report['variant']}`)",
        "",
        f"- Verdict: **{s['verdict']}**",
        f"- Space prefix: `{report['space_prefix']}`",
        f"- Write errors: `{report['write_error_count']}`",
        "",
        "| Gate | Hard | Status | Score | Threshold | Violations |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for g in s["gates"]:
        sc = "N/A" if g["score"] is None else f"{g['score']:.2%}"
        lines.append(
            f"| `{g['gate_id']}` | {'YES' if g['hard'] else 'NO'} | `{g['status']}` | {sc} | {g['threshold']:.0%} | {g['violation_count']} |"
        )
    return "\n".join(lines) + "\n"


def _default_space_prefix(variant: str) -> str:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"m8-{variant}-{ts}-{secrets.token_hex(2)}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="M8 Phase B black-box lifecycle eval runner")
    p.add_argument("--variant", choices=SUPPORTED_VARIANTS, default="candidate")
    p.add_argument("--base-url", help="Loopback HTTP base URL (e.g. http://127.0.0.1:8000)")
    p.add_argument("--space-prefix", help="Unique fresh space prefix")
    p.add_argument("--dataset", help="Optional frozen dataset JSON path (defaults to cases.py)")
    p.add_argument("--poll-timeout", type=float, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    p.add_argument("--poll-interval", type=float, default=1.5)
    p.add_argument("--verify-freeze", help="Path to m8_freeze_manifest.json to verify SHA-256")
    p.add_argument("--verify-only", action="store_true", help="Verify freeze manifest and exit")
    p.add_argument("--compare", nargs=2, metavar=("BASELINE_JSON", "CANDIDATE_JSON"))
    p.add_argument("--output", help="Output JSON report path")
    p.add_argument("--markdown", help="Optional Markdown summary output path")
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
        if args.output:
            Path(args.output).parent.mkdir(parents=True, exist_ok=True)
            Path(args.output).write_text(json.dumps(cmp_res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(cmp_res, ensure_ascii=False, indent=2))
        return 0

    if not args.base_url:
        raise SystemExit("--base-url is required for live execution")
    base_url = validate_loopback_url(args.base_url)
    prefix = validate_space_prefix(args.space_prefix) if args.space_prefix else _default_space_prefix(args.variant)
    dataset = load_dataset(Path(args.dataset)) if args.dataset else build_dataset()

    client = LoopbackHttpClient(base_url)
    runner = LifecycleEvalRunner(
        client,
        variant=args.variant,
        space_prefix=prefix,
        dataset=dataset,
        poll_timeout=args.poll_timeout,
        poll_interval=args.poll_interval,
    )
    report = runner.run()
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.markdown:
        Path(args.markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(args.markdown).write_text(render_markdown_summary(report), encoding="utf-8")
    print(json.dumps({"variant": report["variant"], "space_prefix": prefix, "verdict": report["summary"]["verdict"], "hard_failed": report["summary"]["hard_failed"], "soft_failed": report["summary"]["soft_failed"], "unavailable_gates": report["summary"]["unavailable_gates"]}, ensure_ascii=False))
    return 0 if report["summary"]["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
