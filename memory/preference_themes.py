"""Dynamic theme preference consolidation and non-user memory isolation/cleanup."""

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
from memory.profile_view import present, statement, subject_id, subject_of

PRESET_THEMES: tuple[str, ...] = ("饮食", "生活", "学习", "工作")
PREFERENCE_THEMES_FACET = "preference_themes:user"
PREFERENCE_CONSOLIDATION_THRESHOLD = int(os.getenv("PREFERENCE_CONSOLIDATION_THRESHOLD", "10"))
PREFERENCE_CONSOLIDATION_INTERVAL_SECONDS = int(os.getenv("PREFERENCE_CONSOLIDATION_INTERVAL_SECONDS", "300"))

_TOPIC_SUBJECTS = {"", "记录对象", "topic", "object", "system", "系统", "none", "null"}
_FIRST_PERSON_RE = re.compile(r"我|本人|自己|咱们|我们")
_THIRD_PARTY_PREFIX_RE = re.compile(
    r"^(?:他|她|对方|别人|有人|大家|群里|同行(?:同伴)?|同事|朋友|同学|室友|邻居|客户|领导|老板|导师|"
    r"小[\u4e00-\u9fff]|老[\u4e00-\u9fff]|阿[\u4e00-\u9fff])(?:们|的|在|也|都|只|原先|最早|之前|最近|平时|每天|冬天|夏天|周末)?(?:"
    r"喜欢|偏好|习惯|爱|讨厌|不爱|不喜欢|希望|觉得|说|表示|负责|计划|打算|收集|填写|挑|选|住|搬|工作|在|用|喝|吃|"
    r"买|穿|看|打|玩|养|喂|追|坐|听|读|写|开|拍|画|练|跑|游|做|点|戴|睡)"
)
_THIRD_PARTY_ATTRIBUTION_RE = re.compile(
    r"(?:只代表他自己|只代表她自己|只代表对方|的个人习惯|多数人填写|群里收集大家|这是.{1,6}的(?:个人)?(?:习惯|偏好))"
)
_QUERY_THIRD_PARTY_RE = re.compile(
    r"(?:他|她|对方|别人|有人|大家|群里|同行|同事|朋友|同学|室友|邻居|客户|领导|老板|导师|"
    r"爸爸|妈妈|父亲|母亲|妻子|丈夫|老婆|老公|儿子|女儿|哥哥|姐姐|弟弟|妹妹|叔叔|阿姨|"
    r"小[\u4e00-\u9fff]|老[\u4e00-\u9fff]|阿[\u4e00-\u9fff])"
)
_NEGATION_OR_BOUNDARY_RE = re.compile(
    r"不[喜欢爱喝吃选要考虑能用看]|尽量不|别[选去喝吃]|不要|不能|不可|拒绝|忌|避免|只[看喝吃选用]|仅|除了|以外|前|后|上午|中午|午后|下午|晚上|清晨|夏天|冬天|周末|工作日"
)

