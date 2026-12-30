"""Offline dataset integrity, env-guard loopback enforcement, and mocked TestClient tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from eval.m8_system.dataset_builder import DEFAULT_OUTPUT, build_m8_dataset
from eval.m8_system.env_guard import EnvGuardError, apply_isolated_env, load_loopback_test_env
from eval.m8_system.fixtures_helpers import ev, mem, note, prof, q_ans, q_neg
from eval.m8_system.run_eval import execute_against_client, main as cli_main
from eval.m8_system.schema import load_dataset, validate_dataset
from eval.m8_system.scorer import score_run

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_frozen_dataset_matches_builder_and_is_unseen() -> None:
    assert DEFAULT_OUTPUT.exists()
    frozen = load_dataset(DEFAULT_OUTPUT)
    assert frozen == build_m8_dataset()
    report = validate_dataset(frozen, enforce_minimums=True)
    assert report["ok"], report["errors"]
    assert report["counts"]["spaces"] >= 2
    assert report["counts"]["questions_total"] >= 48
    assert report["counts"]["profile_checks"] >= 6

    # Check zero question/note exact overlap with existing repo eval JSON files
    m8_texts = {n["content"] for sp in frozen["spaces"] for n in sp["raw_notes"]} | {
        q["question"] for q in frozen["questions"]
    }
    for old_path in (
        REPO_ROOT / "eval/m5_extraction/dataset_m5_zh.json",
        REPO_ROOT / "eval/m5_extraction/dataset_m6_holdout_zh.json",
        REPO_ROOT / "eval/m5_extraction/dataset_m7_holdout_zh.json",
    ):
        if old_path.exists():
            raw = old_path.read_text(encoding="utf-8")
            for txt in m8_texts:
                assert txt not in raw


def test_env_guard_enforces_loopback_and_scrubs_secrets(tmp_path: Path) -> None:
    with pytest.raises(EnvGuardError):
        load_loopback_test_env(None)

    bad_pg = tmp_path / "bad_pg.env"
    bad_pg.write_text("TRACETODO_EVAL_PG_URL=postgresql+psycopg://u:supersecret@10.0.0.8:5432/db\n", encoding="utf-8")
    with pytest.raises(EnvGuardError) as ei:
        load_loopback_test_env(bad_pg)
    assert "supersecret" not in str(ei.value)
    assert "10.0.0.8" not in str(ei.value)

    bad_embed = tmp_path / "bad_embed.env"
    bad_embed.write_text(
        "DATABASE_URL=postgresql+psycopg://u:pw@127.0.0.1:5439/evaldb\n"
        "TRACETODO_EMBED_URL=http://192.168.1.9:8090\n",
        encoding="utf-8",
    )
    with pytest.raises(EnvGuardError):
        load_loopback_test_env(bad_embed)

    bad_dist = tmp_path / "bad_dist.env"
    bad_dist.write_text(
        "TRACETODO_EVAL_PG_URL=postgresql+psycopg://u:pw@localhost:5439/evaldb\nTRACETODO_DISTRIBUTED=1\n",
        encoding="utf-8",
    )
    with pytest.raises(EnvGuardError):
        load_loopback_test_env(bad_dist)

    good = tmp_path / "good.env"
    good.write_text(
        "TRACETODO_EVAL_PG_URL=postgresql+psycopg://u:topsecret_pw@127.0.0.1:5439/evaldb\n"
        "TRACETODO_EMBED_URL=http://localhost:8091\n"
        "OPENAI_API_KEY=sk-should-be-ignored-1234567890\n",
        encoding="utf-8",
    )
    cfg = load_loopback_test_env(good)
    summary_blob = json.dumps(cfg.safe_summary())
    assert "topsecret_pw" not in summary_blob
    assert "sk-should-be-ignored" not in summary_blob
    assert cfg.pg_port == 5439 and cfg.embed_port == 8091

    fake_env = {"OPENAI_API_KEY": "sk-inherited", "MEMORY_PROVIDER_JSON": "/tmp/x.json", "KEEP_ME": "1"}
    apply_isolated_env(fake_env, cfg)
    assert "OPENAI_API_KEY" not in fake_env
    assert "MEMORY_PROVIDER_JSON" not in fake_env
    assert fake_env["TRACETODO_DISTRIBUTED"] == "0"
    assert fake_env["KEEP_ME"] == "1"


def test_cli_refuses_live_without_env_file_and_validates_offline() -> None:
    assert cli_main(["--validate-only", "--dataset", str(DEFAULT_OUTPUT)]) == 0
    assert cli_main(["--dataset", str(DEFAULT_OUTPUT)]) == 2


def test_mock_testclient_baseline_vs_candidate_contract() -> None:
    ds: dict[str, Any] = {
        "dataset": "toy_client_v1",
        "spaces": [{
            "space_id": "m8_sp_95",
            "raw_notes": [note("m8_s95_n001", "示例内容甲", "2026-01-01T10:00:00+08:00")],
            "memories": [mem("m8_s95_m001", "semantic", "甲标题", "甲摘要",
                             {"subject": "user", "predicate": "residence", "value": "甲地"},
                             [ev("m8_s95_n001", "示例内容甲")], "2026-01-01T10:00:00+08:00")],
            "memory_versions": [],
        }],
        "questions": [
            q_ans("m8_q951", "m8_sp_95", "current_fact", "问甲？",
                  [{"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]}], [["甲地"]]),
            q_neg("m8_q952", "m8_sp_95", "问乙？", forbidden=["乙地"]),
        ],
        "profile_checks": [prof("m8_p95", "m8_sp_95", "我", ["m8_s95_m001"], [], req_facts=[["甲地"]])],
    }

    # Baseline mock app: /api/ask has no answer/answer_citations, no /api/profile route
    base_app = FastAPI()

    @base_app.get("/api/ask")
    def base_ask(space_id: str, q: str, top_k: int = 5) -> dict[str, Any]:
        if "乙" in q:
            return {"has_sufficient_evidence": False, "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []}}
        return {"has_sufficient_evidence": True, "fused_top_k": {"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]},
                "citations": {"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]}}

    with TestClient(base_app) as c:
        b_ask, b_prof = execute_against_client(ds, c, top_k=5)
    b_sc = score_run(ds, b_ask, b_prof, top_k=5)
    assert b_sc["retrieval"]["recall_at_1"]["value"] == 1.0
    assert b_sc["qa"]["strict_factual_correctness"]["status"] == "unavailable"
    assert b_sc["profile"]["micro_precision"]["status"] == "unavailable"
    assert b_sc["errors"]["total_errors"] == 0

    # Candidate mock app: returns answer + answer_citations + /api/profile
    cand_app = FastAPI()

    @cand_app.get("/api/ask")
    def cand_ask(space_id: str, q: str, top_k: int = 5) -> dict[str, Any]:
        if "乙" in q:
            return {"has_sufficient_evidence": False, "answer": "现有记录不足，无法确认。",
                    "answer_citations": {"memory_ids": [], "note_ids": []},
                    "fused_top_k": {"memory_ids": [], "note_ids": []}, "citations": {"memory_ids": [], "note_ids": []}}
        return {"has_sufficient_evidence": True, "answer": "居住在甲地。",
                "answer_citations": {"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]},
                "fused_top_k": {"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]},
                "citations": {"memory_ids": ["m8_s95_m001"], "note_ids": ["m8_s95_n001"]}}

    @cand_app.get("/api/profile")
    def cand_prof(space_id: str, subject: str) -> dict[str, Any]:
        return {"subject": subject, "summary": "居住在甲地", "items": [{
            "memory_id": "m8_s95_m001", "space_id": space_id, "memory_type": "semantic",
            "title": "甲标题", "summary": "甲摘要", "payload": {"subject": "user"},
        }]}

    with TestClient(cand_app) as c:
        c_ask, c_prof = execute_against_client(ds, c, top_k=5)
    c_sc = score_run(ds, c_ask, c_prof, top_k=5)
    assert c_sc["qa"]["strict_factual_correctness"]["value"] == 1.0
    assert c_sc["abstention"]["strict_abstention_accuracy"]["value"] == 1.0
    assert c_sc["profile"]["micro_precision"]["value"] == 1.0
    assert c_sc["profile"]["micro_recall"]["value"] == 1.0
    assert c_sc["latency_ms"]["ask_p50"] is not None
