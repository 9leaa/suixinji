"""300-question Preference Stress Benchmark runner against live Memory API.

Usage:
  python eval/eval_preference_suite.py --seed-only
  python eval/eval_preference_suite.py --eval-only --workers 6
  python eval/eval_preference_suite.py --workers 6
"""

from __future__ import annotations

import argparse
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

from eval.pref_stress_cases import EVAL_CASES
from eval.pref_stress_data import (
    EVOLVED_PREFERENCES,
    MIXED_NOTES,
    NON_USER_DISTRACTORS,
    STRONG_RELEVANCE,
    USER_PREFERENCES,
)

SPACE_ID = "test_mega_all_domains"
PREFIX_NOTE = "pref300_note_"
PREFIX_MEM = "pref300_mem_"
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
from memory.preference_themes import (
    PreferenceThemeOrganizer,
    active_user_preferences,
    list_non_user_memories,
)
from memory.qa_tools import ReadTools
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker


def seed_space(store: PostgresEvidenceStore) -> dict[str, int]:
    """Append pref300_* notes/memories directly into test_mega_all_domains without touching existing 802 notes."""
    with store.engine.begin() as conn:
        # Clean ONLY previous pref300_* rows (idempotent re-seed); preserve all original 802 notes & 502 memories.
        conn.execute(text("DELETE FROM memory_vectors WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_version_sources WHERE version_id IN (SELECT id FROM memory_versions WHERE memory_id LIKE :p)"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_sources WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memory_versions WHERE memory_id LIKE :p"), {"p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM memories WHERE space_id = :sid AND id LIKE :p"), {"sid": SPACE_ID, "p": PREFIX_MEM + "%"})
        conn.execute(text("DELETE FROM note_embeddings WHERE note_id LIKE :p"), {"p": PREFIX_NOTE + "%"})
        conn.execute(text("DELETE FROM notes WHERE space_id = :sid AND id LIKE :p"), {"sid": SPACE_ID, "p": PREFIX_NOTE + "%"})
        conn.execute(text("DELETE FROM semantic_profile_projections WHERE space_id = :sid"), {"sid": SPACE_ID})
        base_seq = int(conn.execute(text("SELECT COALESCE(MAX(sequence_no), 0) FROM notes WHERE space_id = :sid"), {"sid": SPACE_ID}).scalar() or 0)

    base_dt = datetime(2026, 11, 20, 10, 0, 0)
    note_objs: list[RawNoteRecord] = []
    # Each memory row + its list of version snapshots
    mem_rows: list[tuple[MemoryCardView, list[tuple[int, str, str, dict[str, Any], list[EvidenceRef], str]]]] = []
    seq = base_seq
    day_offset = 0

    def add_group(entries):
        nonlocal seq, day_offset
        for key, content, specs in entries:
            seq += 1
            day_offset += 1
            ev_time = (base_dt + timedelta(hours=day_offset * 6)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
            nid = f"{PREFIX_NOTE}{key}"
            note_objs.append(RawNoteRecord(
                note_id=nid, space_id=SPACE_ID, content=content, user_id="owner",
                event_time=ev_time, created_at=ev_time, updated_at=ev_time, sequence_no=seq, revision=1,
            ))
            for j, (mtype, title, summary, subj, payload_extra, q_override) in enumerate(specs):
                mid = f"{PREFIX_MEM}{key}_{j}"
                quote = q_override or content
                payload = {"subject": subj, **payload_extra}
                ev = EvidenceRef(note_id=nid, note_revision=1, quote=quote)
                card = MemoryCardView(
                    memory_id=mid, space_id=SPACE_ID, memory_type=mtype,
                    canonical_key=f"{mtype}:pref300:{key}:{j}", title=title, summary=summary,
                    payload=payload, status="active",
                    task_status=payload.get("task_status") if mtype == "task" else None,
                    version=1, assertion_kind="stated",
                    event_time=ev_time, created_at=ev_time, updated_at=ev_time,
                    evidences=(ev,),
                    scope={"owner_id": "owner", "access_scope": "owner", "payload": payload, "current_source_note_id": nid},
                )
                mem_rows.append((card, [(1, title, summary, payload, [ev], "seed_pref300")]))

    add_group(USER_PREFERENCES)
    add_group(MIXED_NOTES)
    add_group(STRONG_RELEVANCE)
    add_group(NON_USER_DISTRACTORS)

    # Add 4 evolved preference pairs (v1 note -> v2 note, version 1 -> version 2)
    for key, v1_text, v2_text, title, target, v2_conds, v2_excs in EVOLVED_PREFERENCES:
        seq += 1
        day_offset += 1
        t1 = (base_dt + timedelta(hours=day_offset * 6)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid1 = f"{PREFIX_NOTE}{key}_v1"
        note_objs.append(RawNoteRecord(
            note_id=nid1, space_id=SPACE_ID, content=v1_text, user_id="owner",
            event_time=t1, created_at=t1, updated_at=t1, sequence_no=seq, revision=1,
        ))

        seq += 1
        t2 = (base_dt + timedelta(hours=day_offset * 6 + 72)).strftime("%Y-%m-%dT%H:%M:%S+08:00")
        nid2 = f"{PREFIX_NOTE}{key}_v2"
        note_objs.append(RawNoteRecord(
            note_id=nid2, space_id=SPACE_ID, content=v2_text, user_id="owner",
            event_time=t2, created_at=t2, updated_at=t2, sequence_no=seq, revision=1,
        ))

        mid = f"{PREFIX_MEM}{key}"
        p1 = {"subject": "user", "target": target}
        p2 = {"subject": "user", "target": target, "conditions": v2_conds, "exceptions": v2_excs, "previous_values": [v1_text]}
        ev1 = EvidenceRef(note_id=nid1, note_revision=1, quote=v1_text)
        ev2 = EvidenceRef(note_id=nid2, note_revision=1, quote=v2_text)
        card = MemoryCardView(
            memory_id=mid, space_id=SPACE_ID, memory_type="preference",
            canonical_key=f"preference:pref300:{key}", title=title, summary=v2_text,
            payload=p2, status="active", version=2, assertion_kind="stated",
            event_time=t2, created_at=t1, updated_at=t2,
            evidences=(ev1, ev2),
            scope={"owner_id": "owner", "access_scope": "owner", "payload": p2, "current_source_note_id": nid2},
        )
        mem_rows.append((
            card,
            [
                (1, title, v1_text, p1, [ev1], "seed_pref300_v1"),
                (2, title, v2_text, p2, [ev2], "preference_updated_v2"),
            ],
        ))

    # Batch-encode vectors via 4090 GPU server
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
                        'eval_pref300', FALSE, '[]'::jsonb, :edt, :udt, ''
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
            subj = str(c.payload.get("assignee") if c.memory_type == "task" else c.payload.get("subject") or "user")
            pred = str(c.payload.get("predicate") or c.memory_type)
            obj_val = str(c.payload.get("value") or c.payload.get("target") or c.title)
            conn.execute(
                text("""
                    INSERT INTO memories(
                        id, tenant_id, space_id, memory_type, content, normalized_content, importance, confidence,
                        status, task_status, subject, predicate, object_value, memory_key, memory_key_version,
                        polarity, scope_json, valid_from, valid_until, last_confirmed_at,
                        created_at, updated_at, last_accessed_at, access_count, current_version,
                        title, event_time, user_locked, assertion_kind, permalink, tags_json
                    ) VALUES (
                        :mid, :tid, :sid, :mtype, :sum, :norm, 0.75, 0.95,
                        :status, :tstatus, :subj, :pred, :obj, :mkey, 'merged-v1',
                        NULL, CAST(:scope AS jsonb), :edt, NULL, :udt,
                        :cdt, :udt, NULL, 0, :ver,
                        :title, :edt, FALSE, :akind, '', '[]'::jsonb
                    )
                """),
                {
                    "mid": c.memory_id, "tid": store.tenant_id, "sid": SPACE_ID,
                    "mtype": c.memory_type, "sum": c.summary, "norm": normalize_content(c.summary),
                    "status": c.status, "tstatus": c.task_status, "subj": subj, "pred": pred, "obj": obj_val,
                    "mkey": c.canonical_key, "scope": json.dumps(c.scope, ensure_ascii=False),
                    "edt": _as_dt(c.event_time), "cdt": _as_dt(c.created_at), "udt": _as_dt(c.updated_at),
                    "ver": c.version, "title": c.title, "akind": c.assertion_kind,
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
                            :vid, :mid, :ver, :sum, 'active', :tstatus, 0.95, 0.75,
                            :cdt, NULL, :reason, :src_nid, :cdt,
                            :title, CAST(:pjson AS jsonb), 'stated', 'owner', 'eval_pref300', CAST(:ejson AS jsonb)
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

    print(f"Appended into {SPACE_ID}: +{len(note_objs)} notes, +{len(mem_rows)} memories -> TOTAL now {total_notes} notes, {total_mems} active memories.")
    return {"added_notes": len(note_objs), "added_memories": len(mem_rows), "total_notes": total_notes, "total_memories": total_mems}


def run_component_audits(store: PostgresEvidenceStore, ret: PostgresHybridRetriever, *, force_consolidate: bool = True) -> dict[str, Any]:
    print("\n=== Audit 1: Non-User Detection & Isolation (in test_mega_all_domains) ===")
    prefs = active_user_preferences(store, SPACE_ID)
    nu = list_non_user_memories(store, SPACE_ID)
    new_prefs = [c for c in prefs if c.memory_id.startswith(PREFIX_MEM)]
    new_nu = [m for m in nu["items"] if m["memory_id"].startswith(PREFIX_MEM)]
    expected_new_user_prefs = 72  # 60 base + 4 evolved + 8 mixed user halves
    expected_new_non_user = 28    # 20 pure distractors + 8 mixed third-party halves
    false_positives = [
        m for m in new_nu
        if "_rel" in m["memory_id"]
        or (not any(tag in m["memory_id"] for tag in ("_other", "_mix1_1", "_mix2_1", "_mix3_1", "_mix4_1", "_mix5_1", "_mix6_1", "_mix7_1", "_mix8_1")))
    ]
    print(f"  Total active user preferences in {SPACE_ID}: {len(prefs)} (new pref300={len(new_prefs)}, expected {expected_new_user_prefs})")
    print(f"  Total flagged non-user cards: {nu['pending_count']} (new pref300={len(new_nu)}, expected {expected_new_non_user})")
    print(f"  False positives on new personal/strong-relevance cards: {len(false_positives)}")
    for fp in false_positives[:5]:
        print("    FP:", fp["memory_id"], fp["subject_label"], fp["title"])

    print(f"\n=== Audit 2: Dynamic Theme Consolidation ({len(prefs)} User Preferences) ===")
    t0 = time.perf_counter()
    org = PreferenceThemeOrganizer(store)
    proj = org.consolidate(SPACE_ID, force=force_consolidate, trigger="stress300")
    dt_ms = round((time.perf_counter() - t0) * 1000)
    covered_ids = {mid for th in proj["themes"] for it in th["items"] for mid in it["memory_ids"]}
    print(f"  Consolidated in {dt_ms}ms | themes={len(proj['themes'])} | dynamic={proj['dynamic_themes']}")
    print(f"  Coverage: {len(covered_ids)} / {len(prefs)} (0% drop={len(covered_ids) == len(prefs)})")
    for th in proj["themes"]:
        tag = "[动态]" if th["is_dynamic"] else "[预设]"
        print(f"    {tag} {th['theme']} ({th['count']}条)")

    print("\n=== Audit 3: Stage-1 Raw-Note Conditional Subject Exclusion ===")
    tools = ReadTools(ret, SPACE_ID)
    stage1_checks = []
    for q, banned_substrs, must_have in [
        ("空调开几度", ["18度", "厚棉被"], "26度"),
        ("吃火锅选什么锅底", ["重辣", "牛油"], "清汤"),
        ("吃面条加不加葱花", ["油泼辣子"], "香菜"),
        ("坐飞机选什么座位", ["靠窗"], "走道"),
        ("拍风景带定焦还是变焦", ["大三元"], "定焦"),
        ("周末看电影选什么场", [], "原声字幕"),
        ("买机械键盘选什么轴", [], "静音红轴"),
    ]:
        b = tools.search(q, initial=True)
        top_texts = [p.note.visible_content() for p in b.items[:5]]
        leaked = [t for t in top_texts if any(bad in t for bad in banned_substrs)]
        has_target = any(must_have in t for t in top_texts)
        ok = (not leaked) and has_target
        stage1_checks.append({"query": q, "ok": ok, "leaked": leaked, "top1": top_texts[0] if top_texts else ""})
        print(f"  [{'PASS' if ok else 'FAIL'}] Stage1({q!r}) top1={(top_texts[0] if top_texts else '')[:42]!r} | leaked={len(leaked)}")

    return {
        "user_prefs_count": len(prefs),
        "new_user_prefs_ok": len(new_prefs) == expected_new_user_prefs,
        "non_user_count": nu["pending_count"],
        "new_non_user_ok": len(new_nu) == expected_new_non_user and len(false_positives) == 0,
        "false_positives": len(false_positives),
        "consolidation_ok": len(covered_ids) == len(prefs) and len(proj["dynamic_themes"]) >= 5,
        "coverage": [len(covered_ids), len(prefs)],
        "themes": [{"theme": t["theme"], "is_dynamic": t["is_dynamic"], "count": t["count"]} for t in proj["themes"]],
        "consolidation_ms": dt_ms,
        "stage1_ok": all(c["ok"] for c in stage1_checks),
        "stage1_checks": stage1_checks,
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
            with urllib.request.urlopen(req, timeout=25) as r:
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
        "idx": idx,
        "category": cat,
        "question": q,
        "passed": len(reasons) == 0,
        "status": status,
        "ms": dt,
        "citations": len(res.get("citations") or []),
        "tool": (res.get("trace") or {}).get("tool"),
        "tool_args": (res.get("trace") or {}).get("tool_args"),
        "reasons": reasons,
        "answer": ans,
    }


def run_qa_benchmark(api_base: str, token: str, workers: int = 6) -> dict[str, Any]:
    total = len(EVAL_CASES)
    print(f"\n=== Audit 4: Live 300-Question Preference Benchmark (workers={workers}) ===")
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
            print(f"  #{f['idx']:03d} [{f['category']}] Q={f['question']} | reasons={f['reasons']} | tool={f['tool']} | A={f['answer'].replace(chr(10),' / ')[:110]!r}")

    return {
        "passed": passed_n,
        "total": total,
        "pass_rate": round(100.0 * passed_n / total, 2),
        "elapsed_s": round(time.perf_counter() - t_all, 1),
        "by_category": summary_cats,
        "failures_count": len(failures),
        "cases": results,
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
        seed_space(store)
    audits = run_component_audits(store, ret, force_consolidate=not args.eval_only)
    if args.seed_only:
        return

    token = os.getenv("M9_OWNER_TOKEN", "tracetodo-local")
    qa = run_qa_benchmark(args.api, token, workers=args.workers)
    out_path = ROOT / "eval" / "results" / "pref_stress_300_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"audits": audits, "qa": qa}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full 300-case report -> {out_path}")


if __name__ == "__main__":
    main()