_THEME_PROMPT_SYSTEM = """你是个人长期记忆的「偏好主题整理器」。你的任务是把用户本人零散的偏好记忆按主题归类整理成清晰的主题集合。

一、通用规则（必须严格遵守）
1. 主题归类、动态扩展与自动收敛：
   - 优先使用预设基础主题：饮食、生活、学习、工作。
   - 动态新增门槛：当某个独立垂类累积到 **至少 3 条** 偏好时（如运动、出行、摄影、宠物、影音娱乐、消费购物等），动态新增一个简短清晰的中文主题名（2～6个字），不要把不同大类硬塞进「其他」。
   - 自动回并（防碎片化）：当某个非预设领域目前只有 1～2 条偏好时，不要单开碎片主题，请直接归入最贴近的预设主题（如生活、工作、学习、饮食）。
   - 每个主题下放该主题对应的偏好条目，每张输入偏好卡必须且只能被完整覆盖，禁止漏掉任何一条 memory_id，也禁止编造输入之外的偏好。
2. 细节与前提条件零丢失（最高优先级）：
   - 必须完整保留原偏好中的所有前提条件、时间范围、场景限制、否定词、例外情况和程度修饰，绝对不允许概括删减。
   - 若多条偏好讲的是同一件事的重复表达可以合并并同时列出多个 memory_id；只要涉及不同对象或不同前提条件，就拆成独立条目分别保留细节。
3. 严格输出一个 JSON 对象，格式为：
   {"themes":[{"theme":"主题名","items":[{"summary":"完整保留前提条件与细节的偏好陈述","memory_ids":["id1"]}]}]}

二、正反对照示例
- 正例 1（预设主题 + 保留前提与否定）：
  输入：[{"id":"p1","text":"午饭前喜欢喝冰美式，午后不喝咖啡。"},{"id":"p2","text":"不喜欢喝浓茶，清淡的花草茶可以接受。"}]
  输出主题 "饮食"，items 为：
  - {"summary":"午饭前喜欢喝冰美式，午后不喝咖啡","memory_ids":["p1"]}
  - {"summary":"不喜欢喝浓茶，清淡的花草茶可以接受","memory_ids":["p2"]}
- 正例 2（动态新增主题）：
  输入：[{"id":"p3","text":"夏天我更喜欢清晨跑步，不爱中午出门。"},{"id":"p4","text":"我喜欢记录公里配速，心率只看整体趋势。"}]
  动态新增主题 "运动"，items 分别保留「夏天/清晨/不爱中午出门」与「记录公里配速/心率只看整体趋势」。
- 反例（严禁出现）：
  把「午饭前喜欢喝冰美式，午后不喝咖啡」缩写成「喜欢喝咖啡」或「喜欢冰美式」（丢失了时间前提与午后否定限制！）。
  漏掉某条输入 memory_id，或把完全无关的出行/运动塞进「生活」大杂烩。
"""


def _extract_third_party_label(text_value: str) -> str:
    m = re.match(
        r"^(他|她|对方|别人|有人|大家|群里|同行同伴|同行|小[\u4e00-\u9fff]|老[\u4e00-\u9fff]|阿[\u4e00-\u9fff]|"
        r"同事|朋友|同学|室友|邻居|客户|领导|老板|导师)",
        text_value.strip(),
    )
    return m.group(1) if m else "他人"


def is_non_user_memory(card: Any) -> tuple[bool, str, str, bool]:
    """Classify whether an active memory card is unrelated third-party info.

    Accepts either a MemoryCard object or its dict form.
    Returns (is_non_user, subject_label, reason, kept_by_user).
    Strong personal relevance (where the user is the actor/assignee/experiencer) and
    impersonal domain/reference notes ('记录对象') return False unless the quote itself
    explicitly attributes a preference/trait/habit to a third party.
    """
    if isinstance(card, dict):
        scope = card.get("scope") or {}
        payload = card.get("payload") or {}
        mtype = str(card.get("memory_type") or "")
        evs = card.get("evidences") or ()
        quotes = [str((ev.get("quote") if isinstance(ev, dict) else getattr(ev, "quote", "")) or "").strip() for ev in evs]
    else:
        scope = getattr(card, "scope", None) or {}
        payload = getattr(card, "payload", None) or {}
        mtype = str(getattr(card, "memory_type", "") or "")
        evs = getattr(card, "evidences", None) or ()
        quotes = [str(getattr(ev, "quote", "") or "").strip() for ev in evs]
    kept_by_user = str(scope.get("non_user_review") or "") == "kept"
    quotes = [q for q in quotes if q]
    joined_quotes = " ".join(quotes)
    has_first_person = bool(_FIRST_PERSON_RE.search(joined_quotes))

    raw_owner = payload.get("assignee") if mtype == "task" else payload.get("subject")
    owner_norm = subject_id(raw_owner)
    if owner_norm and owner_norm != "user" and owner_norm not in _TOPIC_SUBJECTS:
        # Strong-relevance safeguard: if first-person is clearly the actor/recipient, keep as personal.
        if mtype == "task" and has_first_person and re.search(r"(?:我要|我需要|我得|我必须|给我|让我)", joined_quotes):
            return False, "", "", kept_by_user
        label = str(raw_owner or owner_norm).strip()
        return True, label, f"记录主体为「{label}」而非本人", kept_by_user

    # Explicit third-party attribution catch (covers legacy cards mis-tagged as 'user' or '记录对象').
    if quotes and not has_first_person:
        for q in quotes:
            if _THIRD_PARTY_ATTRIBUTION_RE.search(q) or _THIRD_PARTY_PREFIX_RE.match(q):
                label = _extract_third_party_label(q)
                return True, label, f"原话主语为「{label}」，与本人无直接关联", kept_by_user

    return False, "", "", kept_by_user


