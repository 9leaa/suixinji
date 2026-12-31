"""LLM-synthesized Personal Portrait (人物画像) backed by semantic_profile_projections.

Distills active user-owned memories (stable semantic facts + preferences + recurring
life patterns) into a concise, human-readable persona summary:
- One-sentence headline
- 3-6 refined trait tags
- 3-5 structured portrait dimensions (identity, lifestyle/health, values/consumption,
  work/study style, interests/daily habits)

Strictly filters out one-off operational trivia (alert codes, meter locations, parcel
numbers, single-event logistics) and preserves manual user edits/deletions via locks.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
import re
from typing import Any

from sqlalchemy import text

from core.time_tools import beijing_now_iso
from memory.access import AccessContext, memory_access_allowed
from memory.llm_helper import LLMHelper
from memory.pg_evidence_store import mappings_to_cards
from memory.preference_themes import is_non_user_memory
from memory.profile_view import present, statement, subject_of

USER_PORTRAIT_FACET = "user_portrait:user"
USER_PORTRAIT_REFRESH_DELTA = int(os.getenv("USER_PORTRAIT_REFRESH_DELTA", "5"))

# Prompt designed strictly following the 3-tier constraint hierarchy:
# Tier 1: General conceptual boundary (what IS a persona vs what is NOT)
# Tier 2: Positive & negative contrast examples for generalization
_PORTRAIT_PROMPT_SYSTEM = """你是个人长期记忆系统的「人物画像侧写师」。你的任务是从用户的长期记忆片段中，提炼出一份真正像“认识他很久的挚友”写出来的、立体简洁的**个人人物画像**。

一、通用规则与本质边界（第一层原则）
1. 什么是「人物画像」（必须纳入并抽象提炼）：
   - 能回答「这个人是谁、处于什么生活阶段、有什么稳定作息与健康特点、秉持怎样的消费与审美原则、习惯如何工作学习、有哪些持久兴趣」的高信号、长期稳定特征。
   - 必须把零散的同主题细节**抽象归纳**成凝练的性格与行为模式，只保留最有代表性的 1～2 个例证，绝对不要逐条搬运流水账。
2. 什么「不属于人物画像」（必须主动过滤，绝不写入）：
   - **一次性事务与具体操作琐事**：例如具体告警/工单/订单/快递/参赛编号、单次会议时间地点、某间房子的电表/门禁/押金数字、单次实验参数（如随机种子、某次模型名）、单次出差车次或退房时间、具体某件物品的临时存放位置或某次活动金额。这些属于「事实档案」或「待办」，不是人物性格或长期画像。
   - **他人信息**：明确属于朋友、同事、家人或他人的习惯与状态。
   - **区分长期属性与单次行程**：只依据明确表达长期居住地或稳定状态的记忆判断常住城市与身份，切勿将某次出差的出发站、途经地或单次活动地点误判为常住地。
   - **臆测与空话**：禁止脑补输入中没有依据的年龄、学历、职级、家庭关系，禁止写“热爱生活、积极向上”这类放之四海而皆准的空洞套话。
3. 尊重用户手动修订：
   - 如果输入中带有 `user_locked_sections`（用户亲手改过的维度）或 `user_removed_ids`（用户主动删除的维度/标签），必须完整保留用户锁定的内容，不得复活用户已删除的维度或标签。
4. 维度按真实依据动态收敛：
   - 从以下参考维度中，只保留输入记忆里**确有充分依据的 3～5 个维度**（每段 35～85 字，自然流畅的中文，不要用“用户”二字，直接客观叙述或省略主语）：
     - `identity`（身份与生活底色）：常驻地、职业/学习方向、生活阶段与长期角色
     - `lifestyle`（作息与健康习惯）：睡眠、饮食节律、运动习惯与居住环境要求
     - `values`（性格与消费观）：决策原则、品质/审美取向、生活边界感
     - `work_study`（工作与学习方式）：效率工具、专注环境、表达与学习方法
     - `interests`（兴趣与日常喜好）：饮食基调、影音阅读、业余爱好与宠物陪伴
