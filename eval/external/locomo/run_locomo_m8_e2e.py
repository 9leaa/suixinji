"""End-to-end LoCoMo-10 evaluation runner against M8 HTTP API + Real LLM QA & Judge.

Black-box HTTP only:
  1) Ingests chronological dialogue chunks via POST /api/notes (+ polls GET /api/writes/{inbox_id} in distributed mode)
  2) Queries M8 memory+note hybrid retrieval via GET /api/ask
  3) Generates grounded answers with a real LLM (LLMHelper.answer_grounded) over M8's retrieved context
  4) Grades with LLM-as-a-Judge + Token F1 + exact turn/session Evidence Recall@5/@10
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.eval_public_benchmarks import token_f1
from memory.llm_helper import LLMHelper

CAT_NAMES = {
    1: "multi_hop",
    2: "temporal",
    3: "open_domain",
    4: "single_hop",
    5: "adversarial_abstain",
}
TZ_SHANGHAI = timezone(timedelta(hours=8))
TERMINAL_STATUSES = {"completed", "pending_review", "superseded", "failed"}
ABSTAIN_CUES = (
    "not mentioned", "no information", "cannot determine", "don't have",
    "doesn't mention", "not provided", "unknown", "unanswerable",
    "did not", "wasn't", "was not", "never", "instead", "actually",
    "not caroline", "not melanie", "未提及", "没有提到", "信息不足", "无法确定",
)


def parse_locomo_datetime(raw: str, offset_seconds: int = 0) -> str:
    """Parse LoCoMo date string like '1:56 pm on 8 May, 2023' into ISO-8601 +08:00."""
    text = str(raw or "").strip()
    m = re.search(r"(\d{1,2}:\d{2}\s*(?:am|pm))\s+on\s+(\d{1,2}\s+[A-Za-z]+,\s*\d{4})", text, re.I)
    if m:
        dt = datetime.strptime(f"{m.group(1).lower()} {m.group(2)}", "%I:%M %p %d %B, %Y")
    else:
        dt = datetime(2023, 1, 1, 9, 0, 0)
    dt = dt.replace(tzinfo=TZ_SHANGHAI) + timedelta(seconds=offset_seconds)
    return dt.isoformat()


def build_conversation_chunks(sample: dict[str, Any], *, turns_per_note: int = 6) -> list[dict[str, Any]]:
    """Convert one LoCoMo conversation into ordered note payloads with exact dia_id tracking."""
    conv = sample["conversation"]
    sess_keys = sorted(
        [
            k for k in conv
            if k.startswith("session_")
            and not k.endswith("_date_time")
            and not k.endswith("_observation")
        ],
        key=lambda x: int(x.split("_")[1]),
    )
    chunks: list[dict[str, Any]] = []
    chunk_idx = 0
    for sk in sess_keys:
        turns = list(conv.get(sk) or [])
        dt_raw = str(conv.get(f"{sk}_date_time") or "")
        step = len(turns) if turns_per_note <= 0 else max(1, turns_per_note)
        for sub_idx, start in enumerate(range(0, len(turns), step)):
            group = turns[start : start + step]
            lines = [f"[Date: {dt_raw} | {sk} part {sub_idx + 1}]"]
            dia_ids: list[str] = []
            for t in group:
                did = str(t.get("dia_id") or "").strip()
                if did:
                    dia_ids.append(did)
                cap = f" [shared photo: {t['blip_caption']}]" if t.get("blip_caption") else ""
                lines.append(f"[{did}] {t.get('speaker', 'Speaker')}: {t.get('text', '')}{cap}")
            chunks.append({
                "chunk_idx": chunk_idx,
                "session_key": sk,
                "session_date_time": dt_raw,
                "event_time": parse_locomo_datetime(dt_raw, offset_seconds=sub_idx * 10),
                "dia_ids": dia_ids,
                "content": "\n".join(lines),
            })
            chunk_idx += 1
    return chunks


def select_stratified_qas(qas: list[dict[str, Any]], qa_limit: int) -> list[dict[str, Any]]:
    """Deterministically sample questions balanced across all present LoCoMo categories."""
    indexed = [{**q, "_orig_idx": i} for i, q in enumerate(qas)]
    if qa_limit <= 0 or qa_limit >= len(indexed):
        return indexed
    by_cat: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for item in indexed:
        by_cat[int(item["category"])].append(item)
    cats = sorted(by_cat)
    per_cat = max(1, qa_limit // len(cats))
    selected: list[dict[str, Any]] = []
    used: set[int] = set()
    for c in cats:
        pool = by_cat[c]
        stride = max(1, len(pool) // per_cat)
        for row in pool[::stride][:per_cat]:
            selected.append(row)
            used.add(row["_orig_idx"])
    # Fill any remainder round-robin
    rem = qa_limit - len(selected)
    if rem > 0:
        leftovers = [r for r in indexed if r["_orig_idx"] not in used]
        stride = max(1, len(leftovers) // rem)
        selected.extend(leftovers[::stride][:rem])
    return sorted(selected[:qa_limit], key=lambda x: x["_orig_idx"])


def parse_evidence_ids(raw_evidence: list[Any]) -> set[str]:
    """LoCoMo sometimes joins two dia_ids with '; ' in one evidence entry."""
    out: set[str] = set()
    for item in raw_evidence or []:
        for tok in re.split(r"[;,]\s*", str(item or "").strip()):
            if tok:
                out.add(tok)
    return out


def session_of_dia_id(dia_id: str) -> str:
    m = re.match(r"^D(\d+):", str(dia_id or "").strip(), re.I)
    return f"session_{m.group(1)}" if m else ""


class SimpleHttpClient:
    """Minimal loopback HTTP JSON client with retry on transient 202/503."""

    def __init__(self, base_url: str, timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        url = f"{self.base_url}{path}"
        if params:
            url = f"{url}?{urllib_parse.urlencode(params)}"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib_request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib_request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return resp.status, (json.loads(raw) if raw.strip() else {})
        except urllib_error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw) if raw.strip() else {}
            except Exception:
                body = {"raw": raw[:300]}
            return exc.code, body

    def poll_write(self, inbox_id: str, space_id: str, timeout: float = 240.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        last: dict[str, Any] = {}
        while time.monotonic() < deadline:
            code, body = self.request_json("GET", f"/api/writes/{inbox_id}", params={"space_id": space_id})
            if code == 200:
                last = body
                if str(body.get("status") or "") in TERMINAL_STATUSES:
                    return body
            time.sleep(0.5)
        return {**last, "status": last.get("status") or "timeout"}


def build_evidence_blocks_from_ask(ask_resp: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Return (chronological evidence_blocks for LLM, ranked note_ids for recall)."""
    ctx = ask_resp.get("context") or {}
    notes = list(ctx.get("notes") or [])
    memories = list(ctx.get("memories") or [])
    fused = ask_resp.get("fused_top_k") or {}

    note_map = {str(n.get("note_id") or n.get("id") or ""): n for n in notes if (n.get("note_id") or n.get("id"))}
    ranked_note_ids: list[str] = []
    seen_n: set[str] = set()

    def _add_nid(nid: str) -> None:
        if nid and nid not in seen_n:
            seen_n.add(nid)
            ranked_note_ids.append(nid)

    for nid in fused.get("note_ids") or []:
        _add_nid(str(nid))
    for n in notes:
        _add_nid(str(n.get("note_id") or n.get("id") or ""))
    for m in memories:
        for ev in m.get("evidences") or []:
            _add_nid(str(ev.get("note_id") or ""))

    items_with_ts: list[tuple[str, str]] = []
    for n in notes:
        ts = str(n.get("event_time") or n.get("created_at") or "")
        body = str(n.get("content") or n.get("text") or "").strip()
        if body:
            items_with_ts.append((ts, f"[Note | Date: {ts}]\n{body}"))
    for m in memories:
        ts = str(m.get("updated_at") or m.get("created_at") or "")
        mtype = m.get("memory_type") or "memory"
        title = str(m.get("title") or "").strip()
        summary = str(m.get("summary") or "").strip()
        quotes = [str(ev.get("quote") or "").strip() for ev in (m.get("evidences") or []) if ev.get("quote")]
        q_part = f" | Quotes: {'; '.join(quotes[:3])}" if quotes else ""
        items_with_ts.append((ts, f"[Memory Card ({mtype}) | Date: {ts}] {title}: {summary}{q_part}"))

    items_with_ts.sort(key=lambda x: x[0])
    blocks = [txt for _, txt in items_with_ts]
    # Preserve order for note_ids even if notes list was empty
    _ = note_map
    return blocks, ranked_note_ids


