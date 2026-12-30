"""Offline unit tests for LoCoMo-10 M8 end-to-end runner (zero network, zero secrets)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eval.external.locomo.run_locomo_m8_e2e import (
    build_conversation_chunks,
    build_evidence_blocks_from_ask,
    compute_evidence_recall,
    evaluate_conversation,
    main,
    parse_evidence_ids,
    parse_locomo_datetime,
    render_markdown,
    select_stratified_qas,
)

DATASET_PATH = Path(__file__).resolve().parent / "locomo10.json"


def test_parse_locomo_datetime() -> None:
    assert parse_locomo_datetime("1:56 pm on 8 May, 2023") == "2023-05-08T13:56:00+08:00"
    assert parse_locomo_datetime("12:09 am on 13 September, 2023", offset_seconds=20) == "2023-09-13T00:09:20+08:00"


def test_parse_evidence_ids_handles_semicolons() -> None:
    assert parse_evidence_ids(["D1:3", "D2:4; D2:5"]) == {"D1:3", "D2:4", "D2:5"}


def test_real_dataset_chunking_and_stratification() -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    s0 = data[0]
    chunks_6 = build_conversation_chunks(s0, turns_per_note=6)
    chunks_sess = build_conversation_chunks(s0, turns_per_note=0)
    assert len(chunks_sess) == 19
    assert sum(len(c["dia_ids"]) for c in chunks_6) == 419
    assert sum(len(c["dia_ids"]) for c in chunks_sess) == 419

    selected = select_stratified_qas(s0["qa"], 50)
    assert len(selected) == 50
    cats = {q["category"] for q in selected}
    assert cats == {1, 2, 3, 4, 5}


class _FakeClient:
    def __init__(self) -> None:
        self.notes: list[dict[str, Any]] = []
        self.polls = 0
        self.last_ask_params: dict[str, Any] = {}

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if method == "POST" and path == "/api/notes":
            seq = len(self.notes) + 1
            nid = f"note_{seq}"
            self.notes.append({
                "note_id": nid,
                "sequence_no": seq,
                "event_time": payload["event_time"],
                "content": payload["content"],
            })
            return 202, {"inbox_id": f"inb_{seq}", "note_id": nid, "sequence_no": seq, "status": "queued"}
        if method == "GET" and path == "/api/overview":
            return 200, {
                "notes": self.notes,
                "memories": [
                    {
                        "memory_id": "mem_1",
                        "memory_type": "event",
                        "title": "LGBTQ support group",
                        "summary": "Caroline attended on 7 May 2023",
                        "updated_at": "2023-05-08T13:56:00+08:00",
                        "evidences": [{"note_id": "note_1", "quote": "LGBTQ support group yesterday"}],
                    }
                ],
            }
        if method == "GET" and path == "/api/ask":
            self.last_ask_params = dict(params or {})
            return 200, {
                "answer": "7 May 2023",
                "has_sufficient_evidence": True,
                "fused_top_k": {"note_ids": ["note_1"], "memory_ids": ["mem_1"]},
                "context": {
                    "notes": [self.notes[0]],
                    "memories": [
                        {
                            "memory_id": "mem_1",
                            "memory_type": "event",
                            "title": "LGBTQ support group",
                            "summary": "Caroline attended on 7 May 2023",
                            "updated_at": "2023-05-08T13:56:00+08:00",
                            "evidences": [{"note_id": "note_1", "quote": "LGBTQ support group yesterday"}],
                        }
                    ],
                },
            }
        raise AssertionError(f"unexpected {method} {path}")

    def poll_write(self, inbox_id: str, space_id: str, timeout: float = 240.0) -> dict[str, Any]:
        self.polls += 1
        seq = int(inbox_id.split("_")[1])
        return {"inbox_id": inbox_id, "note_id": f"note_{seq}", "sequence_no": seq, "status": "completed"}


class _FakeLLM:
    enabled = True

    def answer_grounded(self, question: str, evidence_blocks: list[str], **kwargs: Any) -> dict[str, Any]:
        if "charity race" in question:
            return {"answer": "Not mentioned for Caroline; Melanie ran the charity race.", "abstained": True, "used_llm": True}
        return {"answer": "7 May 2023", "abstained": False, "used_llm": True}

    def judge_answer(self, question: str, gold_answer: str, hypothesis: str, **kwargs: Any) -> dict[str, Any]:
        return {"correct": True, "reason": "matches gold"}


def test_simulated_distributed_e2e_and_markdown() -> None:
    sample = {
        "sample_id": "conv-sim",
        "conversation": {
            "session_1_date_time": "1:56 pm on 8 May, 2023",
            "session_1": [
                {"dia_id": "D1:1", "speaker": "Caroline", "text": "I went to a LGBTQ support group yesterday."},
                {"dia_id": "D1:2", "speaker": "Melanie", "text": "That sounds wonderful!"},
            ],
        },
        "qa": [
            {"category": 2, "question": "When did Caroline go to the LGBTQ support group?", "answer": "7 May 2023", "evidence": ["D1:1"]},
            {"category": 5, "question": "What did Caroline realize after her charity race?", "adversarial_answer": "self-care", "evidence": ["D1:2"]},
        ],
    }
    client = _FakeClient()
    res = evaluate_conversation(
        client,
        sample,
        space_id="sim_space",
        turns_per_note=6,
        qa_limit=10,
        top_k=5,
        poll_timeout=10.0,
        llm=_FakeLLM(),  # type: ignore[arg-type]
        qa_model="fake-qwen",
        judge_model="fake-qwen",
        is_distributed=True,
    )
    assert client.polls == 1
    assert client.last_ask_params["after_sequence"] == 1
    assert res["ingestion"]["write_statuses"] == {"completed": 1}
    assert res["qa_summary"]["turn_recall@5"] == 1.0
    assert res["qa_summary"]["overall_llm_judge_acc"] == 1.0
    assert res["qa_summary"]["failure_buckets"] == {}

    md = render_markdown({
        "base_url": "http://127.0.0.1:18693",
        "health": {"distributed": True, "embed_backend": "gpu_neural", "embed_model": "BAAI/bge-m3", "rerank_active": True, "rerank_model": "BAAI/bge-reranker-v2-m3"},
        "llm_enabled": True,
        "qa_model": "fake-qwen",
        "judge_model": "fake-qwen",
        "turns_per_note": 6,
        "top_k": 5,
        "conversations": [res],
    })
    assert "LoCoMo-10 × M8 端到端真实大模型评测报告" in md
    assert "conv-sim" in md


def test_cli_fails_fast_without_real_llm_credentials(tmp_path: Path, monkeypatch: Any) -> None:
    for k in ("MEMORY_LLM_API_KEY", "MEMORY_LLM_BASE_URL", "MEMORY_PROVIDER_JSON"):
        monkeypatch.delenv(k, raising=False)
    rc = main([
        "--base-url", "http://127.0.0.1:18693",
        "--space-prefix", "no_cred_test",
        "--output", str(tmp_path / "out.json"),
        "--markdown", str(tmp_path / "out.md"),
    ])
    assert rc == 2
    assert not (tmp_path / "out.json").exists()
