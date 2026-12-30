from types import SimpleNamespace

import pytest

from scripts import locomo_lab as lab


def test_profile_imports_only_model_settings(monkeypatch, tmp_path):
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    profile = tmp_path / "test.env"
    monkeypatch.setattr(lab, "TEST_PROFILE", profile)
    profile.write_text(f"EMBEDDING_BASE_URL={lab.MODEL_BASE}/\nDASHSCOPE_API_KEY=fixture\nDATABASE_URL=unrelated\n")
    assert lab.provider() == {"MEMORY_LLM_MODEL": "qwen-plus", "MEMORY_LLM_BASE_URL": lab.MODEL_BASE,
                              "MEMORY_LLM_API_KEY": "fixture"}
    profile.write_text("EMBEDDING_BASE_URL=https://invalid.example\nDASHSCOPE_API_KEY=fixture\n")
    with pytest.raises(SystemExit, match="Expected"):
        lab.provider()
    profile.write_text(f"EMBEDDING_BASE_URL={lab.MODEL_BASE}\n")
    with pytest.raises(SystemExit, match="Missing"):
        lab.provider()


def test_recall_ignores_abstention_and_missing_labels():
    annotated = {"category": 1, "gold_evidence": ["D1:1", "D1:2"], "turn_recall@5": 0.5,
                 "turn_recall@10": 1., "session_recall@5": 1., "session_recall@10": 1.}
    others = [{"category": 3, "gold_evidence": [], "orig_idx": 30}, {"category": 5}]
    stats = lab.evidence_metrics([annotated, *others])
    assert (stats["answerable"], stats["annotated"], stats["excluded_orig_idx"]) == (2, 1, [30])
    assert stats["turn_recall@5"] == 0.5
    assert lab.evidence_metrics(others)["turn_recall@5"] is None


def test_wait_fails_on_dead_worker():
    with pytest.raises(RuntimeError, match="extract"):
        lab.wait_ready(lambda: True, {"extract": SimpleNamespace(poll=lambda: 1)})