5. 严格输出一个 JSON 对象，结构如下：
   {
     "headline": "25～48字的一句话立体总览，抓住这个人的核心辨识度",
     "traits": ["3～6个2～5字的精炼特质标签"],
     "sections": [
       {"id": "identity", "label": "身份与生活底色", "content": "凝练流畅的1～2句中文侧写"}
     ]
   }

二、正反对照示例（第二层示例，用于举一反三）
- 正例 1（从零散偏好抽象出生活模式）：
  输入记忆：["下午三点后不喝咖啡改喝洋甘菊茶", "戒掉碳酸饮料只喝无糖气泡水", "戴轻量运动表测睡眠", "晚九点后不吃夜宵", "住酒店只要干湿分离淋浴间"]
  正确输出（lifestyle）："睡眠较浅，对作息与健康管理十分自律：午后远离咖啡因、晚间禁夜宵并已戒掉含糖碳酸饮品，习惯用轻量运动表监测睡眠，外出住宿注重卫生与安静。"
- 正例 2（提炼风格并果断过滤一次性项目琐事）：
  输入记忆：["写代码时听纯器乐后摇", "买键盘只选静音红轴", "做PPT坚持深蓝白底极简排版", "某次故障告警号是PAY_4029", "出租屋电表在进门白柜子里", "快递柜取件码8842"]
  正确输出（work_study）："偏极简沉浸的工作风格：习惯用静音外设配合纯器乐背景保持专注，文档与演示推崇深蓝白底的克制排版。"
  （注意：告警号、电表位置、取件码均属于一次性琐事，绝不写入画像！）
- 反例（严禁出现）：
  - 流水账拼接："下午三点后不喝咖啡。戒掉碳酸饮料。吃粽子只吃咸蛋黄鲜肉粽。告警号PAY_4029。电表在白柜子里。"（没有提炼，且混入琐事！）
  - 臆测套话："一位28岁积极向上、热爱生活的资深架构师。"（凭空编造年龄职级，且全是空话！）