def query_mentions_third_party(query: str, known_labels: set[str] | list[str] = ()) -> bool:
    """Return True when the user's question explicitly asks about another person or group."""
    q = str(query or "").strip()
    if not q:
        return False
    if _QUERY_THIRD_PARTY_RE.search(q):
        return True
    q_fold = q.casefold()
    for lbl in known_labels:
        token = str(lbl or "").strip()
        if len(token) >= 2 and token.casefold() in q_fold:
            return True
    return False


def is_pure_non_user_note(note_text: str, linked_cards: list[Any] | tuple[Any, ...] = ()) -> bool:
    """Return True only when a raw note is purely about a third party (never drop mixed user+other notes)."""
    cards = list(linked_cards or ())
    if cards:
        return all(is_non_user_memory(c)[0] for c in cards)
    text_clean = str(note_text or "").strip()
    if not text_clean or _FIRST_PERSON_RE.search(text_clean):
        return False
    return bool(_THIRD_PARTY_ATTRIBUTION_RE.search(text_clean) or _THIRD_PARTY_PREFIX_RE.match(text_clean))


def list_non_user_memories(
    store: Any,
    space_id: str,
    *,
    include_kept: bool = False,
    access_context: AccessContext | None = None,
) -> dict[str, Any]:
    """Find active non-user memories in a space so the user can delete or explicitly keep them."""
    with store.read_conn() as conn:
        rows = conn.execute(
            text("SELECT * FROM memories WHERE space_id = :sid AND status = 'active' ORDER BY updated_at DESC, id"),
            {"sid": space_id},
        ).mappings().all()
        cards = mappings_to_cards(conn, rows)
        if access_context is not None:
            cards = [c for c in cards if memory_access_allowed(c, access_context)]

        # Count how many active cards share each note so deletion never accidentally wipes a user memory on the same note.
        note_card_counts: dict[str, int] = {}
        for c in cards:
            for ev in c.evidences:
                note_card_counts[ev.note_id] = note_card_counts.get(ev.note_id, 0) + 1

    items: list[dict[str, Any]] = []
    kept_count = 0
    for c in cards:
        flag, label, reason, kept = is_non_user_memory(c)
        if not flag:
            continue
        if kept:
            kept_count += 1
            if not include_kept:
                continue
        note_ids = list(dict.fromkeys(ev.note_id for ev in c.evidences if ev.note_id))
        quotes = list(dict.fromkeys(ev.quote for ev in c.evidences if ev.quote))
        single_note = note_ids[0] if len(note_ids) == 1 and note_card_counts.get(note_ids[0], 0) == 1 else ""
        items.append(
            {
                "memory_id": c.memory_id,
                "memory_type": c.memory_type,
                "subject_label": label,
                "title": c.title,
                "summary": c.summary,
                "reason": reason,
                "version": c.version,
                "kept": kept,
                "quotes": quotes,
                "source_note_ids": note_ids,
                "single_purpose_note_id": single_note,
            }
        )
    return {"space_id": space_id, "pending_count": sum(1 for x in items if not x["kept"]), "kept_count": kept_count, "items": items}


def mark_non_user_kept(store: Any, space_id: str, memory_id: str) -> bool:
    """Persist user decision to keep a non-user memory (isolated from user profile, no longer prompted)."""
    with store.engine.begin() as conn:
        row = conn.execute(
            text("SELECT id, scope_json FROM memories WHERE id = :mid AND space_id = :sid AND status = 'active'"),
            {"mid": memory_id, "sid": space_id},
        ).mappings().first()
        if not row:
            return False
        scope = row["scope_json"]
        if isinstance(scope, str):
            scope = json.loads(scope or "{}")
        scope = dict(scope or {})
        scope["non_user_review"] = "kept"
        conn.execute(
            text("UPDATE memories SET scope_json = CAST(:scope AS jsonb), updated_at = NOW() WHERE id = :mid AND space_id = :sid"),
            {"scope": json.dumps(scope, ensure_ascii=False), "mid": memory_id, "sid": space_id},
        )
    return True