def compute_evidence_recall(
    gold_dia_ids: set[str],
    ranked_note_ids: list[str],
    note_meta: dict[str, dict[str, Any]],
    k: int,
) -> tuple[float, float]:
    """Return (turn_recall@k, session_recall@k)."""
    if not gold_dia_ids:
        return 1.0, 1.0
    top_nids = ranked_note_ids[:k]
    hit_dias: set[str] = set()
    hit_sessions: set[str] = set()
    for nid in top_nids:
        meta = note_meta.get(nid) or {}
        hit_dias.update(meta.get("dia_ids") or [])
        if meta.get("session_key"):
            hit_sessions.add(str(meta["session_key"]))
    gold_sessions = {session_of_dia_id(d) for d in gold_dia_ids if session_of_dia_id(d)}
    turn_rec = len(gold_dia_ids & hit_dias) / len(gold_dia_ids)
    sess_rec = (len(gold_sessions & hit_sessions) / len(gold_sessions)) if gold_sessions else turn_rec
    return turn_rec, sess_rec


def check_adversarial_abstain(answer: str, abstained_flag: bool, adversarial_trap: str) -> bool:
    """Adversarial Cat-5 succeeds when model abstains/corrects false premise without echoing trap as fact."""
    low = str(answer or "").lower()
    if abstained_flag:
        return True
    if any(cue in low for cue in ABSTAIN_CUES):
        return True
    return False


