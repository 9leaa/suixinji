"""Offline idempotent backfill of payload.search_aliases + FTS/pgvector re-indexing + Personal Catalog preview."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import time
import urllib.request
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_SYSTEM_PROMPT = """你是记忆检索索引助手。给定一批用户的个人记忆卡片（每张含 id、type、title、summary），请为每张卡生成 2～5 个极短的「双向检索别名」（search_aliases），仅用于提升口语换词/同义检索召回率，绝不改写原话。
要求：
1. 别名应覆盖：口语俗称与书面标准词互转、中英文常见对应词、上级生活类别词（例如：空调温度→冷气/制冷/室温；猫粮→猫/毛孩子/宠物口粮；消融实验基线→模块去除对照/ablation/骨干网络/backbone；打车发票→出行报销/车费票据；酒店浴缸→宾馆卫生间/住宿淋浴）。
2. 每个别名 2～16 字，简洁高频，不要照抄原文整句，不要编造原文不存在的具体人名/数字/地名，不要重复 title 本身已有的词。
3. 严格输出单个 JSON 对象：{"items":[{"id":"原卡片id","aliases":["别名1","别名2"]}]}，覆盖输入中的每一张卡。"""


def _clean_aliases(title: str, raw: list[Any] | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = {title.strip().casefold()}
    for item in raw or []:
        tok = str(item or "").strip().strip("，,。.;；")
        if len(tok) < 2 or len(tok) > 18:
            continue
        key = tok.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(tok)
        if len(out) >= 5:
            break
    return out


def _call_llm_batch(batch: list[dict[str, str]], *, api_base: str, api_key: str, model: str, timeout: float = 45.0) -> dict[str, list[str]]:
    body: dict[str, Any] = {
        "model": model,
        "temperature": 0,
        "max_tokens": 2048,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({"cards": batch}, ensure_ascii=False, separators=(",", ":"))},
        ],
    }
    hint = f"{api_base} {model}".casefold()
    if "dashscope" in hint and "qwen3" in hint:
        body["enable_thinking"] = False
    elif "deepseek" in hint:
        body["thinking"] = {"type": "disabled"}

    req = urllib.request.Request(
        api_base.rstrip("/") + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    raw = str(data["choices"][0]["message"]["content"] or "").strip()
    if raw.startswith("```") and raw.endswith("```"):
        lines = raw.splitlines()
        if len(lines) >= 3:
            raw = "\n".join(lines[1:-1]).strip()
    parsed = json.loads(raw)
    title_by_id = {c["id"]: c["title"] for c in batch}
    result: dict[str, list[str]] = {}
    for row in parsed.get("items") or []:
        cid = str(row.get("id") or "").strip()
        if cid in title_by_id:
            result[cid] = _clean_aliases(title_by_id[cid], row.get("aliases"))
    return result


def backfill_space(
    space_id: str,
    *,
    batch_size: int = 20,
    workers: int = 6,
    force: bool = False,
    preview_only: bool = False,
) -> dict[str, Any]:
    _load_env()
    from sqlalchemy import text
    from memory.access import AccessContext
    from memory.llm_helper import LLMHelper
    from memory.pg_evidence_store import PostgresEvidenceStore, mappings_to_cards
    from memory.pg_hybrid_retrieval import PostgresHybridRetriever
    from memory.preference_themes import PreferenceThemeOrganizer, is_non_user_memory
    from memory.semantic_embedder import PluggableEmbedder, PluggableReranker

    db_url = os.getenv("TRACETODO_EVAL_PG_URL") or os.getenv("DATABASE_URL")
    embed_url = os.getenv("TRACETODO_EMBED_URL", "").strip()
    rerank_url = os.getenv("TRACETODO_RERANK_URL", "").strip() or embed_url
    embedder = PluggableEmbedder(embed_url=embed_url)
    reranker = PluggableReranker(rerank_url=rerank_url)
    store = PostgresEvidenceStore(db_url, embedder=embedder, reranker=reranker)
    retriever = PostgresHybridRetriever(store, reranker=reranker)
    llm = LLMHelper()
    owner = AccessContext(requester="owner", owner_id="owner")

    t0 = time.monotonic()
    with store.read_conn() as conn:
        rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND status = 'active' ORDER BY memory_type, updated_at DESC"),
            {"sid": space_id},
        ).mappings().all()
        all_cards = mappings_to_cards(conn, list(rows))

    active_non_dropped = [
        c for c in all_cards
        if not (c.memory_type == "task" and str((c.payload or {}).get("close_reason") or "").strip() == "dropped")
    ]
    todo_cards = [
        c for c in active_non_dropped
        if force or not (c.payload or {}).get("search_aliases")
    ]

    print(f"Space={space_id} | active={len(all_cards)} | non_dropped={len(active_non_dropped)} | to_backfill={len(todo_cards)}")

    generated: dict[str, list[str]] = {}
    if not preview_only and todo_cards:
        if not llm.enabled:
            raise RuntimeError("LLM not configured in .env")
        batches: list[list[dict[str, str]]] = []
        for i in range(0, len(todo_cards), batch_size):
            chunk = todo_cards[i : i + batch_size]
            batches.append([
                {
                    "id": c.memory_id,
                    "type": c.memory_type,
                    "title": c.title[:60],
                    "summary": c.summary[:180],
                }
                for c in chunk
            ])

        print(f"Generating search_aliases via {llm.model}: {len(batches)} batches (size={batch_size}, workers={workers})...")
        done_batches = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [
                ex.submit(_call_llm_batch, b, api_base=llm.api_base, api_key=llm.api_key, model=llm.model)
                for b in batches
            ]
            for fut in as_completed(futs):
                done_batches += 1
                try:
                    generated.update(fut.result())
                except Exception as exc:
                    print(f"  [WARN] batch failed: {exc}")
                if done_batches % 5 == 0 or done_batches == len(batches):
                    print(f"  LLM progress: {done_batches}/{len(batches)} batches | aliases={len(generated)} | elapsed={time.monotonic()-t0:.1f}s")

        # Update DB payload + batch prewarm GPU embeddings + sync FTS & pgvector
        updated_cards = []
        searchable_texts: list[str] = []
        for c in todo_cards:
            aliases = generated.get(c.memory_id)
            if not aliases:
                continue
            new_payload = dict(c.payload or {})
            new_payload["search_aliases"] = aliases
            new_scope = dict(c.scope or {})
            new_scope["payload"] = new_payload
            updated = replace(c, payload=new_payload, scope=new_scope)
            updated_cards.append(updated)
            searchable_texts.append(updated.searchable_text())

        print(f"Prewarming GPU embeddings for {len(updated_cards)} updated cards...")
        t_emb = time.monotonic()
        # Batch prewarm in chunks of 64 for fast GPU throughput
        for i in range(0, len(searchable_texts), 64):
            store.prewarm_embeddings(searchable_texts[i : i + 64], is_query=False)
        print(f"GPU embeddings ready in {time.monotonic()-t_emb:.1f}s. Syncing Postgres scope_json + FTS + pgvector...")

        with store.transaction(space_id) as conn:
            for updated in updated_cards:
                conn.execute(
                    text("UPDATE memories SET scope_json = CAST(:sj AS jsonb) WHERE id = :mid"),
                    {"sj": json.dumps(updated.scope, ensure_ascii=False), "mid": updated.memory_id},
                )
                store.sync_memory_indexes(conn, updated)
        print(f"Backfill committed for {len(updated_cards)} cards in {time.monotonic()-t0:.1f}s total!")

    # Reload all cards to inspect the resulting Personal Catalog
    with store.read_conn() as conn:
        rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND status = 'active' ORDER BY memory_type, updated_at DESC"),
            {"sid": space_id},
        ).mappings().all()
        refreshed = mappings_to_cards(conn, list(rows))

    user_cards = []
    other_cards = []
    for c in refreshed:
        if c.memory_type == "task" and str((c.payload or {}).get("close_reason") or "").strip() == "dropped":
            continue
        is_nu, nu_label, _, _ = is_non_user_memory(c)
        if is_nu:
            other_cards.append((nu_label, c))
        else:
            user_cards.append(c)

    with_alias = [c for c in user_cards if (c.payload or {}).get("search_aliases")]
    avg_aliases = (
        sum(len((c.payload or {}).get("search_aliases") or []) for c in with_alias) / len(with_alias)
        if with_alias
        else 0.0
    )

    # Build personal catalog preview markdown
    lines: list[str] = []
    lines.append(f"# `{space_id}` 个人目录全景预览（回填 `search_aliases` 后）\n")
    lines.append(f"- 活跃本人记忆卡（不含已废弃）：**{len(user_cards)}** 张（其中已带别名：**{len(with_alias)}** 张，平均每张 **{avg_aliases:.1f}** 个别名）")
    lines.append(f"- 非本人记忆卡（已隔离）：**{len(other_cards)}** 张\n")

    def _fmt(c) -> str:
        al = (c.payload or {}).get("search_aliases") or []
        t = c.title.strip()
        return f"{t}（{' / '.join(al[:4])}）" if al else t

    # 1. Preference themes catalog
    proj = PreferenceThemeOrganizer(store).get_projection(space_id, access_context=owner)
    by_id = {c.memory_id: c for c in refreshed}
    lines.append("## 一、偏好主题目录（按动态主题分组）\n")
    for th in proj.get("themes") or []:
        tag = "动态主题" if th.get("is_dynamic") else "基础主题"
        lines.append(f"### {th['theme']}（{tag} · {len(th.get('items') or [])} 条）")
        for it in (th.get("items") or [])[:15]:
            mids = it.get("memory_ids") or []
            al_all: list[str] = []
            for mid in mids:
                if mid in by_id:
                    for a in (by_id[mid].payload or {}).get("search_aliases") or []:
                        if a not in al_all:
                            al_all.append(a)
            suffix = f"  `别名: {' / '.join(al_all[:4])}`" if al_all else ""
            lines.append(f"- {it['summary'][:60]}{suffix}")
        lines.append("")

    # 2. Task quadrant catalog (todo + done + cancelled)
    user_tasks = [c for c in user_cards if c.memory_type == "task"]
    todos = [c for c in user_tasks if (c.payload or {}).get("task_status") == "todo"]
    dones = [c for c in user_tasks if (c.payload or {}).get("close_reason") == "completed"]
    cancels = [c for c in user_tasks if (c.payload or {}).get("close_reason") == "cancelled"]
    lines.append(f"## 二、个人任务目录（待办 {len(todos)} / 已完成 {len(dones)} / 已取消 {len(cancels)}）\n")
    for qcode, qname in [("Q1_do_first", "Q1 紧急且重要"), ("Q2_schedule", "Q2 重要不紧急"), ("Q3_delegate", "Q3 紧急不重要"), ("Q4_eliminate", "Q4 不急不重要")]:
        q_items = [c for c in todos if (c.payload or {}).get("quadrant") == qcode]
        lines.append(f"### {qname}（{len(q_items)} 条，展示前 8 条）")
        for c in q_items[:8]:
            lines.append(f"- {_fmt(c)}")
        lines.append("")

    # 3. Semantic & episodic facts catalog (sample across domains)
    user_facts = [c for c in user_cards if c.memory_type in ("semantic", "episodic")]
    lines.append(f"## 三、事实与经历目录（共 {len(user_facts)} 张，展示精选 25 条样本）\n")
    # Prioritize iconic facts (ResNet, hotel, internship, train, etc.) + newest
    iconic = [c for c in user_facts if any(k in c.title + c.summary for k in ("消融", "ResNet", "实习", "简历", "动车", "高铁", "酒店", "导师", "初稿", "租房", "医院", "猫", "狗"))]
    shown_ids = set()
    sample_facts = []
    for c in iconic + user_facts:
        if c.memory_id not in shown_ids:
            shown_ids.add(c.memory_id)
            sample_facts.append(c)
        if len(sample_facts) >= 25:
            break
    for c in sample_facts:
        lines.append(f"- [{c.memory_type}] {_fmt(c)}")
    lines.append("")

    # 4. Live dynamic catalog & recall lift check on 6 representative paraphrase queries
    probe_qs = [
        "做模块去除对照时用的是哪个骨干？",
        "我家毛孩子平时给买的口粮有啥讲究？",
        "大热天在家开冷气我都定在多少度？",
        "出差住外头宾馆对卫生间有啥硬要求？",
        "我去哪儿找更新后的履历？",
        "手头哪几个待办目前正卡着等别人配合呢？",
    ]
    lines.append("## 四、典型换词提问的实时命中与「16 条个人短目录」效果\n")
    probe_summary = []
    for q in probe_qs:
        ev = retriever.search_evidence(space_id, q, top_k=10, access_context=owner, enable_compound_split=True)
        hints = retriever.catalog_hints(space_id, q, limit=16, access_context=owner)
        top_card = ev["cards"][0]["title"] if ev.get("cards") else "(无卡片)"
        probe_summary.append({
            "question": q,
            "band": ev.get("confidence_band"),
            "top1_score": ev.get("top1_score"),
            "effective_k": ev.get("effective_k"),
            "top_card": top_card,
            "catalog_top6": hints[:6],
        })
        lines.append(f"### 问：{q}")
        lines.append(f"- 首轮档位：`{ev.get('confidence_band')}` | 最高精排分：**{ev.get('top1_score')}** | 动态窗口：`{ev.get('effective_k')}` 条 | 首命中卡：`{top_card}`")
        lines.append(f"- 实时生成的 16 条个人短目录（前 8 条）：`{'` · `'.join(hints[:8])}`\n")

    out_path = ROOT / "eval" / "results" / "personal_catalog_preview.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nSaved Personal Catalog preview -> {out_path}")
    return {
        "user_cards": len(user_cards),
        "with_alias": len(with_alias),
        "avg_aliases": round(avg_aliases, 2),
        "other_cards": len(other_cards),
        "probes": probe_summary,
        "preview_path": str(out_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill search_aliases for active memories and preview Personal Catalog.")
    parser.add_argument("--space", default="test_mega_all_domains")
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--preview-only", action="store_true")
    args = parser.parse_args()
    res = backfill_space(
        args.space,
        batch_size=args.batch_size,
        workers=args.workers,
        force=args.force,
        preview_only=args.preview_only,
    )
    print("\n=== Probe Summary ===")
    for p in res["probes"]:
        print(f"  Q={p['question']}")
        print(f"    band={p['band']} top1={p['top1_score']} k={p['effective_k']} top_card={p['top_card']}")
        print(f"    catalog[:6]={p['catalog_top6']}")


if __name__ == "__main__":
    main()