def active_user_preferences(store: Any, space_id: str, *, access_context: AccessContext | None = None) -> list[Any]:
    """Return active, live, user-owned preference cards (strictly excluding non-user cards)."""
    with store.read_conn() as conn:
        rows = conn.execute(
            text("""
                SELECT * FROM memories
                WHERE space_id = :sid AND status = 'active' AND memory_type = 'preference'
                ORDER BY event_time DESC, updated_at DESC, id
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


def compute_preferences_hash(cards: list[Any]) -> str:
    """Deterministic fingerprint of active user preferences; changes on any add/edit/forget."""
    rows = []
    for c in sorted(cards, key=lambda item: item.memory_id):
        payload = c.payload or {}
        rows.append(
            {
                "id": c.memory_id,
                "v": c.version,
                "summary": c.summary,
                "conditions": sorted(str(x) for x in (payload.get("conditions") or [])),
                "exceptions": sorted(str(x) for x in (payload.get("exceptions") or [])),
                "quotes": [ev.quote for ev in c.evidences],
            }
        )
    raw = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode("utf-8")).hexdigest()[:24]


def _full_lossless_statement(card: Any) -> str:
    """Best lossless statement for a preference card, preferring exact source quote if richer."""
    quote = str(card.evidences[-1].quote).strip() if card.evidences else ""
    stmt = statement(card).strip()
    if quote and len(quote) <= 120:
        return quote
    return stmt or str(card.summary or card.title or "").strip()


def _preserves_fidelity(candidate_summary: str, source_cards: list[Any]) -> bool:
    """Ensure the LLM summary did not strip preconditions, exceptions, or negations."""
    cand = candidate_summary.strip()
    if not cand:
        return False
    for c in source_cards:
        payload = c.payload or {}
        src_text = _full_lossless_statement(c)
        for cond in payload.get("conditions") or []:
            cond_s = str(cond).strip()
            if cond_s and len(cond_s) >= 2 and cond_s not in cand:
                return False
        for exc in payload.get("exceptions") or []:
            exc_s = str(exc).strip()
            if exc_s and len(exc_s) >= 2 and exc_s not in cand:
                return False
        # Guard critical negation/boundary markers present in source text.
        src_markers = set(_NEGATION_OR_BOUNDARY_RE.findall(src_text))
        if src_markers:
            # Every negation marker ('不...', '尽量不', '别...', '不要', '不能', '只...') must survive in spirit.
            neg_src = [m for m in src_markers if any(k in m for k in ("不", "别", "勿", "忌", "避免", "只", "仅", "除了"))]
            if neg_src and not any(k in cand for k in ("不", "别", "勿", "忌", "避免", "只", "仅", "除了", "无", "免")):
                return False
        # Prevent extreme lossy compression on single-source items.
        if len(source_cards) == 1 and len(src_text) >= 10 and len(cand) < len(src_text) * 0.55:
            return False
    return True


def _normalize_themes(raw_data: dict[str, Any], cards: list[Any]) -> list[dict[str, Any]]:
    """Validate LLM grouping, enforce fidelity, and guarantee 0% dropped preference cards."""
    by_id = {c.memory_id: c for c in cards}
    covered: set[str] = set()
    themes_by_name: dict[str, list[dict[str, Any]]] = {}

    for entry in raw_data.get("themes") or []:
        if not isinstance(entry, dict):
            continue
        tname = str(entry.get("theme") or "").strip()[:16]
        if not tname:
            continue
        for item in entry.get("items") or []:
            if not isinstance(item, dict):
                continue
            mids = [str(mid) for mid in (item.get("memory_ids") or []) if str(mid) in by_id and str(mid) not in covered]
            if not mids:
                continue
            src_cards = [by_id[mid] for mid in mids]
            summary = str(item.get("summary") or "").strip()
            if not _preserves_fidelity(summary, src_cards):
                # Deterministic lossless fallback: keep exact source statements so zero preconditions are ever lost.
                summary = "；".join(_full_lossless_statement(c).rstrip("。；;") for c in src_cards)
            covered.update(mids)
            themes_by_name.setdefault(tname, []).append(
                {
                    "summary": summary,
                    "memory_ids": mids,
                    "quotes": list(dict.fromkeys(ev.quote for c in src_cards for ev in c.evidences if ev.quote)),
                    "note_ids": list(dict.fromkeys(ev.note_id for c in src_cards for ev in c.evidences if ev.note_id)),
                }
            )

    # Guarantee 0% drop: attach any omitted preference card deterministically.
    for c in cards:
        if c.memory_id not in covered:
            themes_by_name.setdefault("生活", []).append(
                {
                    "summary": _full_lossless_statement(c),
                    "memory_ids": [c.memory_id],
                    "quotes": [ev.quote for ev in c.evidences if ev.quote],
                    "note_ids": [ev.note_id for ev in c.evidences if ev.note_id],
                }
            )

    # Order preset themes first (in preset order), then dynamic themes by descending item count.
    preset_order = {name: i for i, name in enumerate(PRESET_THEMES)}
    # Dynamic theme convergence at scale (>=10 prefs): merge tiny (<3 items) dynamic fragments back into preset "生活"
    # so deleting preferences or rare topics shrinks theme count instead of fragmenting indefinitely.
    if len(cards) >= 10:
        for name in list(themes_by_name.keys()):
            if name not in preset_order:
                cnt = sum(len(it["memory_ids"]) for it in themes_by_name[name])
                if cnt < 3:
                    themes_by_name.setdefault("生活", []).extend(themes_by_name.pop(name))
    ordered_names = sorted(
        themes_by_name.keys(),
        key=lambda n: (0 if n in preset_order else 1, preset_order.get(n, 999), -len(themes_by_name[n]), n),
    )
    return [
        {
            "theme": name,
            "is_dynamic": name not in preset_order,
            "count": sum(len(it["memory_ids"]) for it in themes_by_name[name]),
            "items": themes_by_name[name],
        }
        for name in ordered_names
        if themes_by_name[name]
    ]


class PreferenceThemeOrganizer:
    """Single-mechanism preference theme organizer backed by semantic_profile_projections."""

    def __init__(
        self,
        store: Any,
        llm: LLMHelper | None = None,
        *,
        threshold: int = PREFERENCE_CONSOLIDATION_THRESHOLD,
    ) -> None:
        self.store = store
        self.llm = llm
        self.threshold = max(1, int(threshold))

    def _ensure_space_row(self, conn: Any, space_id: str) -> str:
        self.store.ensure_space(conn, space_id)
        tenant_id = (
            conn.execute(text("SELECT tenant_id FROM spaces WHERE id = :sid"), {"sid": space_id}).scalar_one_or_none()
            or getattr(self.store, "tenant_id", "default")
        )
        return str(tenant_id)

    def get_projection(
        self,
        space_id: str,
        *,
        access_context: AccessContext | None = None,
    ) -> dict[str, Any]:
        cards = active_user_preferences(self.store, space_id, access_context=access_context)
        current_hash = compute_preferences_hash(cards)
        with self.store.read_conn() as conn:
            row = conn.execute(
                text("""
                    SELECT projection_json, status, updated_at, last_error
                    FROM semantic_profile_projections
                    WHERE space_id = :sid AND facet = :facet
                """),
                {"sid": space_id, "facet": PREFERENCE_THEMES_FACET},
            ).mappings().first()
        proj = {}
        if row:
            raw = row["projection_json"]
            proj = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        stored_hash = str(proj.get("source_hash") or "")
        fresh = bool(row and row["status"] == "ready" and stored_hash == current_hash and proj.get("themes"))
        return {
            "space_id": space_id,
            "threshold": self.threshold,
            "preset_themes": list(PRESET_THEMES),
            "active_count": len(cards),
            "needs_consolidation": len(cards) > self.threshold and not fresh,
            "fresh": fresh,
            "status": str(row["status"]) if row else "empty",
            "trigger": str(proj.get("trigger") or ""),
            "updated_at": proj.get("updated_at") or (row["updated_at"].isoformat() if row and row["updated_at"] else None),
            "source_hash": current_hash,
            "themes": proj.get("themes") if fresh else [],
            "dynamic_themes": [t["theme"] for t in (proj.get("themes") or []) if t.get("is_dynamic")] if fresh else [],
            "last_error": row["last_error"] if row else None,
        }

    def mark_dirty_if_needed(self, conn: Any, space_id: str) -> None:
        """Mark projection dirty after preference mutation when active preference count exceeds threshold."""
        count = int(
            conn.execute(
                text("SELECT count(*) FROM memories WHERE space_id = :sid AND status = 'active' AND memory_type = 'preference'"),
                {"sid": space_id},
            ).scalar()
            or 0
        )
        if count <= self.threshold:
            return
        tenant_id = self._ensure_space_row(conn, space_id)
        conn.execute(
            text("""
                INSERT INTO semantic_profile_projections (
                    space_id, facet, tenant_id, projection_json, source_memory_ids_json,
                    processed_revision, target_revision, status, dirty_since, created_at, updated_at
                )
                VALUES (:sid, :facet, :tid, CAST('{}' AS jsonb), CAST('[]' AS jsonb), 0, 1, 'dirty', NOW(), NOW(), NOW())
                ON CONFLICT (space_id, facet) DO UPDATE SET
                    target_revision = semantic_profile_projections.target_revision + 1,
                    status = 'dirty',
                    dirty_since = COALESCE(semantic_profile_projections.dirty_since, NOW()),
                    updated_at = NOW()
            """),
            {"sid": space_id, "facet": PREFERENCE_THEMES_FACET, "tid": tenant_id},
        )

    def consolidate(
        self,
        space_id: str,
        *,
        force: bool = False,
        trigger: str = "manual",
        access_context: AccessContext | None = None,
    ) -> dict[str, Any]:
        cards = active_user_preferences(self.store, space_id, access_context=access_context)
        if not cards:
            return self.get_projection(space_id, access_context=access_context)

        current_hash = compute_preferences_hash(cards)
        existing = self.get_projection(space_id, access_context=access_context)
        if existing["fresh"] and not force:
            return existing
        if not force and len(cards) <= self.threshold:
            return existing

        llm = self.llm or LLMHelper()
        if not llm.enabled:
            raise RuntimeError("偏好主题整理需要已启用的大模型凭证")

        items_payload = [
            {
                "memory_id": c.memory_id,
                "title": c.title,
                "text": _full_lossless_statement(c),
                "conditions": list((c.payload or {}).get("conditions") or []),
                "exceptions": list((c.payload or {}).get("exceptions") or []),
            }
            for c in cards
        ]
        user_msg = json.dumps(
            {
                "preset_themes": list(PRESET_THEMES),
                "total_preferences": len(items_payload),
                "preferences": items_payload,
            },
            ensure_ascii=False,
        )
        raw_reply = llm.chat(
            [{"role": "system", "content": _THEME_PROMPT_SYSTEM}, {"role": "user", "content": user_msg}],
            temperature=0.0,
            max_tokens=8192,
            json_object=True,
        )
        parsed = json.loads(raw_reply)
        themes = _normalize_themes(parsed, cards)
        now_iso = beijing_now_iso()
        projection = {
            "source_hash": current_hash,
            "trigger": trigger,
            "preset_themes": list(PRESET_THEMES),
            "active_count": len(cards),
            "updated_at": now_iso,
            "themes": themes,
        }
        source_ids = [c.memory_id for c in cards]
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
                    "facet": PREFERENCE_THEMES_FACET,
                    "tid": tenant_id,
                    "proj": json.dumps(projection, ensure_ascii=False),
                    "ids": json.dumps(source_ids, ensure_ascii=False),
                },
            )
        return self.get_projection(space_id, access_context=access_context)

    def consolidate_due_spaces(self) -> list[str]:
        """Periodic / over-threshold sweep: consolidate spaces with > threshold user prefs needing refresh."""
        with self.store.read_conn() as conn:
            rows = conn.execute(
                text("""
                    SELECT space_id
                    FROM memories
                    WHERE status = 'active' AND memory_type = 'preference'
                    GROUP BY space_id
                    HAVING count(*) > :threshold
                """),
                {"threshold": self.threshold},
            ).scalars().all()
        updated: list[str] = []
        for sid in rows:
            proj = self.get_projection(str(sid))
            if proj["needs_consolidation"]:
                self.consolidate(str(sid), force=False, trigger="auto_threshold")
                updated.append(str(sid))
        return updated