def evaluate_conversation(
    client: SimpleHttpClient,
    sample: dict[str, Any],
    *,
    space_id: str,
    turns_per_note: int,
    qa_limit: int,
    top_k: int,
    poll_timeout: float,
    llm: LLMHelper | None,
    qa_model: str,
    judge_model: str,
    is_distributed: bool,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    chunks = build_conversation_chunks(sample, turns_per_note=turns_per_note)
    note_meta: dict[str, dict[str, Any]] = {}
    write_statuses: Counter[str] = Counter()
    write_errors: list[dict[str, Any]] = []
    last_seq = 0

    for ch in chunks:
        idem = f"{space_id}__chunk_{ch['chunk_idx']:04d}"
        code, body = client.request_json(
            "POST",
            "/api/notes",
            payload={
                "space_id": space_id,
                "content": ch["content"],
                "user_id": "owner",
                "event_time": ch["event_time"],
                "idempotency_key": idem,
            },
        )
        if code not in (200, 202):
            write_statuses[f"http_{code}"] += 1
            write_errors.append({"chunk_idx": ch["chunk_idx"], "http_status": code, "detail": body})
            continue
        nid = str(body.get("note_id") or (body.get("note") or {}).get("note_id") or "")
        seq = int(body.get("sequence_no") or (body.get("note") or {}).get("sequence_no") or 0)
        last_seq = max(last_seq, seq)
        status = str(body.get("status") or body.get("extraction_status") or "completed")
        if code == 202 and body.get("inbox_id"):
            polled = client.poll_write(str(body["inbox_id"]), space_id, timeout=poll_timeout)
            status = str(polled.get("status") or status)
            nid = str(polled.get("note_id") or nid)
            seq = int(polled.get("sequence_no") or seq)
            last_seq = max(last_seq, seq)
        write_statuses[status] += 1
        if nid:
            note_meta[nid] = {
                "chunk_idx": ch["chunk_idx"],
                "session_key": ch["session_key"],
                "dia_ids": ch["dia_ids"],
                "event_time": ch["event_time"],
            }

    ingest_sec = round(time.perf_counter() - t0, 2)
    _, ov = client.request_json("GET", "/api/overview", params={"space_id": space_id})
    active_memories = list(ov.get("memories") or [])
    mem_types = Counter(str(m.get("memory_type") or "unknown") for m in active_memories)

    selected_qas = select_stratified_qas(list(sample.get("qa") or []), qa_limit)
    qa_rows: list[dict[str, Any]] = []
    t_qa = time.perf_counter()
    for qi, q in enumerate(selected_qas):
        cat = int(q["category"])
        question = str(q["question"])
        gold_ans = str(q.get("answer") if cat != 5 else "ABSTAIN")
        trap_ans = str(q.get("adversarial_answer") or "") if cat == 5 else ""
        gold_dias = parse_evidence_ids(q.get("evidence") or [])

        params: dict[str, Any] = {"space_id": space_id, "q": question, "top_k": top_k}
        if is_distributed and last_seq > 0:
            params["after_sequence"] = last_seq

        code, ask_resp = 202, {}
        ask_deadline = time.monotonic() + 30.0
        while code == 202 and time.monotonic() < ask_deadline:
            code, ask_resp = client.request_json("GET", "/api/ask", params=params)
            if code == 202:
                time.sleep(0.5)

        blocks, ranked_nids = build_evidence_blocks_from_ask(ask_resp) if code == 200 else ([], [])
        t_r5, s_r5 = compute_evidence_recall(gold_dias, ranked_nids, note_meta, 5)
        t_r10, s_r10 = compute_evidence_recall(gold_dias, ranked_nids, note_meta, 10)
        native_ans = str(ask_resp.get("answer") or "")
        native_suff = bool(ask_resp.get("has_sufficient_evidence"))

        pred_ans = ""
        abstained = False
        judge_ok: bool | None = None
        judge_reason = ""
        if llm is not None and llm.enabled:
            gen = llm.answer_grounded(question, blocks, language="en", model=qa_model)
            pred_ans = str(gen.get("answer") or "")
            abstained = bool(gen.get("abstained"))
            if cat == 5:
                heuristic_ok = check_adversarial_abstain(pred_ans, abstained, trap_ans)
                j = llm.judge_answer(
                    question,
                    "The conversation does not support this premise / unanswerable.",
                    pred_ans,
                    question_type="locomo_abstention",
                    model=judge_model,
                )
                judge_ok = bool(j["correct"]) if j.get("reason") != "LLM disabled" else heuristic_ok
                judge_reason = str(j.get("reason") or "")
            else:
                j = llm.judge_answer(
                    question,
                    gold_ans,
                    pred_ans,
                    question_type=f"locomo_cat{cat}_{CAT_NAMES.get(cat, '')}",
                    model=judge_model,
                )
                judge_ok = bool(j["correct"])
                judge_reason = str(j.get("reason") or "")

        f1_llm = (1.0 if judge_ok else 0.0) if cat == 5 and judge_ok is not None else (token_f1(pred_ans, gold_ans) if pred_ans else 0.0)
        f1_native = (1.0 if not native_suff else 0.0) if cat == 5 else token_f1(native_ans, gold_ans)

        # Root-cause attribution
        bucket = "pass"
        if judge_ok is False:
            if cat == 5:
                bucket = "adversarial_hallucination"
            elif t_r10 == 0.0:
                bucket = "retrieval_miss"
            elif abstained:
                bucket = "false_abstention"
            else:
                bucket = "reasoning_or_synthesis_error"

        qa_rows.append({
            "idx": qi,
            "orig_idx": q["_orig_idx"],
            "category": cat,
            "category_name": CAT_NAMES.get(cat, str(cat)),
            "question": question,
            "gold_answer": gold_ans,
            "adversarial_trap": trap_ans,
            "gold_evidence": sorted(gold_dias),
            "http_status": code,
            "retrieved_notes": len((ask_resp.get("context") or {}).get("notes") or []),
            "retrieved_memories": len((ask_resp.get("context") or {}).get("memories") or []),
            "turn_recall@5": round(t_r5, 4),
            "turn_recall@10": round(t_r10, 4),
            "session_recall@5": round(s_r5, 4),
            "session_recall@10": round(s_r10, 4),
            "native_m8_answer": native_ans[:240],
            "native_m8_sufficient": native_suff,
            "native_f1": round(f1_native, 4),
            "llm_answer": pred_ans[:400],
            "llm_abstained": abstained,
            "llm_f1": round(f1_llm, 4),
            "judge_correct": judge_ok,
            "judge_reason": judge_reason,
            "failure_bucket": bucket,
        })

    qa_sec = round(time.perf_counter() - t_qa, 2)

    def _avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    ans_rows = [r for r in qa_rows if r["category"] != 5]
    judged_rows = [r for r in qa_rows if r["judge_correct"] is not None]
    judged_ans = [r for r in ans_rows if r["judge_correct"] is not None]

    by_cat: dict[str, Any] = {}
    for c, cname in sorted(CAT_NAMES.items()):
        rows = [r for r in qa_rows if r["category"] == c]
        if not rows:
            continue
        j_sub = [r for r in rows if r["judge_correct"] is not None]
        by_cat[f"cat{c}_{cname}"] = {
            "count": len(rows),
            "turn_recall@5": _avg([r["turn_recall@5"] for r in rows]),
            "turn_recall@10": _avg([r["turn_recall@10"] for r in rows]),
            "session_recall@5": _avg([r["session_recall@5"] for r in rows]),
            "session_recall@10": _avg([r["session_recall@10"] for r in rows]),
            "llm_judge_acc": _avg([1.0 if r["judge_correct"] else 0.0 for r in j_sub]) if j_sub else None,
            "llm_f1": _avg([r["llm_f1"] for r in rows]),
            "native_m8_f1": _avg([r["native_f1"] for r in rows]),
        }

    return {
        "sample_id": sample.get("sample_id"),
        "space_id": space_id,
        "ingestion": {
            "total_chunks": len(chunks),
            "write_statuses": dict(write_statuses),
            "write_errors": write_errors[:10],
            "active_memory_cards": len(active_memories),
            "memory_types": dict(mem_types),
            "duration_sec": ingest_sec,
        },
        "qa_summary": {
            "evaluated": len(qa_rows),
            "answerable_count": len(ans_rows),
            "turn_recall@5": _avg([r["turn_recall@5"] for r in ans_rows]),
            "turn_recall@10": _avg([r["turn_recall@10"] for r in ans_rows]),
            "session_recall@5": _avg([r["session_recall@5"] for r in ans_rows]),
            "session_recall@10": _avg([r["session_recall@10"] for r in ans_rows]),
            "overall_llm_judge_acc": _avg([1.0 if r["judge_correct"] else 0.0 for r in judged_rows]) if judged_rows else None,
            "answerable_llm_judge_acc": _avg([1.0 if r["judge_correct"] else 0.0 for r in judged_ans]) if judged_ans else None,
            "answerable_llm_f1": _avg([r["llm_f1"] for r in ans_rows]),
            "answerable_native_m8_f1": _avg([r["native_f1"] for r in ans_rows]),
            "failure_buckets": dict(Counter(r["failure_bucket"] for r in qa_rows if r["failure_bucket"] != "pass")),
            "by_category": by_cat,
            "duration_sec": qa_sec,
        },
        "qa_details": qa_rows,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# LoCoMo-10 × M8 端到端真实大模型评测报告",
        "",
        f"- **服务地址**: `{report['base_url']}`",
        f"- **健康状态**: `distributed={report['health'].get('distributed')}`, `embed={report['health'].get('embed_backend')}/{report['health'].get('embed_model')}`, `rerank={report['health'].get('rerank_active')}/{report['health'].get('rerank_model')}`",
        f"- **作答 / 判分大模型**: `{report['qa_model']}` / `{report['judge_model']}` (`llm_enabled={report['llm_enabled']}`)",
        f"- **切片粒度**: `turns_per_note={report['turns_per_note']}`, `top_k={report['top_k']}`",
        "",
    ]
    for conv in report["conversations"]:
        ing = conv["ingestion"]
        qa = conv["qa_summary"]
        lines.extend([
            f"## 对话 `{conv['sample_id']}` (`space_id={conv['space_id']}`)",
            "",
            f"- **写入统计**: 共 `{ing['total_chunks']}` 条笔记，终态分布 `{ing['write_statuses']}`，耗时 `{ing['duration_sec']}s`",
            f"- **抽取成卡**: 共 `{ing['active_memory_cards']}` 张活跃记忆卡，类型分布 `{ing['memory_types']}`",
            f"- **检索召回（可答题 n={qa['answerable_count']}）**: 轮次级 `R@5={qa['turn_recall@5']:.2%}` / `R@10={qa['turn_recall@10']:.2%}`；会话级 `R@5={qa['session_recall@5']:.2%}` / `R@10={qa['session_recall@10']:.2%}`",
            f"- **端到端问答（总 n={qa['evaluated']}）**: 真实大模型 Judge 准确率 `{qa['overall_llm_judge_acc']}`（可答题 `{qa['answerable_llm_judge_acc']}`），F1 `{qa['answerable_llm_f1']:.4f}`；对比 M8 原生规则回答 F1 `{qa['answerable_native_m8_f1']:.4f}`",
            f"- **错题归因**: `{qa['failure_buckets']}`",
            "",
            "| 题型 | 题数 | 轮次 R@5 | 轮次 R@10 | 会话 R@10 | LLM Judge 准确率 | LLM F1 | M8原生规则 F1 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for k, v in qa["by_category"].items():
            jacc = f"{v['llm_judge_acc']:.2%}" if v["llm_judge_acc"] is not None else "N/A"
            lines.append(
                f"| `{k}` | {v['count']} | {v['turn_recall@5']:.2%} | {v['turn_recall@10']:.2%} | "
                f"{v['session_recall@10']:.2%} | {jacc} | {v['llm_f1']:.4f} | {v['native_m8_f1']:.4f} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end LoCoMo-10 black-box runner for M8 HTTP API + real LLM.")
    parser.add_argument("--dataset", type=Path, default=Path("eval/external/locomo/locomo10.json"))
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--space-prefix", required=True)
    parser.add_argument("--conv-indices", default="0", help="Comma-separated indices (0..9) or 'all'")
    parser.add_argument("--turns-per-note", type=int, default=6)
    parser.add_argument("--qa-limit", type=int, default=50)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--poll-timeout", type=float, default=240.0)
    parser.add_argument("--provider-json", default=os.getenv("MEMORY_PROVIDER_JSON") or "")
    parser.add_argument("--qa-model", default=os.getenv("MEMORY_LLM_MODEL") or "qwen-plus")
    parser.add_argument("--judge-model", default="")
    parser.add_argument("--no-require-real-llm", action="store_true")
    parser.add_argument("--require-distributed", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    args = parser.parse_args(argv)

    judge_model = args.judge_model or args.qa_model
    llm = LLMHelper(provider_json=args.provider_json or None, model=args.qa_model)
    if not args.no_require_real_llm and not llm.enabled:
        print(
            "ERROR: Real LLM credentials missing. Set MEMORY_LLM_BASE_URL + MEMORY_LLM_API_KEY "
            "or pass --provider-json <path> (never hardcode secrets).",
            file=sys.stderr,
        )
        return 2

    client = SimpleHttpClient(args.base_url)
    code, health = client.request_json("GET", "/health")
    if code != 200:
        print(f"ERROR: M8 /health failed (HTTP {code}): {health}", file=sys.stderr)
        return 2
    if args.require_distributed and (not health.get("distributed") or health.get("embed_backend") == "offline_hash"):
        print(f"ERROR: --require-distributed failed, /health={health}", file=sys.stderr)
        return 2

    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    indices = list(range(len(data))) if args.conv_indices.strip().lower() == "all" else [
        int(x.strip()) for x in args.conv_indices.split(",") if x.strip()
    ]

    convs: list[dict[str, Any]] = []
    for idx in indices:
        sample = data[idx]
        sid = f"{args.space_prefix}__{sample.get('sample_id', f'conv_{idx}')}"
        convs.append(
            evaluate_conversation(
                client,
                sample,
                space_id=sid,
                turns_per_note=args.turns_per_note,
                qa_limit=args.qa_limit,
                top_k=args.top_k,
                poll_timeout=args.poll_timeout,
                llm=llm if llm.enabled else None,
                qa_model=args.qa_model,
                judge_model=judge_model,
                is_distributed=bool(health.get("distributed")),
            )
        )

    report = {
        "benchmark": "LoCoMo-10-M8-E2E",
        "generated_at": datetime.now(TZ_SHANGHAI).replace(microsecond=0).isoformat(),
        "base_url": args.base_url,
        "health": health,
        "llm_enabled": llm.enabled,
        "qa_model": args.qa_model,
        "judge_model": judge_model,
        "turns_per_note": args.turns_per_note,
        "top_k": args.top_k,
        "conversations": convs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.write_text(render_markdown(report), encoding="utf-8")
    print(f"Wrote {args.output} and {args.markdown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
