"""Offline validators & real-constructor smoke tests for M8 Field holdout (zero HTTP/DB/models)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.m8_endurance.runner import EnduranceEvalRunner
from eval.m8_field import (
    MAX_QA_PROBES,
    MAX_WRITES_PER_VARIANT,
    MIN_QA_PROBES,
    MIN_WRITES_PER_VARIANT,
    PROTOCOL_VERSION,
)
from eval.m8_field.cases import build_dataset
from eval.m8_field.runner import FieldEvalRunner, validate_field_dataset
from eval.m8_lifecycle_final.grading import CREDENTIAL_WORDS_RE
from eval.m8_lifecycle_holdout.gates import normalize_text
from eval.m8_lifecycle_holdout.http_client import HttpResponse
from eval.m8_lifecycle_holdout.schema import verify_freeze_manifest
from eval.m8_liveness.runner import LivenessLedger


class _NoNetworkClient:
    def request(self, method: str, path: str, *, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> HttpResponse:
        raise AssertionError(f"Unexpected network call: {method} {path}")


def test_field_dataset_integrity_literal_spans_and_disjoint_from_all_9_prior() -> None:
    ds = build_dataset()
    counts = validate_field_dataset(ds)
    assert MIN_WRITES_PER_VARIANT <= counts["total_synthetic_writes"] <= MAX_WRITES_PER_VARIANT
    assert MIN_QA_PROBES <= counts["ask_probes"] <= MAX_QA_PROBES
    assert counts["spaces"] == 5
    assert counts["state_assertions"] >= 6
    assert counts["profile_assertions"] >= 4
    assert counts["forget_whole_ops"] >= 1
    assert counts["forget_substring_ops"] >= 2
    assert counts["put_edit_writes"] >= 3
    assert counts["lock_card_ops"] >= 1

    for s in ds["steps"]:
        for fld in ("content", "new_content", "different_content"):
            if s.get(fld):
                assert not CREDENTIAL_WORDS_RE.search(s[fld])

    canaries = ds["cross_space_canaries"]
    for s in ds["steps"]:
        txt = s.get("content") or s.get("new_content") or ""
        sk = s.get("space_key")
        if txt and sk:
            for osk, toks in canaries.items():
                if osk != sk:
                    for tok in toks:
                        assert tok not in txt, f"Canary collision {osk}->{sk}: {tok}"

    for p in ds["ask_probes"]:
        nq = normalize_text(p["query"])
        req_aliases = [normalize_text(a) for g in (p.get("answer_required_groups") or []) for a in g]
        for ct in p.get("contradiction_tokens") or []:
            nct = normalize_text(ct)
            assert nct not in nq, f"Contradiction inside query: {p['probe_id']} ({ct})"
            for ra in req_aliases:
                assert nct not in ra, f"Contradiction inside required alias: {p['probe_id']} ({ct})"
        for ft in p.get("answer_forbidden_tokens") or []:
            if p.get("probe_role") in ("forget_negative", "partial_forget_subquestion"):
                assert normalize_text(ft) not in nq, f"Forbidden token repeated in forget query: {p['probe_id']} ({ft})"

    repo_root = Path(__file__).resolve().parents[2]
    my_texts = {s.get("content", "") for s in ds["steps"] if s.get("content")}
    my_can = {t for ts in canaries.values() for t in ts}
    my_spaces = set(ds["spaces"])
    my_pids = {p["probe_id"] for p in ds["ask_probes"]}
    my_aids = {a["assertion_id"] for a in ds["state_assertions"]} | {a["assertion_id"] for a in ds["profile_assertions"]}
    my_idems = {s["idempotency_key"] for s in ds["steps"] if s.get("idempotency_key")}

    for prior_rel in (
        "eval/m8_lifecycle/dataset_m8_lifecycle_zh.json",
        "eval/m8_lifecycle_holdout/dataset_m8_holdout_zh.json",
        "eval/m8_lifecycle_final/dataset_m8_final_zh.json",
        "eval/m8_transition/dataset_m8_transition_zh.json",
        "eval/m8_resilience/dataset_m8_resilience_zh.json",
        "eval/m8_longitudinal/dataset_m8_longitudinal_zh.json",
        "eval/m8_release/dataset_m8_release_zh.json",
        "eval/m8_liveness/dataset_m8_liveness_zh.json",
        "eval/m8_endurance/dataset_m8_endurance_zh.json",
    ):
        p = repo_root / prior_rel
        assert p.exists(), f"Missing prior dataset {prior_rel}"
        prior = json.loads(p.read_text(encoding="utf-8"))
        p_texts = {s.get("content", "") for s in prior["steps"] if s.get("content")}
        p_can = {t for ts in prior.get("cross_space_canaries", {}).values() for t in ts}
        p_spaces = set(prior.get("spaces") or [])
        p_pids = {x["probe_id"] for x in prior.get("ask_probes") or []}
        p_aids = {x["assertion_id"] for x in prior.get("state_assertions") or []} | {x["assertion_id"] for x in prior.get("profile_assertions") or []}
        p_idems = {s["idempotency_key"] for s in prior.get("steps") or [] if s.get("idempotency_key")}
        assert my_texts.isdisjoint(p_texts), f"Text overlap with {prior_rel}"
        assert my_can.isdisjoint(p_can), f"Canary overlap with {prior_rel}"
        assert my_spaces.isdisjoint(p_spaces), f"Space overlap with {prior_rel}"
        assert my_pids.isdisjoint(p_pids), f"probe_id overlap with {prior_rel}"
        assert my_aids.isdisjoint(p_aids), f"assertion_id overlap with {prior_rel}"
        assert my_idems.isdisjoint(p_idems), f"idempotency_key overlap with {prior_rel}"

    exported = repo_root / "eval/m8_field/dataset_m8_field_zh.json"
    if exported.exists():
        assert json.loads(exported.read_text(encoding="utf-8")) == ds


def test_real_constructor_both_variants_no_network() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    ds_json = json.loads((repo_root / "eval/m8_field/dataset_m8_field_zh.json").read_text(encoding="utf-8"))
    for variant in ("baseline", "candidate"):
        for ds in (build_dataset(), ds_json):
            runner = FieldEvalRunner(
                _NoNetworkClient(),
                variant=variant,
                space_prefix=f"m8fd_ctor_{variant}",
                dataset=ds,
            )
            assert isinstance(runner, EnduranceEvalRunner)
            assert isinstance(runner.ledger, LivenessLedger)
            assert runner.dataset["protocol_version"] == PROTOCOL_VERSION
            assert runner.counts["total_synthetic_writes"] == 30
            assert runner.counts["ask_probes"] == 25
            assert "f09" in runner.mixed_blocked_keys
            assert "f10" in runner.mixed_blocked_keys


def test_field_freeze_manifest_if_present() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    m = repo_root / "docs/reports/m8-field/m8_field_freeze_manifest.json"
    if m.exists():
        res = verify_freeze_manifest(m, repo_root)
        assert res["ok"], f"Freeze mismatch: {res['mismatches']}"
