"""300-question Task Stress Benchmark runner against live Memory API (`test_mega_all_domains`).

Usage:
  python eval/eval_task_suite.py --seed-only
  python eval/eval_task_suite.py --eval-only --workers 6
  python eval/eval_task_suite.py --workers 6
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from eval.task_stress_cases import EVAL_CASES
from eval.task_stress_data import (
    CHATTER_DECOY_NOTES,
    EVOLVED_TASKS,
    OTHER_PEOPLE_TASKS,
    PREFIX_MEM,
    PREFIX_NOTE,
    SPACE_ID,
    USER_CANCELLED_TASKS,
    USER_COMPLETED_TASKS,
    USER_TODO_TASKS,
)
from memory.models import new_id
from memory.pg_evidence_engine import normalize_content
from memory.pg_evidence_store import (
    EvidenceRef,
    MemoryCardView,
    PostgresEvidenceStore,
    RawNoteRecord,
    _as_dt,
    mapping_to_card,
    mapping_to_note,
)
from memory.pg_hybrid_retrieval import PostgresHybridRetriever
from memory.preference_themes import list_non_user_memories
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker


def seed_tasks(store: PostgresEvidenceStore) -> dict[str, int]:
    """Idempotently append task300_* records into test_mega_all_domains without touching existing notes."""
    with store.engine.begin() as conn:
        conn.execute(text("DELETE FROM memory_vectors WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_version_sources WHERE version_id IN (SELECT id FROM memory_versions WHERE memory_id LIKE :p)"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_sources WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_versions WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memories WHERE space_id = :sid AND id LIKE :p"), {"sid": SPACE_ID, "p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM note_embeddings WHERE note_id LIKE :p"), {"p": PREFIX_NOTE + "%"})
        conn.execute(text("DELETE FROM notes WHERE space_id = :sid AND id LIKE :p"), {"sid": SPACE_ID, "p": PREFIX_NOTE + "%"})
        base_seq = int(conn.execute(text("SELECT COALESCE(MAX(sequence_no), 0) FROM notes WHERE space_id = :sid"), {"sid": SPACE_ID}).scalar() or 0)

    base_dt = datetime(2026, 12, 26, 9, 0, 0)
    note_objs: list[RawNoteRecord] = []
    mem_rows: list[tuple[MemoryCardView, list[tuple[int, str, str, dict[str, Any], list[EvidenceRef], str]]]] = []
    seq = base_seq
    step = 0

    def add_task(key: str, content: str, title: str, payload: dict[str, Any], locked: bool = False):
        nonlocal seq, step
        seq += 1
        step += 1
        ts = (base_dt + timedelta(hours=step)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid = f"{PREFIX_NOTE}{key}"
        mid = f"{PREFIX_MEM}{key}"
        note_objs.append(RawNoteRecord(
            note_id=nid, space_id=SPACE_ID, content=content, user_id="owner",
            event_time=ts, created_at=ts, updated_at=ts, sequence_no=seq, revision=1,
        ))
        ev = EvidenceRef(note_id=nid, note_revision=1, quote=content)
        full_payload = {"subject": payload.get("assignee", "user"), **payload}
        card = MemoryCardView(
            memory_id=mid, space_id=SPACE_ID, memory_type="task",
            canonical_key=f"task:task300:{key}", title=title, summary=content,
            payload=full_payload, status="active", task_status=full_payload.get("task_status", "todo"),
            version=1, user_locked=locked, assertion_kind="stated",
            event_time=ts, created_at=ts, updated_at=ts,
            evidences=(ev,),
            scope={"owner_id": "owner", "access_scope": "owner", "payload": full_payload, "current_source_note_id": nid},
        )
        mem_rows.append((card, [(1, title, content, full_payload, [ev], "seed_task300")]))

    for key, content, title, payload, locked in USER_TODO_TASKS:
        add_task(key, content, title, payload, locked)
    for key, content, title, payload in USER_COMPLETED_TASKS:
        add_task(key, content, title, payload)
    for key, content, title, payload in USER_CANCELLED_TASKS:
        add_task(key, content, title, payload)
    for key, content, title, payload in OTHER_PEOPLE_TASKS:
        add_task(key, content, title, payload)

    # 4 evolved tasks (v1 -> v2)
    for key, title, v1_text, v1_payload, v2_text, v2_payload in EVOLVED_TASKS:
        seq += 1
        step += 1
        t1 = (base_dt + timedelta(hours=step)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid1 = f"{PREFIX_NOTE}{key}_v1"
        note_objs.append(RawNoteRecord(
            note_id=nid1, space_id=SPACE_ID, content=v1_text, user_id="owner",
            event_time=t1, created_at=t1, updated_at=t1, sequence_no=seq, revision=1,
        ))
        seq += 1
        step += 1
        t2 = (base_dt + timedelta(hours=step + 24)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid2 = f"{PREFIX_NOTE}{key}_v2"
        note_objs.append(RawNoteRecord(
            note_id=nid2, space_id=SPACE_ID, content=v2_text, user_id="owner",
            event_time=t2, created_at=t2, updated_at=t2, sequence_no=seq, revision=1,
        ))
        mid = f"{PREFIX_MEM}{key}"
        p1 = {"subject": "user", **v1_payload}
        p2 = {"subject": "user", **v2_payload, "previous_values": [v1_text]}
        ev1 = EvidenceRef(note_id=nid1, note_revision=1, quote=v1_text)
        ev2 = EvidenceRef(note_id=nid2, note_revision=1, quote=v2_text)
        card = MemoryCardView(
            memory_id=mid, space_id=SPACE_ID, memory_type="task",
            canonical_key=f"task:task300:{key}", title=title, summary=v2_text,
            payload=p2, status="active", task_status=p2.get("task_status", "todo"),
            version=2, assertion_kind="stated",
            event_time=t2, created_at=t1, updated_at=t2,
            evidences=(ev1, ev2),
            scope={"owner_id": "owner", "access_scope": "owner", "payload": p2, "current_source_note_id": nid2},
        )
        mem_rows.append((card, [
            (1, title, v1_text, p1, [ev1], "seed_task300_v1"),
            (2, title, v2_text, p2, [ev2], "task_updated_v2"),
        ]))

    # 6 idle-chatter decoy notes (no task card!)
    for key, content in CHATTER_DECOY_NOTES:
        seq += 1
        step += 1
        ts = (base_dt + timedelta(hours=step)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid = f"{PREFIX_NOTE}{key}"
        note_objs.append(RawNoteRecord(
            note_id=nid, space_id=SPACE_ID, content=content, user_id="owner",
            event_time=ts, created_at=ts, updated_at=ts, sequence_no=seq, revision=1,
        ))

    note_vecs = store.embedder.embed_batch([n.visible_content() for n in note_objs], is_query=False)
    card_vecs = store.embedder.embed_batch([c.searchable_text() for c, _ in mem_rows], is_query=False)

    with store.engine.begin() as conn:
        store.ensure_space(conn, SPACE_ID)
        for n, v in zip(note_objs, note_vecs):
            conn.execute(
                text("""
                    INSERT INTO notes(
                        id, message_id, tenant_id, space_id, created_at, title, note_type, summary, text,
                        metadata_json, enrichment_status, enrichment_attempts, sensitivity, revision, sequence_no, user_id,
                        source_type, is_forgotten, forgotten_spans_json, event_time, updated_at, fts_tokens
                    ) VALUES (
                        :nid, :nid, :tid, :sid, :cdt, :title, 'note', :sum, :txt,
                        '{}'::jsonb, 'ready', 0, 'normal', :rev, :seq, :uid,
                        'eval_task300', FALSE, '[]'::jsonb, :edt, :udt, ''
                    )
                """),
                {
                    "nid": n.note_id, "tid": store.tenant_id, "sid": SPACE_ID,
                    "cdt": _as_dt(n.created_at), "title": n.content[:40], "sum": n.content[:160],
                    "txt": n.content, "rev": n.revision, "seq": n.sequence_no, "uid": n.user_id,
                    "edt": _as_dt(n.event_time), "udt": _as_dt(n.updated_at),
                },
            )
            inserted = mapping_to_note(conn.execute(text("SELECT * FROM notes WHERE id = :nid"), {"nid": n.note_id}).mappings().one())
            store.sync_note_indexes(conn, inserted, vector=v)

        for (c, versions), vec in zip(mem_rows, card_vecs):
            subj = str(c.payload.get("assignee") or "user")
            conn.execute(
                text("""
                    INSERT INTO memories(
                        id, tenant_id, space_id, memory_type, content, normalized_content, importance, confidence,
                        status, task_status, subject, predicate, object_value, memory_key, memory_key_version,
                        polarity, scope_json, valid_from, valid_until, last_confirmed_at,
                        created_at, updated_at, last_accessed_at, access_count, current_version,
                        title, event_time, user_locked, assertion_kind, permalink, tags_json
                    ) VALUES (
                        :mid, :tid, :sid, 'task', :sum, :norm, 0.8, 0.95,
                        'active', :tstatus, :subj, 'task', :obj, :mkey, 'merged-v1',
                        NULL, CAST(:scope AS jsonb), :edt, NULL, :udt,
                        :cdt, :udt, NULL, 0, :ver,
                        :title, :edt, :locked, 'stated', '', '[]'::jsonb
                    )
                """),
                {
                    "mid": c.memory_id, "tid": store.tenant_id, "sid": SPACE_ID,
                    "sum": c.summary, "norm": normalize_content(c.summary),
                    "tstatus": c.task_status, "subj": subj, "obj": c.title,
                    "mkey": c.canonical_key, "scope": json.dumps(c.scope, ensure_ascii=False),
                    "edt": _as_dt(c.event_time), "cdt": _as_dt(c.created_at), "udt": _as_dt(c.updated_at),
                    "ver": c.version, "title": c.title, "locked": c.user_locked,
                },
            )
            for ev in c.evidences:
                conn.execute(
                    text(
                        "INSERT INTO memory_sources(memory_id, note_id, relation, created_at, note_revision, quote) "
                        "VALUES (:mid, :nid, 'supported_by', :cdt, :nrev, :quote) ON CONFLICT DO NOTHING"
                    ),
                    {"mid": c.memory_id, "nid": ev.note_id, "cdt": _as_dt(c.created_at), "nrev": ev.note_revision, "quote": ev.quote},
                )
            for ver_no, vtitle, vsum, vpayload, vevs, vreason in versions:
                vid = new_id("ver")
                ev_dicts = [e.to_dict() for e in vevs]
                src_nid = vevs[-1].note_id if vevs else None
                conn.execute(
                    text("""
                        INSERT INTO memory_versions(
                            id, memory_id, version, content, status, task_status, confidence, importance,
                            valid_from, valid_until, reason, source_note_id, created_at,
                            title, payload_json, assertion_kind, actor_id, origin, evidences_json
                        ) VALUES (
                            :vid, :mid, :ver, :sum, 'active', :tstatus, 0.95, 0.8,
                            :cdt, NULL, :reason, :src_nid, :cdt,
                            :title, CAST(:pjson AS jsonb), 'stated', 'owner', 'eval_task300', CAST(:ejson AS jsonb)
                        )
                    """),
                    {
                        "vid": vid, "mid": c.memory_id, "ver": ver_no, "sum": vsum,
                        "tstatus": vpayload.get("task_status"), "cdt": _as_dt(c.updated_at if ver_no > 1 else c.created_at),
                        "reason": vreason, "src_nid": src_nid, "title": vtitle,
                        "pjson": json.dumps(vpayload, ensure_ascii=False),
                        "ejson": json.dumps(ev_dicts, ensure_ascii=False),
                    },
                )
                for ev in vevs:
                    conn.execute(
                        text("INSERT INTO memory_version_sources(version_id, note_id, created_at) VALUES (:vid, :nid, :cdt) ON CONFLICT DO NOTHING"),
                        {"vid": vid, "nid": ev.note_id, "cdt": _as_dt(c.updated_at if ver_no > 1 else c.created_at)},
                    )
            card_row = mapping_to_card(conn, conn.execute(text("SELECT * FROM memories WHERE id = :mid"), {"mid": c.memory_id}).mappings().one())
            store.sync_memory_indexes(conn, card_row, vector=vec)

        total_notes = int(conn.execute(text("SELECT count(*) FROM notes WHERE space_id = :sid AND NOT is_forgotten"), {"sid": SPACE_ID}).scalar() or 0)
        total_mems = int(conn.execute(text("SELECT count(*) FROM memories WHERE space_id = :sid AND status = 'active'"), {"sid": SPACE_ID}).scalar() or 0)

    print(f"Appended task300 into {SPACE_ID}: +{len(note_objs)} notes, +{len(mem_rows)} task memories -> TOTAL now {total_notes} notes, {total_mems} active memories.")
    return {"added_notes": len(note_objs), "added_memories": len(mem_rows), "total_notes": total_notes, "total_memories": total_mems}


def run_task_audits(store: PostgresEvidenceStore, ret: PostgresHybridRetriever) -> dict[str, Any]:
    print("\n=== Task Audit 1: User Todo Quadrants & Status Distribution ===")
    user_todos, total_todos = ret.query_tasks(SPACE_ID, task_status="todo", subjects={"user"}, limit=200)
    user_done, total_done = ret.query_tasks(SPACE_ID, task_status="done", close_reason="completed", subjects={"user"}, limit=200)
    user_cancel, total_cancel = ret.query_tasks(SPACE_ID, task_status="done", close_reason="cancelled", subjects={"user"}, limit=200)
    by_q = Counter(t["payload"]["quadrant"] for t in user_todos)
    print(f"  User todos: {total_todos} | by quadrant: {dict(by_q)}")
    print(f"  User completed: {total_done} | User cancelled: {total_cancel}")

    print("\n=== Task Audit 2: Non-User Task Detection ===")
    nu = list_non_user_memories(store, SPACE_ID)
    new_nu = [m for m in nu["items"] if m["memory_id"].startswith(PREFIX_MEM)]
    fps = [m for m in new_nu if "_other_t" not in m["memory_id"]]
    print(f"  New task300 non-user flagged: {len(new_nu)} (expected 10) | false positives: {len(fps)}")
    for fp in fps[:5]:
        print("    FP:", fp["memory_id"], fp["subject_label"], fp["title"])

    return {
        "user_todos": total_todos,
        "quadrants": dict(by_q),
        "user_completed": total_done,
        "user_cancelled": total_cancel,
        "non_user_tasks_flagged": len(new_nu),
        "false_positives": len(fps),
    }


def _eval_one(api_base: str, token: str, idx: int, case) -> dict[str, Any]:
    cat, q, exp_status, must_groups, must_not = case
    t0 = time.perf_counter()
    req = urllib.request.Request(
        api_base.rstrip("/") + "/api/ask/agent",
        data=json.dumps({"space_id": SPACE_ID, "question": q}, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    res: dict[str, Any] = {}
    http_ok = False
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=28) as r:
                res = json.loads(r.read().decode())
            http_ok = True
            break
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 503) and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            res = {"status": f"HTTP_{exc.code}:{body[:120]}", "answer": "", "citations": [], "trace": {}}
            break
        except Exception as exc:
            if attempt < 2:
                time.sleep(1.0)
                continue
            res = {"status": f"ERROR:{exc}", "answer": "", "citations": [], "trace": {}}
            break

    dt = round((time.perf_counter() - t0) * 1000)
    status = str(res.get("status") or "")
    ans = str(res.get("answer") or "")

    reasons = []
    if not http_ok:
        reasons.append(status)
    elif exp_status == "complete" and status not in ("complete", "partial"):
        reasons.append(f"status={status} (expected complete)")
    elif exp_status == "insufficient" and status != "insufficient":
        reasons.append(f"status={status} (expected insufficient, answer={ans[:70]!r})")

    for grp in must_groups:
        if not any(kw in ans for kw in grp):
            reasons.append(f"missing {grp}")
    for bad in must_not:
        if bad in ans:
            reasons.append(f"leaked {bad!r}")

    return {
        "idx": idx, "category": cat, "question": q, "passed": len(reasons) == 0,
        "status": status, "ms": dt, "citations": len(res.get("citations") or []),
        "tool": (res.get("trace") or {}).get("tool"),
        "tool_args": (res.get("trace") or {}).get("tool_args"),
        "reasons": reasons, "answer": ans,
    }


def run_benchmark(api_base: str, token: str, workers: int = 6) -> dict[str, Any]:
    total = len(EVAL_CASES)
    print(f"\n=== Live 300-Question Task Benchmark (workers={workers}) ===")
    t_all = time.perf_counter()
    results: list[dict[str, Any]] = [{}] * total
    done = 0
    pass_so_far = 0

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_eval_one, api_base, token, i + 1, case): i for i, case in enumerate(EVAL_CASES)}
        for fut in as_completed(futs):
            i = futs[fut]
            rec = fut.result()
            results[i] = rec
            done += 1
            if rec["passed"]:
                pass_so_far += 1
            if done % 30 == 0 or done == total:
                elapsed = time.perf_counter() - t_all
                print(f"  Progress: {done:3d}/{total} | pass={pass_so_far}/{done} ({100.0*pass_so_far/done:.1f}%) | elapsed={elapsed:.1f}s", flush=True)

    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r)

    print("\n=== Scorecard by Category ===")
    summary_cats = {}
    for cat, items in by_cat.items():
        p = sum(1 for x in items if x["passed"])
        avg_ms = round(sum(x["ms"] for x in items) / max(1, len(items)))
        summary_cats[cat] = {"passed": p, "total": len(items), "rate": round(100.0 * p / len(items), 1), "avg_ms": avg_ms}
        print(f"  {cat:<10} : {p:2d} / {len(items):2d} ({100.0*p/len(items):5.1f}%) | avg {avg_ms}ms")

    passed_n = sum(1 for r in results if r["passed"])
    failures = [r for r in results if not r["passed"]]
    print(f"\nTOTAL: {passed_n} / {total} ({100.0 * passed_n / total:.1f}%) in {time.perf_counter()-t_all:.1f}s")
    if failures:
        print(f"\n=== Failure Sample ({len(failures)} total, showing up to 25) ===")
        for f in failures[:25]:
            print(f"  #{f['idx']:03d} [{f['category']}] Q={f['question']} | reasons={f['reasons']} | tool={f['tool']} | A={f['answer'].replace(chr(10),' / ')[:120]!r}")

    return {
        "passed": passed_n, "total": total, "pass_rate": round(100.0 * passed_n / total, 2),
        "elapsed_s": round(time.perf_counter() - t_all, 1),
        "by_category": summary_cats, "failures_count": len(failures), "cases": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-only", action="store_true")
    parser.add_argument("--eval-only", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--api", default="http://127.0.0.1:18080")
    args = parser.parse_args()

    store = PostgresEvidenceStore(
        os.environ["DATABASE_URL"],
        embedder=PluggableEmbedder(embed_url=os.environ["TRACETODO_EMBED_URL"]),
        reranker=PluggableReranker(rerank_url=os.environ["TRACETODO_RERANK_URL"]),
    )
    ret = PostgresHybridRetriever(store, reranker=store.reranker)

    if not args.eval_only:
        seed_tasks(store)
    audits = run_task_audits(store, ret)
    if args.seed_only:
        return

    token = os.getenv("M9_OWNER_TOKEN", "tracetodo-local")
    qa = run_benchmark(args.api, token, workers=args.workers)
    out_path = ROOT / "eval" / "results" / "task_stress_300_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"audits": audits, "qa": qa}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full 300-case task report -> {out_path}")


if __name__ == "__main__":
    main()
