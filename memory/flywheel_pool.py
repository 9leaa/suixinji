"""Auto-capturing Data Flywheel pool, threshold-triggered diagnosis, and batch replay."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import threading
import urllib.request
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.engine import Engine

from core.time_tools import beijing_now_iso
from memory.llm_helper import LLMHelper
from memory.models import new_id

DEFAULT_FLYWHEEL_DIR = Path(__file__).resolve().parents[1] / "docs" / "reports" / "flywheel"

_FLYWHEEL_PG_DDL = """
CREATE TABLE IF NOT EXISTS flywheel_cases (
    case_id TEXT PRIMARY KEY,
    space_id TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open_golden_case',
    created_at TEXT NOT NULL,
    data_json JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flywheel_cases_space_status ON flywheel_cases(space_id, status);
CREATE TABLE IF NOT EXISTS flywheel_diagnoses (
    diag_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    data_json JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS flywheel_config (
    config_key TEXT PRIMARY KEY,
    data_json JSONB NOT NULL
);
"""


def _norm_q(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text or "").casefold(), flags=re.UNICODE)


def _classify_stage(entry: dict[str, Any]) -> str:
    ft = str(entry.get("failure_type") or "").strip().lower()
    src = str(entry.get("source") or "").strip().lower()
    tr = entry.get("trace_summary") or {}
    if src == "auto_error" or ft in {"http_error", "timeout", "502", "504"}:
        return "http_error"
    if src == "auto_low_conf" or tr.get("confidence_band") == "low_confidence" or ft == "recall_miss":
        return "low_conf_recall_miss"
    if tr.get("tool") and (str(entry.get("observed_status") or "") == "insufficient" or ft in {"rerank_drop", "tool_error"}):
        return "tool_or_param_mismatch"
    if str(entry.get("observed_status") or "") == "insufficient" or ft == "gate_over_abstain":
        return "over_abstain"
    if ft == "unanswerable_false_positive":
        return "false_positive_hallucination"
    return "answer_quality"


_STAGE_LABELS = {
    "http_error": "接口异常/超时",
    "low_conf_recall_miss": "首轮低分漏召",
    "tool_or_param_mismatch": "工具参数或补查偏差",
    "over_abstain": "高/中分误拒答",
    "false_positive_hallucination": "无答案假前提幻觉",
    "answer_quality": "回答漏细节/答偏",
}

DOMAIN_POOL_THRESHOLD = 15
MEMORY_DOMAINS = (
    ("preference", "偏好池"),
    ("task", "待办池 (Task)"),
    ("episodic", "经历池"),
    ("semantic", "事实池"),
)


def classify_memory_domain(entry: dict[str, Any]) -> str:
    explicit = str(entry.get("memory_domain") or "").strip().lower()
    if explicit in ("preference", "task", "episodic", "semantic"):
        return explicit
    cat = str(entry.get("category") or entry.get("failure_type") or "").lower()
    tr = entry.get("trace_summary") or {}
    tool = str(tr.get("tool") or "").lower()
    q = str(entry.get("question") or "")
    if "task" in cat or "quadrant" in cat or "task" in tool or re.search(r"任务|待办|截止|逾期|四象限|日程|排期|周历|Q[1-4]", q):
        return "task"
    if "pref" in cat or re.search(r"喜欢|讨厌|偏好|习惯|口味|爱喝|爱吃|不喜欢|忌口|偏好", q):
        return "preference"
    if "daily" in cat or "episodic" in cat or re.search(r"哪天|上次|经历|那天|去了|参加|考试|面试|会议|做过|发给", q):
        return "episodic"
    return "semantic"

_DIAG_PROMPT = """你是记忆问答系统的资深诊断工程师。你会收到一批待处理的真实错题（每条含问题、来源、系统自动归类的出错环节、观察到的回答、以及人工期望答案/备注）。
请按「通用机制根因」对这批错题做聚类诊断，严禁提出针对单个具体题目的硬编码补丁。
严格输出单个 JSON 对象：
{
  "headline": "一句话概括本批错题最核心的问题（大白话，35字内）",
  "clusters": [
    {
      "cause": "根因简名（如：口语同义词未命中 / 工具参数选错 / 细节漏答）",
      "count": 3,
      "why": "一句话讲清底层为什么出错（少用黑话）",
      "general_fix": "一句可落地的通用机制改进建议（针对索引、检索配比、工具或通用提示词规矩，不可针对单题打补丁）",
      "sample_questions": ["代表错题1", "代表错题2"]
    }
  ],
  "priority_actions": ["最优先落地动作1", "其次落地动作2", "第三落地动作3"]
}"""


class FlywheelPool:
    """Thread-safe pool for online-to-offline feedback, auto-capture, threshold diagnosis, and batch replay.

    Uses PostgreSQL tables (`flywheel_cases`, `flywheel_diagnoses`, `flywheel_config`) when `engine` is provided
    so multi-replica API containers share state cleanly without local disk files; falls back to JSONL for isolated tests.
    """

    def __init__(self, base_dir: Path | None = None, *, threshold: int | None = None, engine: Engine | None = None) -> None:
        self.base_dir = Path(base_dir or DEFAULT_FLYWHEEL_DIR)
        self.dataset_path = self.base_dir / "human_eval_dataset.jsonl"
        self.diagnoses_path = self.base_dir / "pool_diagnoses.json"
        self.config_path = self.base_dir / "pool_config.json"
        self.engine = engine
        self._pg_ready = False
        self._lock = threading.RLock()
        self._diagnosing = False
        self._default_threshold = max(2, int(threshold or os.getenv("FLYWHEEL_POOL_THRESHOLD", "10")))

    def _ensure_pg(self) -> bool:
        if self.engine is None:
            return False
        if self._pg_ready:
            return True
        with self._lock:
            if self._pg_ready:
                return True
            with self.engine.begin() as conn:
                for stmt in _FLYWHEEL_PG_DDL.strip().split(";"):
                    s = stmt.strip()
                    if s:
                        conn.execute(text(s))
                # One-time seamless migration of legacy local JSONL into PG if PG table is empty.
                existing_n = int(conn.execute(text("SELECT count(*) FROM flywheel_cases")).scalar() or 0)
                if existing_n == 0 and self.dataset_path.exists():
                    for line in self.dataset_path.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        try:
                            row = json.loads(line)
                            cid = str(row.get("case_id") or new_id("fb"))
                            row["case_id"] = cid
                            conn.execute(
                                text("""
                                    INSERT INTO flywheel_cases(case_id, space_id, question, status, created_at, data_json)
                                    VALUES (:cid, :sid, :q, :st, :ca, CAST(:dj AS jsonb))
                                    ON CONFLICT (case_id) DO NOTHING
                                """),
                                {
                                    "cid": cid,
                                    "sid": str(row.get("space_id") or "demo"),
                                    "q": str(row.get("question") or ""),
                                    "st": str(row.get("status") or "open_golden_case"),
                                    "ca": str(row.get("created_at") or beijing_now_iso()),
                                    "dj": json.dumps(row, ensure_ascii=False),
                                },
                            )
                        except Exception:
                            pass
            self._pg_ready = True
            return True

    def _read_config(self) -> dict[str, Any]:
        if self._ensure_pg():
            with self.engine.connect() as conn:
                row = conn.execute(
                    text("SELECT data_json FROM flywheel_config WHERE config_key = 'pool'")
                ).scalar_one_or_none()
                if isinstance(row, dict):
                    return dict(row)
                if isinstance(row, str):
                    try:
                        return json.loads(row)
                    except Exception:
                        pass
            return {"threshold": self._default_threshold, "auto_capture": True}
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {"threshold": self._default_threshold, "auto_capture": True}

    def _write_config(self, cfg: dict[str, Any]) -> None:
        if self._ensure_pg():
            with self.engine.begin() as conn:
                conn.execute(
                    text("""
                        INSERT INTO flywheel_config(config_key, data_json)
                        VALUES ('pool', CAST(:dj AS jsonb))
                        ON CONFLICT (config_key) DO UPDATE SET data_json = EXCLUDED.data_json
                    """),
                    {"dj": json.dumps(cfg, ensure_ascii=False)},
                )
            return
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def get_threshold(self) -> int:
        return max(2, int(self._read_config().get("threshold", self._default_threshold)))

    def set_config(self, *, threshold: int | None = None, auto_capture: bool | None = None) -> dict[str, Any]:
        with self._lock:
            cfg = self._read_config()
            if threshold is not None:
                cfg["threshold"] = max(2, min(100, int(threshold)))
            if auto_capture is not None:
                cfg["auto_capture"] = bool(auto_capture)
            self._write_config(cfg)
            return cfg

    def read_all(self, *, space_id: str = "") -> list[dict[str, Any]]:
        with self._lock:
            if self._ensure_pg():
                with self.engine.connect() as conn:
                    if space_id:
                        rows = conn.execute(
                            text("SELECT data_json FROM flywheel_cases WHERE space_id = :sid ORDER BY created_at ASC"),
                            {"sid": space_id},
                        ).scalars().all()
                    else:
                        rows = conn.execute(
                            text("SELECT data_json FROM flywheel_cases ORDER BY created_at ASC")
                        ).scalars().all()
                return [json.loads(r) if isinstance(r, str) else dict(r) for r in rows]
            if not self.dataset_path.exists():
                return []
            out: list[dict[str, Any]] = []
            for line in self.dataset_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        item = json.loads(line)
                        if not space_id or item.get("space_id") == space_id:
                            out.append(item)
                    except Exception:
                        pass
            return out

    def _write_all(self, rows: list[dict[str, Any]]) -> None:
        if self._ensure_pg():
            with self.engine.begin() as conn:
                for row in rows:
                    cid = str(row.get("case_id") or new_id("fb"))
                    row["case_id"] = cid
                    conn.execute(
                        text("""
                            INSERT INTO flywheel_cases(case_id, space_id, question, status, created_at, data_json)
                            VALUES (:cid, :sid, :q, :st, :ca, CAST(:dj AS jsonb))
                            ON CONFLICT (case_id) DO UPDATE SET
                                space_id = EXCLUDED.space_id,
                                question = EXCLUDED.question,
                                status = EXCLUDED.status,
                                data_json = EXCLUDED.data_json
                        """),
                        {
                            "cid": cid,
                            "sid": str(row.get("space_id") or "demo"),
                            "q": str(row.get("question") or ""),
                            "st": str(row.get("status") or "open_golden_case"),
                            "ca": str(row.get("created_at") or beijing_now_iso()),
                            "dj": json.dumps(row, ensure_ascii=False),
                        },
                    )
            return
        self.base_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dataset_path.with_suffix(".jsonl.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        tmp.replace(self.dataset_path)

    def read_diagnoses(self) -> list[dict[str, Any]]:
        with self._lock:
            if self._ensure_pg():
                with self.engine.connect() as conn:
                    rows = conn.execute(
                        text("SELECT data_json FROM flywheel_diagnoses ORDER BY created_at DESC LIMIT 20")
                    ).scalars().all()
                return [json.loads(r) if isinstance(r, str) else dict(r) for r in rows]
            if not self.diagnoses_path.exists():
                return []
            try:
                data = json.loads(self.diagnoses_path.read_text(encoding="utf-8"))
                return data if isinstance(data, list) else []
            except Exception:
                return []

    def _save_diagnosis(self, report: dict[str, Any]) -> None:
        with self._lock:
            if self._ensure_pg():
                with self.engine.begin() as conn:
                    conn.execute(
                        text("""
                            INSERT INTO flywheel_diagnoses(diag_id, created_at, data_json)
                            VALUES (:did, :ca, CAST(:dj AS jsonb))
                            ON CONFLICT (diag_id) DO UPDATE SET data_json = EXCLUDED.data_json
                        """),
                        {
                            "did": str(report.get("diag_id") or new_id("diag")),
                            "ca": str(report.get("created_at") or beijing_now_iso()),
                            "dj": json.dumps(report, ensure_ascii=False),
                        },
                    )
                return
            self.base_dir.mkdir(parents=True, exist_ok=True)
            existing = self.read_diagnoses()
            existing.insert(0, report)
            self.diagnoses_path.write_text(
                json.dumps(existing[:20], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )

    def _is_undiagnosed_open(self, item: dict[str, Any]) -> bool:
        if item.get("status") != "open_golden_case":
            return False
        last_diag = str(item.get("last_diagnosed_at") or "")
        last_seen = str(item.get("last_seen_at") or item.get("created_at") or "")
        return not last_diag or last_seen > last_diag

    def capture(
        self,
        *,
        space_id: str,
        question: str,
        rating: str = "down",
        source: str = "human_down",
        failure_type: str = "",
        expected_answer: str = "",
        notes: str = "",
        trace_id: str = "",
        observed_summary: str = "",
        observed_status: str = "",
        trace_summary: dict[str, Any] | None = None,
        allow_auto_trigger: bool = True,
    ) -> dict[str, Any]:
        now = beijing_now_iso()
        q_clean = str(question or "").strip()
        if not q_clean:
            raise ValueError("question is empty")

        should_trigger = False
        with self._lock:
            cfg = self._read_config()
            if source.startswith("auto_") and not cfg.get("auto_capture", True):
                return {"status": "skipped_disabled", "entry": None, "auto_diagnosis_triggered": False}

            rows = self.read_all()
            norm = _norm_q(q_clean)
            matched: dict[str, Any] | None = None
            if rating == "down":
                for row in rows:
                    if (
                        row.get("status") == "open_golden_case"
                        and row.get("space_id") == space_id
                        and _norm_q(str(row.get("question") or "")) == norm
                    ):
                        matched = row
                        break

            if matched is not None:
                matched["hit_count"] = int(matched.get("hit_count") or 1) + 1
                matched["last_seen_at"] = now
                if source == "human_down":
                    matched["source"] = "human_down"
                if failure_type and failure_type != "unclassified":
                    matched["failure_type"] = failure_type
                if expected_answer:
                    matched["expected_answer"] = expected_answer
                if notes:
                    matched["notes"] = notes
                if observed_summary:
                    matched["observed_summary"] = observed_summary[:400]
                if observed_status:
                    matched["observed_status"] = observed_status
                if trace_summary:
                    matched["trace_summary"] = trace_summary
                matched["stage_bucket"] = _classify_stage(matched)
                entry = matched
                self._write_all(rows)
            else:
                entry = {
                    "case_id": new_id("fb"),
                    "created_at": now,
                    "last_seen_at": now,
                    "space_id": space_id,
                    "question": q_clean,
                    "rating": rating,
                    "source": source if rating == "down" else "human_up",
                    "failure_type": failure_type or ("pass" if rating == "up" else "unclassified"),
                    "expected_answer": expected_answer,
                    "notes": notes,
                    "trace_id": trace_id,
                    "observed_summary": str(observed_summary or "")[:400],
                    "observed_status": observed_status,
                    "trace_summary": trace_summary or {},
                    "hit_count": 1,
                    "status": "resolved" if rating == "up" else "open_golden_case",
                }
                entry["stage_bucket"] = "pass" if rating == "up" else _classify_stage(entry)
                rows.append(entry)
                self._write_all(rows)

            if allow_auto_trigger and rating == "down" and not self._diagnosing:
                undiag = [r for r in rows if self._is_undiagnosed_open(r)]
                if len(undiag) >= self.get_threshold():
                    should_trigger = True

        if should_trigger:
            t = threading.Thread(
                target=self._safe_background_diagnose,
                kwargs={"trigger": "auto_threshold"},
                daemon=True,
                name="flywheel-auto-diagnose",
            )
            t.start()

        return {
            "status": "saved",
            "entry": entry,
            "auto_diagnosis_triggered": should_trigger,
            "pool": self.status_summary(),
        }

    def _safe_background_diagnose(self, *, trigger: str) -> None:
        try:
            self.diagnose(trigger=trigger)
        except Exception:
            pass

    def status_summary(self) -> dict[str, Any]:
        with self._lock:
            rows = self.read_all()
            cfg = self._read_config()
            threshold = max(2, int(cfg.get("threshold", self._default_threshold)))
            open_cases = [r for r in rows if r.get("status") == "open_golden_case"]
            undiag = [r for r in open_cases if self._is_undiagnosed_open(r)]
            resolved = [r for r in rows if r.get("status") == "resolved"]
            src_counts: dict[str, int] = {}
            bucket_counts: dict[str, int] = {}
            for r in open_cases:
                s = str(r.get("source") or "human_down")
                src_counts[s] = src_counts.get(s, 0) + 1
                b = str(r.get("stage_bucket") or _classify_stage(r))
                bucket_counts[b] = bucket_counts.get(b, 0) + 1
            diags = self.read_diagnoses()
            by_domain: dict[str, list[dict[str, Any]]] = {k: [] for k, _ in MEMORY_DOMAINS}
            for r in open_cases:
                by_domain[classify_memory_domain(r)].append(r)
            domain_pools = [
                {
                    "key": k,
                    "label": lbl,
                    "count": len(by_domain[k]),
                    "threshold": DOMAIN_POOL_THRESHOLD,
                    "ready": len(by_domain[k]) >= DOMAIN_POOL_THRESHOLD,
                    "remaining": max(0, DOMAIN_POOL_THRESHOLD - len(by_domain[k])),
                    "sample_questions": [str(x.get("question") or "") for x in by_domain[k][:5]],
                }
                for k, lbl in MEMORY_DOMAINS
            ]
            return {
                "threshold": threshold,
                "domain_threshold": DOMAIN_POOL_THRESHOLD,
                "domain_pools": domain_pools,
                "auto_capture": bool(cfg.get("auto_capture", True)),
                "open_count": len(open_cases),
                "undiagnosed_count": len(undiag),
                "resolved_count": len(resolved),
                "total_count": len(rows),
                "diagnosing": self._diagnosing,
                "source_counts": src_counts,
                "bucket_counts": bucket_counts,
                "bucket_labels": _STAGE_LABELS,
                "diagnoses_count": len(diags),
                "latest_diagnosis": diags[0] if diags else None,
            }

    def set_case_status(self, case_id: str, *, resolved: bool) -> dict[str, Any] | None:
        with self._lock:
            rows = self.read_all()
            target = None
            for r in rows:
                if r.get("case_id") == case_id:
                    r["status"] = "resolved" if resolved else "open_golden_case"
                    r["updated_at"] = beijing_now_iso()
                    target = r
                    break
            if target is not None:
                self._write_all(rows)
            return target

    def diagnose(self, *, trigger: str = "manual", use_llm: bool = True, memory_domain: str = "") -> dict[str, Any]:
        with self._lock:
            if self._diagnosing:
                diags = self.read_diagnoses()
                return {"status": "already_running", "report": diags[0] if diags else None}
            self._diagnosing = True
            rows = self.read_all()
            open_cases = [r for r in rows if r.get("status") == "open_golden_case"]
            dom = str(memory_domain or "").strip().lower()
            if dom in ("preference", "task", "episodic", "semantic"):
                open_cases = [r for r in open_cases if classify_memory_domain(r) == dom]

        try:
            now = beijing_now_iso()
            if not open_cases:
                return {"status": "empty", "report": None}

            buckets: dict[str, list[dict[str, Any]]] = {}
            for c in open_cases:
                b = str(c.get("stage_bucket") or _classify_stage(c))
                buckets.setdefault(b, []).append(c)

            llm_result: dict[str, Any] | None = None
            llm = LLMHelper()
            if use_llm and llm.enabled:
                compact_cases = [
                    {
                        "question": c.get("question", ""),
                        "source": c.get("source", "human_down"),
                        "stage": _STAGE_LABELS.get(str(c.get("stage_bucket") or _classify_stage(c)), "其他"),
                        "observed_status": c.get("observed_status", ""),
                        "observed": str(c.get("observed_summary") or "")[:140],
                        "expected": str(c.get("expected_answer") or "")[:120],
                        "notes": str(c.get("notes") or "")[:100],
                        "hits": int(c.get("hit_count") or 1),
                    }
                    for c in open_cases[:30]
                ]
                body: dict[str, Any] = {
                    "model": llm.model,
                    "temperature": 0,
                    "max_tokens": 1200,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": _DIAG_PROMPT},
                        {"role": "user", "content": json.dumps({"open_cases": compact_cases}, ensure_ascii=False)},
                    ],
                }
                hint = f"{llm.api_base} {llm.model}".casefold()
                if "dashscope" in hint and "qwen3" in hint:
                    body["enable_thinking"] = False
                elif "deepseek" in hint:
                    body["thinking"] = {"type": "disabled"}
                try:
                    req = urllib.request.Request(
                        llm.api_base.rstrip("/") + "/chat/completions",
                        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                        headers={"Authorization": f"Bearer {llm.api_key}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=30.0) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    raw = str(data["choices"][0]["message"]["content"] or "").strip()
                    if raw.startswith("```") and raw.endswith("```"):
                        raw = "\n".join(raw.splitlines()[1:-1]).strip()
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict) and parsed.get("clusters"):
                        llm_result = parsed
                except Exception:
                    llm_result = None

            if llm_result is None:
                # Deterministic fallback when LLM is disabled or unreachable.
                clusters = []
                for b, items in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
                    clusters.append({
                        "cause": _STAGE_LABELS.get(b, b),
                        "count": len(items),
                        "why": f"共 {len(items)} 道错题集中在「{_STAGE_LABELS.get(b, b)}」环节。",
                        "general_fix": "请核查对应环节的检索别名、工具参数或通用提示词边界，避免单题硬编码。",
                        "sample_questions": [str(x.get("question") or "") for x in items[:3]],
                    })
                top_b = clusters[0]["cause"] if clusters else "暂无"
                llm_result = {
                    "headline": f"本批共 {len(open_cases)} 道待处理错题，最集中于「{top_b}」",
                    "clusters": clusters,
                    "priority_actions": [f"优先排查 {c['cause']}（{c['count']} 题）" for c in clusters[:3]],
                }

            report = {
                "diag_id": new_id("diag"),
                "created_at": now,
                "trigger": trigger,
                "open_cases_analyzed": len(open_cases),
                "case_ids": [c["case_id"] for c in open_cases],
                "bucket_counts": {k: len(v) for k, v in buckets.items()},
                "used_llm": llm_result is not None and use_llm and llm.enabled,
                "headline": str(llm_result.get("headline") or ""),
                "clusters": list(llm_result.get("clusters") or []),
                "priority_actions": list(llm_result.get("priority_actions") or []),
            }
            self._save_diagnosis(report)

            # Stamp analyzed cases so auto-trigger does not fire again until new cases arrive.
            analyzed_ids = set(report["case_ids"])
            with self._lock:
                latest_rows = self.read_all()
                for r in latest_rows:
                    if r.get("case_id") in analyzed_ids:
                        r["last_diagnosed_at"] = now
                self._write_all(latest_rows)

            return {"status": "completed", "report": report}
        finally:
            with self._lock:
                self._diagnosing = False

    def replay_open(
        self,
        ask_fn: Callable[[str, str], dict[str, Any]],
        *,
        limit: int = 20,
        auto_resolve: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            rows = self.read_all()
            open_cases = [r for r in rows if r.get("status") == "open_golden_case"][:limit]

        if not open_cases:
            return {"total": 0, "passed": 0, "still_failing": 0, "resolved_now": 0, "results": []}

        now = beijing_now_iso()
        results: list[dict[str, Any]] = []
        replay_by_id: dict[str, dict[str, Any]] = {}
        passed_n = 0
        resolved_n = 0

        for case in open_cases:
            cid = case["case_id"]
            sid = str(case.get("space_id") or "test_mega_all_domains")
            q = str(case.get("question") or "")
            expected = str(case.get("expected_answer") or "").strip()
            try:
                resp = ask_fn(sid, q)
                status = str(resp.get("status") or "insufficient")
                ans = str(resp.get("answer") or "")
                cits = resp.get("citations") or []
                tr = resp.get("trace") or {}
                r0 = (tr.get("retrievals") or [{}])[0]

                if expected:
                    # Check if meaningful terms from expected_answer appear in new answer, or if expected requests abstain.
                    if any(w in expected for w in ("拒答", "不知道", "不存在", "无记录", "abstain", "insufficient")):
                        passed = status == "insufficient"
                    else:
                        chunks = [t for t in re.split(r"[\s,，。、；;/|]+", expected) if len(t) >= 2]
                        if chunks:
                            hits = sum(1 for t in chunks if t.casefold() in ans.casefold())
                            passed = status in ("complete", "partial") and (hits >= max(1, (len(chunks) + 1) // 2))
                        else:
                            passed = status in ("complete", "partial") and expected.casefold() in ans.casefold()
                else:
                    passed = status in ("complete", "partial") and len(cits) > 0

                replay_meta = {
                    "replayed_at": now,
                    "passed": passed,
                    "status": status,
                    "answer": ans[:240],
                    "citations": len(cits),
                    "tool": tr.get("tool"),
                    "confidence_band": r0.get("confidence_band"),
                }
            except Exception as exc:
                passed = False
                replay_meta = {
                    "replayed_at": now,
                    "passed": False,
                    "status": "error",
                    "answer": f"重跑异常: {exc}",
                    "citations": 0,
                    "tool": None,
                    "confidence_band": None,
                }

            if passed:
                passed_n += 1
            replay_by_id[cid] = replay_meta
            results.append({"case_id": cid, "space_id": sid, "question": q, "expected_answer": expected, **replay_meta})

        with self._lock:
            latest_rows = self.read_all()
            for r in latest_rows:
                cid = r.get("case_id")
                if cid in replay_by_id:
                    r["last_replay"] = replay_by_id[cid]
                    if auto_resolve and replay_by_id[cid]["passed"]:
                        r["status"] = "resolved"
                        r["resolved_at"] = now
                        resolved_n += 1
            self._write_all(latest_rows)

        return {
            "total": len(results),
            "passed": passed_n,
            "still_failing": len(results) - passed_n,
            "resolved_now": resolved_n,
            "results": results,
        }
