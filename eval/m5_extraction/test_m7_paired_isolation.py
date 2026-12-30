"""Offline verification tests for sealed M7 holdout integrity and OLD vs NEW dual process isolation."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from core.sensitive import contains_sensitive_data
from eval.m5_extraction.run_m7_paired import (
    DEFAULT_OLD_MODULE,
    EXPECTED_FROZEN_M6_HASHES,
    EXPECTED_OLD_MODULE_SHA256,
)

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent


def test_frozen_m6_scorer_and_runner_unchanged() -> None:
    for rel, want in EXPECTED_FROZEN_M6_HASHES.items():
        got = sha256((ROOT / rel).read_bytes()).hexdigest()
        assert got == want, f"M6 frozen file changed: {rel}"


def test_frozen_old_dual_module_matches_m6_sha256() -> None:
    assert DEFAULT_OLD_MODULE.exists(), "Frozen OLD dual module missing"
    got = sha256(DEFAULT_OLD_MODULE.read_bytes()).hexdigest()
    assert got == EXPECTED_OLD_MODULE_SHA256


def test_m7_holdout_disjoint_balanced_non_sensitive() -> None:
    m5 = json.loads((EVAL_DIR / "dataset_m5_zh.json").read_text(encoding="utf-8"))
    m6 = json.loads((EVAL_DIR / "dataset_m6_holdout_zh.json").read_text(encoding="utf-8"))
    m7 = json.loads((EVAL_DIR / "dataset_m7_holdout_zh.json").read_text(encoding="utf-8"))

    prior_texts = {c["text"] for c in m5["cases"]} | {c["text"] for c in m6["cases"]}
    cases = m7["cases"]
    assert len(cases) == 16

    ids = [c["case_id"] for c in cases]
    assert len(ids) == len(set(ids)) == 16
    assert all(cid.startswith("m7_h") and len(cid) == 6 for cid in ids)

    mixed_count = 0
    suites = set()
    for c in cases:
        t = c["text"]
        assert t not in prior_texts
        assert not contains_sensitive_data(t)
        suites.add(c["suite"])
        if c["expected_t2_status"] == "mixed":
            mixed_count += 1
        for g in c.get("expected_independent") or []:
            for kw in g.get("evidence_keywords") or []:
                assert kw in t
        for gd in c.get("expected_deferred") or []:
            for kw in gd.get("fragment_keywords") or []:
                assert kw in t

    assert mixed_count >= 4
    assert suites == {
        "mixed_dependency",
        "event_vs_closing",
        "time",
        "conditional_preferences",
        "coexisting_state_event",
        "unrelated_empty",
    }


def test_paired_runner_isolates_old_and_new_dual_in_separate_processes(tmp_path: Path) -> None:
    out_json = tmp_path / "m7_offline_paired.json"
    cmd = [
        sys.executable,
        str(EVAL_DIR / "run_m7_paired.py"),
        "--arm",
        "paired",
        "--dataset",
        str(EVAL_DIR / "dataset_m7_holdout_zh.json"),
        "--offline-fake-llm",
        "--output",
        str(out_json),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr

    paired = json.loads(out_json.read_text(encoding="utf-8"))
    old_arm = paired["arms"]["old_dual"]
    new_arm = paired["arms"]["new_dual"]

    assert Path(old_arm["dual_module_path"]).resolve() == DEFAULT_OLD_MODULE.resolve()
    assert old_arm["dual_module_sha256"] == EXPECTED_OLD_MODULE_SHA256
    assert Path(new_arm["dual_module_path"]).resolve() == (ROOT / "memory/dual_extraction.py").resolve()
    assert paired["case_count"] == 16
    assert old_arm["primary_summary"]["total_tokens"] > 0
    assert new_arm["primary_summary"]["total_tokens"] > 0
