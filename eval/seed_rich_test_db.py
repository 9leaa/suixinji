"""Seed a rich, multi-space persistent PostgreSQL test database for manual testing & live data flywheel experiments.

Loads realistic multi-domain Chinese spaces (notes, versioned memories, preferences, 4-quadrant tasks,
and hard distractors) into PostgreSQL + pgvector, plus a combined `mega_sandbox` space with all records,
and writes a lightweight catalog JSON for the frontend Space Switcher & Recommended Test Prompts.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory.pg_evidence_engine import PostgresMergedMemoryEngine
from memory.pg_evidence_store import PostgresEvidenceStore
from memory.semantic_embedder import PluggableEmbedder, PluggableReranker

DOMAIN_LABELS = {
    "thesis": "🎓 论文与实验空间",
    "internship": "💼 实习与求职空间",
    "fitness": "🏃 健身与作息空间",
    "language": "🗣️ 语言学习空间",
    "family": "🏠 家庭聚餐与生活空间",
    "oncall": "🚨 线上值班与故障空间",
    "travel": "✈️ 出差与旅行规划空间",
    "finance": "💰 财务账单与报销空间",
    "health": "🩺 健康体检与就医空间",
    "hobby": "🎸 兴趣爱好与阅读空间",
}


def _pretty_space_label(space_id: str) -> str:
    low = space_id.lower()
    for k, v in DOMAIN_LABELS.items():
        if k in low:
            return v
    return f"📁 测试空间 · {space_id}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed persistent rich multi-space PostgreSQL test DB.")
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--pg-url", default=os.getenv("TRACETODO_EVAL_PG_URL") or "postgresql+psycopg://suixinji:suixinji_eval_pw@127.0.0.1:5439/suixinji_eval")
    parser.add_argument("--embed-url", default=os.getenv("TRACETODO_EMBED_URL") or "")
    parser.add_argument("--catalog-out", type=Path, default=ROOT / "docs/reports/flywheel/sandbox_catalog.json")
    args = parser.parse_args()

    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    embedder = PluggableEmbedder(embed_url=args.embed_url) if args.embed_url else None
    reranker = PluggableReranker(rerank_url=args.embed_url) if args.embed_url else None
    store = PostgresEvidenceStore(args.pg_url, embedder=embedder, reranker=reranker)
    engine = PostgresMergedMemoryEngine(store)

    qs_by_space: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for q in data.get("questions") or []:
        qs_by_space[str(q["space_id"])].append({
            "question_id": q["question_id"],
            "question": q["question"],
            "category": q["category"],
            "route": q["route"],
            "split": q["split"],
            "answerable": bool(q.get("answerable", True)),
            "as_of": q.get("as_of", ""),
            "gold": q.get("gold", {}),
        })

    catalog_spaces: list[dict[str, Any]] = []
    mega_notes: list[dict[str, Any]] = []
    mega_mems: list[dict[str, Any]] = []
    mega_vers: list[dict[str, Any]] = []
    mega_qs: list[dict[str, Any]] = []

    try:
        for sp in data.get("spaces") or []:
            orig_sid = str(sp["space_id"])
            # Keep clean persistent space IDs prefixed with test_
            sid = f"test_{orig_sid}" if not orig_sid.startswith("test_") else orig_sid
            cloned = dict(sp)
            cloned["space_id"] = sid
            engine.load_space_fixture(cloned)
            n_notes = len(sp.get("raw_notes") or [])
            n_mems = len(sp.get("memories") or [])
            n_vers = len(sp.get("memory_versions") or [])
            sp_qs = qs_by_space.get(orig_sid, [])
            catalog_spaces.append({
                "space_id": sid,
                "orig_space_id": orig_sid,
                "label": _pretty_space_label(orig_sid),
                "notes_count": n_notes,
                "memories_count": n_mems,
                "versions_count": n_vers,
                "sample_questions": sp_qs,
            })
            # Merge into a single mega-sandbox with namespaced IDs to avoid collisions
            prefix = f"mega_{orig_sid}_"
            id_map_n = {n["note_id"]: prefix + n["note_id"] for n in sp.get("raw_notes") or []}
            id_map_m = {m["memory_id"]: prefix + m["memory_id"] for m in sp.get("memories") or []}
            for n in sp.get("raw_notes") or []:
                nc = dict(n)
                nc["note_id"] = id_map_n[n["note_id"]]
                mega_notes.append(nc)
            for m in sp.get("memories") or []:
                mc = dict(m)
                mc["memory_id"] = id_map_m[m["memory_id"]]
                mc["evidences"] = [{**ev, "note_id": id_map_n.get(ev["note_id"], ev["note_id"])} for ev in (m.get("evidences") or [])]
                mega_mems.append(mc)
            for v in sp.get("memory_versions") or []:
                vc = dict(v)
                vc["memory_id"] = id_map_m.get(v["memory_id"], v["memory_id"])
                vc["evidences"] = [{**ev, "note_id": id_map_n.get(ev["note_id"], ev["note_id"])} for ev in (v.get("evidences") or [])]
                mega_vers.append(vc)
            if sp_qs:
                mega_qs.extend(sp_qs[:2])

        # Load combined mega-sandbox containing ALL domains at once (~300-600+ records!)
        mega_fixture = {
            "space_id": "test_mega_all_domains",
            "raw_notes": mega_notes,
            "memories": mega_mems,
            "memory_versions": mega_vers,
        }
        engine.load_space_fixture(mega_fixture)
        catalog_spaces.insert(0, {
            "space_id": "test_mega_all_domains",
            "orig_space_id": "mega",
            "label": f"🌐 全领域海量综合测试库（{len(mega_notes)} 原话 / {len(mega_mems)} 记忆卡）",
            "notes_count": len(mega_notes),
            "memories_count": len(mega_mems),
            "versions_count": len(mega_vers),
            "sample_questions": mega_qs[:16],
        })

        args.catalog_out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "dataset": data.get("dataset", args.dataset.name),
            "embed_backend": getattr(store.embedder, "active_backend", "offline_hash"),
            "embed_model": store.embed_model_name,
            "spaces": catalog_spaces,
        }
        args.catalog_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"SEEDED_RICH_DB_OK: {len(catalog_spaces)} spaces | mega={len(mega_notes)} notes, {len(mega_mems)} memories, {len(mega_vers)} versions | embed={store.embed_model_name}",
            flush=True,
        )
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