"""


def active_user_portrait_cards(
    store: Any,
    space_id: str,
    *,
    access_context: AccessContext | None = None,
) -> list[Any]:
    """Return active user-owned preference, semantic, and episodic cards for portrait synthesis."""
    with store.read_conn() as conn:
        rows = conn.execute(
            text("""
                SELECT * FROM memories
                WHERE space_id = :sid
                  AND status = 'active'
                  AND memory_type IN ('preference', 'semantic', 'episodic')
                ORDER BY (CASE WHEN memory_type = 'semantic' THEN 0 WHEN memory_type = 'preference' THEN 1 ELSE 2 END),
                         updated_at DESC, id
            """),
            {"sid": space_id},
        ).mappings().all()
        cards = mappings_to_cards(conn, rows)
    out = []
    for c in cards:
        if access_context is not None and not memory_access_allowed(c, access_context):
            continue
        if subject_of(c) != "user" or not present(c):
            continue
        non_user, _, _, _ = is_non_user_memory(c)
        if non_user:
            continue
        out.append(c)
    return out


def compute_portrait_hash(cards: list[Any]) -> str:
    rows = [
        {"id": c.memory_id, "t": c.memory_type, "v": c.version, "s": c.summary}
        for c in sorted(cards, key=lambda item: item.memory_id)
    ]
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()[:24]


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    s = (raw_text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start = s.find("{")
    end = s.rfind("}")
    if start >= 0 and end > start:
        s = s[start : end + 1]
    return json.loads(s)


def _normalize_portrait(
    raw_data: dict[str, Any],
    existing_proj: dict[str, Any] | None = None,
    *,
    reset_locks: bool = False,
) -> dict[str, Any]:
    prev = existing_proj or {}
    locked_headline = "" if reset_locks else (str(prev.get("headline") or "").strip() if prev.get("headline_locked") else "")
    removed_sec_ids = set() if reset_locks else {str(x) for x in (prev.get("removed_section_ids") or [])}
    removed_traits = set() if reset_locks else {str(x).strip() for x in (prev.get("removed_traits") or [])}
    locked_sections: dict[str, dict[str, Any]] = {}
    if not reset_locks:
        for sec in prev.get("sections") or []:
            if isinstance(sec, dict) and sec.get("locked") and sec.get("id"):
                locked_sections[str(sec["id"])] = {
                    "id": str(sec["id"]),
                    "label": str(sec.get("label") or sec["id"]).strip()[:16],
                    "content": str(sec.get("content") or "").strip()[:300],
                    "locked": True,
                }

    headline = locked_headline or str(raw_data.get("headline") or "").strip()[:140]

    raw_traits = raw_data.get("traits") or []
    traits: list[str] = []
    seen_t: set[str] = set()
    for t in raw_traits:
        ts = str(t or "").strip().strip("#").strip()[:12]
        if not ts or ts in removed_traits or ts in seen_t:
            continue
        seen_t.add(ts)
        traits.append(ts)
        if len(traits) >= 6:
            break

    sections: list[dict[str, Any]] = []
    seen_sec: set[str] = set()
    for idx, entry in enumerate(raw_data.get("sections") or []):
        if not isinstance(entry, dict):
            continue
        sid = re.sub(r"[^a-zA-Z0-9_-]", "", str(entry.get("id") or f"sec_{idx+1}")) or f"sec_{idx+1}"
        if sid in removed_sec_ids or sid in seen_sec:
            continue
        if sid in locked_sections:
            sections.append(locked_sections[sid])
            seen_sec.add(sid)
            continue
        label = str(entry.get("label") or "").strip()[:16]
        content = str(entry.get("content") or "").strip()[:300]
        if not label or not content:
            continue
        sections.append({"id": sid, "label": label, "content": content, "locked": False})
        seen_sec.add(sid)
        if len(sections) >= 6:
            break

    # Preserve any locked custom sections that the LLM didn't emit
    for sid, sec in locked_sections.items():
        if sid not in seen_sec and sid not in removed_sec_ids:
            sections.append(sec)

    return {
        "headline": headline,
        "headline_locked": bool(locked_headline),
        "traits": traits,
        "sections": sections,
        "removed_section_ids": sorted(removed_sec_ids),
        "removed_traits": sorted(removed_traits),
    }


def synthesize_portrait_with_llm(
    cards: list[Any],
    llm: LLMHelper,
    *,
    existing_proj: dict[str, Any] | None = None,
    reset_locks: bool = False,
) -> dict[str, Any]:
    """Pure LLM synthesis step (reusable for offline generalization tests)."""
    # Cap input cleanly to keep prompt crisp while preserving all high-signal memories
    sem_items: list[str] = []
    pref_items: list[str] = []
    epi_items: list[str] = []
    for c in cards:
        line = (statement(c) or str(c.summary or c.title or "")).strip()
        if not line:
            continue
        if c.memory_type == "semantic" and len(sem_items) < 60:
            sem_items.append(line)
        elif c.memory_type == "preference" and len(pref_items) < 120:
            pref_items.append(line)
        elif c.memory_type == "episodic" and len(epi_items) < 30:
            epi_items.append(line)

    prev = existing_proj or {}
    payload: dict[str, Any] = {
        "semantic_facts": sem_items,
        "preferences": pref_items,
        "episodic_notes": epi_items,
    }
    if not reset_locks:
        locked = [s for s in (prev.get("sections") or []) if isinstance(s, dict) and s.get("locked")]
        if locked:
            payload["user_locked_sections"] = locked
        if prev.get("removed_section_ids"):
            payload["user_removed_ids"] = prev["removed_section_ids"]
        if prev.get("removed_traits"):
            payload["user_removed_traits"] = prev["removed_traits"]

    raw_reply = llm.chat(
        [
            {"role": "system", "content": _PORTRAIT_PROMPT_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        temperature=0.2,
        max_tokens=1600,
        json_object=True,
    )
    parsed = _extract_json_object(raw_reply)
    return _normalize_portrait(parsed, existing_proj=existing_proj, reset_locks=reset_locks)


class UserPortraitOrganizer:
    """Synthesizes, caches, and allows direct user editing of a genuine Personal Portrait."""

    def __init__(self, store: Any, llm: LLMHelper | None = None) -> None:
        self.store = store
        self.llm = llm

    def _ensure_space_row(self, conn: Any, space_id: str) -> str:
        self.store.ensure_space(conn, space_id)
        tenant_id = (
            conn.execute(text("SELECT tenant_id FROM spaces WHERE id = :sid"), {"sid": space_id}).scalar_one_or_none()
            or getattr(self.store, "tenant_id", "default")
        )
        return str(tenant_id)

    def _read_raw_projection(self, space_id: str) -> tuple[dict[str, Any], str, Any, Any]:
        with self.store.read_conn() as conn:
            row = conn.execute(
                text("""
                    SELECT projection_json, status, updated_at, last_error
                    FROM semantic_profile_projections
                    WHERE space_id = :sid AND facet = :facet
                """),
                {"sid": space_id, "facet": USER_PORTRAIT_FACET},
            ).mappings().first()
        if not row:
            return {}, "empty", None, None
        raw = row["projection_json"]
        proj = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        return proj, str(row["status"] or "empty"), row["updated_at"], row["last_error"]

    def _save_projection(self, space_id: str, projection: dict[str, Any], source_ids: list[str]) -> None:
        with self.store.engine.begin() as conn:
            tenant_id = self._ensure_space_row(conn, space_id)
            conn.execute(
                text("""
                    INSERT INTO semantic_profile_projections (
                        space_id, facet, tenant_id, projection_json, source_memory_ids_json,
                        processed_revision, target_revision, status, dirty_since, last_error, created_at, updated_at
                    )
                    VALUES (
                        :sid, :facet, :tid, CAST(:proj AS jsonb), CAST(:ids AS jsonb),
                        1, 1, 'ready', NULL, NULL, NOW(), NOW()
                    )
                    ON CONFLICT (space_id, facet) DO UPDATE SET
                        projection_json = EXCLUDED.projection_json,
                        source_memory_ids_json = EXCLUDED.source_memory_ids_json,
                        processed_revision = semantic_profile_projections.target_revision,
                        status = 'ready',
                        dirty_since = NULL,
                        last_error = NULL,
                        updated_at = NOW()
                """),
                {
                    "sid": space_id,
                    "facet": USER_PORTRAIT_FACET,
                    "tid": tenant_id,
                    "proj": json.dumps(projection, ensure_ascii=False),
                    "ids": json.dumps(source_ids, ensure_ascii=False),
                },
            )

    def get_projection(
        self,
        space_id: str,
        *,
        access_context: AccessContext | None = None,
    ) -> dict[str, Any]:
        cards = active_user_portrait_cards(self.store, space_id, access_context=access_context)
        current_hash = compute_portrait_hash(cards)
        proj, status, updated_at, last_error = self._read_raw_projection(space_id)
        stored_hash = str(proj.get("source_hash") or "")
        has_content = bool(proj.get("headline") or proj.get("sections"))
        fresh = bool(status == "ready" and has_content and stored_hash == current_hash)
        return {
            "space_id": space_id,
            "status": status if has_content else "empty",
            "fresh": fresh,
            "needs_refresh": bool(cards) and (not has_content or stored_hash != current_hash),
            "source_count": len(cards),
            "headline": str(proj.get("headline") or ""),
            "headline_locked": bool(proj.get("headline_locked")),
            "traits": list(proj.get("traits") or []),
            "sections": list(proj.get("sections") or []),
            "updated_at": proj.get("updated_at") or (updated_at.isoformat() if updated_at else None),
            "trigger": str(proj.get("trigger") or ""),
            "last_error": last_error,
        }

    def refresh(
        self,
        space_id: str,
        *,
        force: bool = True,
        reset_locks: bool = False,
        trigger: str = "manual",
        access_context: AccessContext | None = None,
    ) -> dict[str, Any]:
        cards = active_user_portrait_cards(self.store, space_id, access_context=access_context)
        if not cards:
            return self.get_projection(space_id, access_context=access_context)
        current_hash = compute_portrait_hash(cards)
        existing_proj, status, _, _ = self._read_raw_projection(space_id)
        if not force and status == "ready" and existing_proj.get("source_hash") == current_hash and existing_proj.get("sections"):
            return self.get_projection(space_id, access_context=access_context)

        llm = self.llm or LLMHelper()
        if not llm.enabled:
            raise RuntimeError("人物画像提炼需要已启用的大模型凭证")

        synthesized = synthesize_portrait_with_llm(cards, llm, existing_proj=existing_proj, reset_locks=reset_locks)
        projection = {
            **synthesized,
            "source_hash": current_hash,
            "source_count": len(cards),
            "trigger": trigger,
            "updated_at": beijing_now_iso(),
        }
        self._save_projection(space_id, projection, [c.memory_id for c in cards])
        return self.get_projection(space_id, access_context=access_context)

    def edit_portrait(
        self,
        space_id: str,
        *,
        action: str,
        target: str,
        section_id: str = "",
        label: str = "",
        content: str = "",
        trait: str = "",
    ) -> dict[str, Any]:
        """Direct user edit/delete on portrait headline, section, or trait pill (persists + locks)."""
        proj, _, _, _ = self._read_raw_projection(space_id)
        proj = dict(proj or {})
        sections: list[dict[str, Any]] = [dict(s) for s in (proj.get("sections") or []) if isinstance(s, dict)]
        traits: list[str] = [str(t) for t in (proj.get("traits") or []) if str(t).strip()]
        removed_sec_ids = set(str(x) for x in (proj.get("removed_section_ids") or []))
        removed_traits = set(str(x) for x in (proj.get("removed_traits") or []))

        if target == "headline":
            if action == "delete":
                proj["headline"] = ""
                proj["headline_locked"] = True
            else:
                proj["headline"] = content.strip()[:140]
                proj["headline_locked"] = True
        elif target == "section":
            sid = section_id.strip()
            if action == "delete":
                sections = [s for s in sections if str(s.get("id")) != sid]
                if sid:
                    removed_sec_ids.add(sid)
            elif action == "update":
                updated = False
                for s in sections:
                    if str(s.get("id")) == sid:
                        if label.strip():
                            s["label"] = label.strip()[:16]
                        s["content"] = content.strip()[:300]
                        s["locked"] = True
                        updated = True
                        break
                if not updated and content.strip():
                    new_sid = sid or f"custom_{len(sections)+1}"
                    sections.append({
                        "id": new_sid,
                        "label": (label.strip() or "补充印象")[:16],
                        "content": content.strip()[:300],
                        "locked": True,
                    })
                    removed_sec_ids.discard(new_sid)
        elif target == "trait":
            t_clean = trait.strip()[:12]
            if action == "delete" and t_clean:
                traits = [t for t in traits if t != t_clean]
                removed_traits.add(t_clean)
            elif action == "add" and t_clean and t_clean not in traits:
                traits.append(t_clean)
                removed_traits.discard(t_clean)

        proj["sections"] = sections
        proj["traits"] = traits
        proj["removed_section_ids"] = sorted(removed_sec_ids)
        proj["removed_traits"] = sorted(removed_traits)
        proj["updated_at"] = beijing_now_iso()
        proj["trigger"] = "manual_edit"

        cards = active_user_portrait_cards(self.store, space_id)
        if not proj.get("source_hash"):
            proj["source_hash"] = compute_portrait_hash(cards)
            proj["source_count"] = len(cards)
        self._save_projection(space_id, proj, [c.memory_id for c in cards])
        return self.get_projection(space_id)
