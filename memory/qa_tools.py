"""Read-only M9 tools. Only a request-local handle can address a note or a card."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, field_validator, model_validator
from sqlalchemy import text

from core.time_tools import BEIJING_TZ
from memory.access import AccessContext, memory_access_allowed
from memory.pg_evidence_store import RawNoteRecord, mapping_to_note, mappings_to_cards
from memory.pg_hybrid_retrieval import PostgresHybridRetriever

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)]
Handle = Annotated[str, StringConstraints(pattern=r"^[EH][1-9][0-9]{0,2}$")]
OWNER = AccessContext(requester="owner", owner_id="owner")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Search(Strict):
    tool: Literal["search"]
    query: str = Field(min_length=1, max_length=512)


class Source(Strict):
    tool: Literal["read_source", "get_related_notes", "get_memory_history"]
    handle: Handle


class Period(Strict):
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self):
        if not 0 < (self.end - self.start).days <= 3660:
            raise ValueError("expected [start,end), up to ten years")
        return self

    def bounds(self):
        return {k: datetime.combine(v, time.min, BEIJING_TZ) for k, v in (("start", self.start), ("end", self.end))}


class ByTime(Period):
    tool: Literal["search_by_time"]
    clock: Literal["event", "created"]


class Profile(Strict):
    tool: Literal["get_profile"]
    subject: Label
    kind: Literal["all", "preference", "fact"] = "all"
    topic: Label | None = None

    @field_validator("topic", mode="before")
    @classmethod
    def _empty_topic_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


QuadCode = Literal["Q1", "Q2", "Q3", "Q4"]
_QUAD_PREFIX = {"Q1": "Q1", "Q2": "Q2", "Q3": "Q3", "Q4": "Q4"}


def _norm_quad(value: object) -> object:
    if not isinstance(value, str):
        return value
    up = value.strip().upper()
    if len(up) >= 2 and up[:2] in _QUAD_PREFIX and (len(up) == 2 or up[2] in ("_", "-", " ")):
        return up[:2]
    return value


class Tasks(Strict):
    tool: Literal["query_tasks"]
    status: Literal["todo", "done", "cancelled", "closed", "all"] = "todo"
    subject: Label | None = None
    quadrant: QuadCode | None = None
    quadrants: list[QuadCode] = Field(default_factory=list, max_length=4)
    topic: Label | None = None

    @model_validator(mode="before")
    @classmethod
    def _split_multi_quadrant(cls, data: object) -> object:
        if isinstance(data, dict) and isinstance(data.get("quadrant"), str):
            raw = data["quadrant"].replace("，", ",")
            if "," in raw:
                parts = [p.strip() for p in raw.split(",") if p.strip()]
                data = {**data, "quadrant": None, "quadrants": list(data.get("quadrants") or []) + parts}
        return data

    @field_validator("subject", "topic", mode="before")
    @classmethod
    def _empty_opt_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("quadrant", mode="before")
    @classmethod
    def _clean_quadrant(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return _norm_quad(v)

    @field_validator("quadrants", mode="before")
    @classmethod
    def _clean_quadrants(cls, v: object) -> object:
        if isinstance(v, str):
            parts = [p.strip() for p in v.replace("，", ",").split(",") if p.strip()]
            return [_norm_quad(p) for p in parts]
        if isinstance(v, list):
            return [_norm_quad(x) for x in v]
        return v


class Events(Period):
    tool: Literal["aggregate_events"]
    subject: Label
    topic: Label
    other_topics: list[Label] = Field(default_factory=list, max_length=3)


Tool = Annotated[Search | Source | ByTime | Profile | Tasks | Events, Field(discriminator="tool")]
TOOL = TypeAdapter(Tool)
# Also used as the model's compact tool specification. All fields not marked optional are required.
TOOLS = {
    "search": "按内容找独立记录。只要没有明确的同卡或关联边，即使主题相关也用此工具。query 填缺失的具体事实；若首轮出现 retrieval_hints.low_confidence=true，query 必须直接借用 retrieval_hints.catalog_hints 里最相关的用户目录词并可搭配中文同义词，禁止照搬原问句旧词。",
    "read_source": "展开已命中笔记本身的原文，handle 例如 E1。",
    "search_by_time": "查一段时间的笔记清单，发生时间用 event，录入时间用 created。",
    "get_related_notes": "仅沿明确给出的卡片引用或关联边查其他来源笔记。无法按话题或关键词搜索。",
    "query_tasks": "任务与状态清单。status 取 todo 待办、done 仅已完成、cancelled 仅已取消、closed 已完成+已取消合计（同时问已完成和已取消时必须用 closed 或 all）、all 全部。仅按四象限筛选时填 quadrant/quadrants（如 ['Q1','Q2']）；查单个具体任务（或任务名含Q1/Q4季度）时不要填 quadrant；topic 仅在追查某单一具体项目名时选填，严禁把时间词（今天/元旦/截止）、属性词（阻塞/逾期）或对比题的其中一项填进 topic；subject 不填默认查本人，查他人填对方称呼。",
    "get_profile": "人物当前有效的个人信息、工作、生活习惯或偏好。本人填 user；仅查喜好/偏好时 kind 填 preference，问具体领域可填 topic（如 饮食/运动/摄影）。",
    "get_memory_history": "追溯同一张卡片历次修改和旧值，必须选带 card 的 handle。",
    "aggregate_events": "按人和时间统计去重事件次数。topic 为原文短关键词，可用 other_topics 补充其他匹配词，取并集。",
}


class InvalidAction(ValueError):
    pass


class StaleEvidence(Exception):
    pass


@dataclass(frozen=True)
class Piece:
    note: RawNoteRecord
    card: str = ""
    version: int = 0
    label: str = ""
    clue: bool = False
    history: int = 0
    anchor: str = ""

    def fragment(self, size: int):
        content = self.note.visible_content()
        pos = content.find(self.anchor) if self.anchor else 0
        start = max(0, min(pos - 80, len(content) - size))
        return start, content[start : start + size]


@dataclass
class Batch:
    items: list[Piece] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    trace: dict = field(default_factory=dict)


def _label(card):
    from memory.preference_themes import _TOPIC_SUBJECTS, is_non_user_memory
    from memory.profile_view import subject_id

    payload = card["payload"]
    if card["memory_type"] == "task":
        assignee = str(payload.get("assignee") or "self").strip()
        owner_tag = "主体:本人" if subject_id(assignee) == "user" else f"主体:{assignee}"
        due = str(payload.get("due_at") or "")[:16]
        due_part = f" 截止:{due}" if due else ""
        overdue_part = " [已逾期]" if payload.get("is_overdue") else ""
        parts = [owner_tag, "task", str(payload.get("task_status") or ""), str(payload.get("close_reason") or ""), str(payload.get("quadrant") or "")]
        return " ".join(p for p in parts if p) + due_part + overdue_part + " " + card["title"]
    non_user, nu_label, _, _ = is_non_user_memory(card)
    if non_user and nu_label:
        owner_tag = f"主体:{nu_label} "
    else:
        raw_subj = str(payload.get("subject") or "").strip()
        norm_subj = subject_id(raw_subj)
        if norm_subj == "user" and raw_subj.casefold() not in _TOPIC_SUBJECTS:
            owner_tag = "主体:本人 "
        elif raw_subj and raw_subj.casefold() not in _TOPIC_SUBJECTS:
            owner_tag = f"主体:{raw_subj} "
        else:
            owner_tag = ""
    return owner_tag + card["memory_type"] + " " + card["summary"][:200]


class ReadTools:
    def __init__(self, retriever: PostgresHybridRetriever, space_id: str):
        self.ret = retriever
        self.sid = space_id

    def search(self, query, *, initial=False):
        data = self.ret.search_evidence(
            self.sid, query, top_k=10, access_context=OWNER, enable_compound_split=initial
        )
        notes = {note.note_id: note for note in data["notes"]}
        cards = self.card_sources(data["cards"], notes)
        # Keep initial note order and card handles; remaining cards are independently addressable.
        by_note = {}
        for piece in cards:
            by_note.setdefault(piece.note.note_id, piece)
        items = [by_note.get(n.note_id, Piece(n)) for n in notes.values()]
        items += [p for p in cards if p != by_note.get(p.note.note_id)]
        effective_k = int(data.get("effective_k") or 10)
        if data.get("confidence_band") == "mid_expand" and cards:
            # Guarantee structured memory cards keep a floor of up to 6 slots inside the dynamic window
            # so noisy raw notes never crowd out verified cards.
            card_floor = min(6, len(cards))
            top_window = items[:effective_k]
            top_cards = [p for p in top_window if p.card]
            if len(top_cards) < card_floor:
                extra_cards = [p for p in items[effective_k:] if p.card][: card_floor - len(top_cards)]
                if extra_cards:
                    keep_plain = max(0, effective_k - len(top_cards) - len(extra_cards))
                    reordered = []
                    plain_kept = 0
                    for p in top_window:
                        if p.card:
                            reordered.append(p)
                        elif plain_kept < keep_plain:
                            reordered.append(p)
                            plain_kept += 1
                    reordered.extend(extra_cards)
                    seen_obj = {id(p) for p in reordered}
                    reordered.extend(p for p in items if id(p) not in seen_obj)
                    items = reordered
        items += [Piece(n, clue=True) for n in data["clues"]]
        facts = {
            k: data[k]
            for k in ("confidence_band", "top1_score", "effective_k", "low_confidence", "catalog_hints")
            if k in data
        }
        trace = {
            k: data[k]
            for k in ("pre", "top", "scores", "subqueries", "confidence_band", "top1_score", "effective_k", "low_confidence")
            if k in data
        }
        if data.get("catalog_hints"):
            trace["catalog_hints_count"] = len(data["catalog_hints"])
        return Batch(items, facts=facts, trace=trace)

    def card_sources(self, cards, notes=None):
        if notes is None:
            ids = {e["note_id"] for c in cards for e in c["evidences"]}
            notes = self.ret._live_notes(self.sid, ids)
        out = []
        for c in cards:
            if c["space_id"] != self.sid or c["status"] != "active" or not memory_access_allowed(c, OWNER):
                continue
            for e in c["evidences"]:
                n = notes.get(e["note_id"])
                if n and n.revision == e["note_revision"] and e["quote"] and e["quote"] in n.visible_content():
                    out.append(Piece(n, c["memory_id"], c["version"], _label(c), anchor=e["quote"]))
                    break
        return out

    def execute(self, action: Tool, handles: dict[str, Piece]):
        if isinstance(action, Search):
            return self.search(action.query)
        if isinstance(action, Source):
            item = handles.get(action.handle)
            if not item:
                raise InvalidAction("Unknown source handle")
            if action.tool == "read_source":
                live = self.ret._live_notes(self.sid, [item.note.note_id]).get(item.note.note_id)
                if not live or live.revision != item.note.revision or live.visible_content() != item.note.visible_content():
                    raise StaleEvidence
                # Re-reading a weak hit alone does not raise its confidence.
                return Batch([item])
            if action.tool == "get_related_notes":
                return self.related(item)
            return self.history(item)
        if isinstance(action, ByTime):
            col = "event_time" if action.clock == "event" else "created_at"
            with self.ret.store.read_conn() as conn:
                rows = (
                    conn.execute(
                        text(f"""SELECT * FROM notes WHERE space_id=:sid AND NOT is_forgotten
                    AND sensitivity='normal' AND {col}>=:start AND {col}<:end
                    ORDER BY {col}, id LIMIT 11"""),
                        dict(sid=self.sid, **action.bounds()),
                    )
                    .mappings()
                    .all()
                )
            return Batch([Piece(mapping_to_note(r)) for r in rows[:10]], {"clock": action.clock, "more": len(rows) > 10})
        if isinstance(action, Tasks):
            from memory.profile_view import subject_id

            cancelled = action.status == "cancelled"
            want_quads = list(dict.fromkeys(([action.quadrant] if action.quadrant else []) + list(action.quadrants or [])))
            if action.subject and action.subject.strip().casefold() == "all":
                subjects = None
            elif action.subject:
                subjects = {subject_id(action.subject)}
            else:
                # Default to current user's own tasks so third-party tasks (e.g. 小赵) don't pollute personal todos.
                subjects = {"user"}

            cards, total = self.ret.query_tasks(
                self.sid,
                task_status="done" if cancelled or action.status == "closed" else action.status,
                close_reason="cancelled" if cancelled else "completed" if action.status == "done" else "",
                subjects=subjects,
                quadrants=want_quads,
                access_context=OWNER,
                limit=200 if action.topic else 120,
            )
            topic_q = (action.topic or "").strip().casefold()
            topic_matched_count: int | None = None
            _BLOCKER_TOPIC_CUES = ("阻塞", "卡点", "卡住", "阻断", "blocker")
            if topic_q:
                import re as _re

                tokens = [tok for tok in topic_q.replace("，", " ").replace(",", " ").split() if tok]
                ascii_parts = [p for p in _re.findall(r"[a-z0-9_-]{2,}", topic_q)]
                cjk_runs = _re.findall(r"[\u4e00-\u9fff]{2,}", topic_q)
                cjk_bigrams = [run[i : i + 2] for run in cjk_runs for i in range(len(run) - 1)]
                sub_units = list(dict.fromkeys(ascii_parts + cjk_bigrams))
                want_blockers = any(cue in topic_q for cue in _BLOCKER_TOPIC_CUES)

                def _match_task(c: dict) -> int:
                    p = c.get("payload") or {}
                    quotes = " ".join(str(e.get("quote") or "") for e in (c.get("evidences") or []))
                    hay = " ".join([
                        str(c.get("title") or ""),
                        str(c.get("summary") or ""),
                        str(p.get("location") or ""),
                        " ".join(str(x) for x in (p.get("blockers") or [])),
                        " ".join(str(x) for x in (p.get("progress_notes") or [])),
                        quotes,
                    ]).casefold()
                    score = 0
                    if want_blockers and p.get("blockers"):
                        score += 200
                    if topic_q in hay:
                        score += 100
                    elif len(tokens) > 1 and any(tok in hay for tok in tokens):
                        score += 20 * sum(1 for tok in tokens if tok in hay)
                    elif sub_units:
                        hits = sum(1 for u in sub_units if u in hay)
                        # Match reordered long Chinese/mixed phrases (e.g. "海外支付网关Webhook回调联调"
                        # vs "联调海外支付网关Webhook回调") while staying zero on truly absent topics ("潜水证").
                        if (len(sub_units) >= 3 and hits / len(sub_units) >= 0.5) or (
                            len(sub_units) < 3 and hits == len(sub_units)
                        ):
                            score += 10 * hits
                    return score

                scored_pairs = [(_match_task(c), idx, c) for idx, c in enumerate(cards)]
                matched = [pair for pair in scored_pairs if pair[0] > 0]
                topic_matched_count = len(matched)
                if matched:
                    # Soft-boost matching tasks to the front while preserving remaining tasks in scope
                    # so partial/multi-item/meta topics never drop real tasks.
                    matched.sort(key=lambda t: (-t[0], t[1]))
                    matched_ids = {t[2]["memory_id"] for t in matched}
                    rest = [c for c in cards if c["memory_id"] not in matched_ids]
                    cards = [t[2] for t in matched] + rest
            cards = cards[:120]
            quad_order = ("Q1_do_first", "Q2_schedule", "Q3_delegate", "Q4_eliminate")
            quad_meta = {
                "Q1_do_first": ("Q1", "Q1（紧急且重要·优先处理）"),
                "Q2_schedule": ("Q2", "Q2（重要不紧急·计划推进）"),
                "Q3_delegate": ("Q3", "Q3（紧急不重要·委派跟进）"),
                "Q4_eliminate": ("Q4", "Q4（不急不重要·观察暂缓）"),
            }
            grouped: dict[str, list[dict]] = {q: [] for q in quad_order}
            for c in cards:
                p = c.get("payload") or {}
                qcode = str(p.get("quadrant") or "Q4_eliminate")
                if qcode not in grouped:
                    qcode = "Q4_eliminate"
                item = {
                    "memory_id": c["memory_id"],
                    "title": c["title"],
                    "status": p.get("task_status", "todo"),
                    "close_reason": p.get("close_reason") or "",
                    "due_at": str(p.get("due_at") or "")[:16],
                    "is_overdue": bool(p.get("is_overdue")),
                    "assignee": "本人" if subject_id(p.get("assignee")) == "user" else str(p.get("assignee") or ""),
                }
                if p.get("blockers"):
                    item["blockers"] = list(p["blockers"])
                if p.get("progress_notes"):
                    item["progress_notes"] = list(p["progress_notes"])
                if p.get("location"):
                    item["location"] = str(p["location"])
                grouped[qcode].append(item)
            task_quadrants = []
            counts_by_quadrant = {}
            for qcode in quad_order:
                short, label = quad_meta[qcode]
                items = grouped[qcode]
                if items:
                    counts_by_quadrant[short] = len(items)
                    task_quadrants.append({"quadrant": short, "label": label, "count": len(items), "items": items})
            counts_by_close_reason: dict[str, int] = {}
            for c in cards:
                p = c.get("payload") or {}
                cr = str(p.get("close_reason") or "").strip()
                if cr:
                    counts_by_close_reason[cr] = counts_by_close_reason.get(cr, 0) + 1
            facts = {
                "matching_tasks": total,
                "counts_by_quadrant": counts_by_quadrant,
                "task_quadrants": task_quadrants,
                "more": total > len(cards),
            }
            if topic_matched_count is not None:
                facts["topic_matched"] = topic_matched_count
            if counts_by_close_reason:
                facts["counts_by_close_reason"] = counts_by_close_reason
            return Batch(self.card_sources(cards), facts)
        if isinstance(action, Profile):
            from memory.preference_themes import PreferenceThemeOrganizer
            from memory.profile_view import subject_id

            result = self.ret.profile(self.sid, action.subject, access_context=OWNER)
            all_items = list(result["items"])
            if action.kind == "preference":
                selected_all = [c for c in all_items if c.get("memory_type") == "preference"]
            elif action.kind == "fact":
                selected_all = [c for c in all_items if c.get("memory_type") != "preference"]
            else:
                # Prioritize preference cards ahead of generic semantic facts so preferences are never crowded out.
                prefs = [c for c in all_items if c.get("memory_type") == "preference"]
                others = [c for c in all_items if c.get("memory_type") != "preference"]
                selected_all = prefs + others

            facts: dict = {"conflicts": len(result["conflicts"]), "total_items": len(selected_all)}
            cap = 10
            topic_q = (action.topic or "").strip().casefold()
            if subject_id(action.subject) == "user" and action.kind in ("all", "preference"):
                proj = PreferenceThemeOrganizer(self.ret.store).get_projection(self.sid, access_context=OWNER)
                if proj["fresh"] and proj["themes"]:
                    themes_use = proj["themes"]
                    if len(topic_q) >= 2:
                        # Narrow ONLY when topic explicitly names an existing high-level theme
                        # (e.g. "饮食", "摄影", "运动"). Cross-theme keywords like "座位" or "晚上"
                        # intentionally keep all themes so the model scans across themes without loss.
                        matched_themes = [
                            t for t in themes_use
                            if topic_q == str(t["theme"]).casefold()
                            or str(t["theme"]).casefold() in topic_q
                            or topic_q in str(t["theme"]).casefold()
                        ]
                        if matched_themes:
                            themes_use = matched_themes
                            allowed_mids = {mid for t in matched_themes for it in t.get("items") or [] for mid in it.get("memory_ids") or []}
                            filtered_by_topic = [c for c in selected_all if c.get("memory_id") in allowed_mids]
                            if filtered_by_topic:
                                selected_all = filtered_by_topic
                    facts["preference_themes"] = [
                        {
                            "theme": t["theme"],
                            "is_dynamic": t["is_dynamic"],
                            "items": [{"summary": it["summary"], "memory_ids": it["memory_ids"]} for it in t["items"]],
                        }
                        for t in themes_use
                    ]
                    cap = 120
                elif action.kind == "preference":
                    if topic_q:
                        matched = [c for c in selected_all if topic_q in (c.get("title", "") + " " + c.get("summary", "")).casefold()]
                        if matched:
                            selected_all = matched
                    cap = 120
            elif action.kind == "fact":
                if topic_q:
                    tokens = [tok for tok in topic_q.replace("，", " ").replace(",", " ").split() if tok]
                    def _fact_score(c: dict) -> int:
                        p = c.get("payload") or {}
                        hay = " ".join([
                            str(c.get("title") or ""),
                            str(c.get("summary") or ""),
                            str(p.get("value") or ""),
                            " ".join(str(a) for a in (p.get("search_aliases") or [])),
                        ]).casefold()
                        if topic_q in hay:
                            return 100
                        return sum(10 for tok in tokens if tok in hay)
                    scored = [(_fact_score(c), i, c) for i, c in enumerate(selected_all)]
                    matched = [t for t in scored if t[0] > 0]
                    if matched:
                        matched.sort(key=lambda t: (-t[0], t[1]))
                        mids = {t[2]["memory_id"] for t in matched}
                        selected_all = [t[2] for t in matched] + [c for c in selected_all if c["memory_id"] not in mids]
                cap = 60
            chosen = selected_all[:cap]
            facts["more"] = len(selected_all) > len(chosen)
            return Batch(self.card_sources(chosen), facts)
        if isinstance(action, Events):
            return self.events(action)
        raise InvalidAction("Unknown tool")

    def related(self, item):
        # Follow actual edges only. Neither nearby timestamps nor similar names establish a relation.
        with self.ret.store.read_conn() as conn:
            rows = (
                conn.execute(
                    text("""
                WITH seeds AS (
                  SELECT m.id FROM memories m JOIN memory_sources s ON s.memory_id=m.id
                  WHERE m.space_id=:sid AND m.status='active' AND s.note_id=:nid AND s.note_revision=:rev
                ), linked AS (
                  SELECT id FROM seeds UNION
                  SELECT target_memory_id FROM memory_relations WHERE space_id=:sid AND source_memory_id IN (SELECT id FROM seeds)
                  UNION SELECT source_memory_id FROM memory_relations WHERE space_id=:sid AND target_memory_id IN (SELECT id FROM seeds)
                )
                SELECT * FROM memories WHERE id IN (SELECT id FROM linked) AND space_id=:sid AND status='active'
                ORDER BY updated_at DESC,id LIMIT 32
            """),
                    dict(sid=self.sid, nid=item.note.note_id, rev=item.note.revision),
                )
                .mappings()
                .all()
            )
            cards = [c.to_dict() for c in mappings_to_cards(conn, rows) if memory_access_allowed(c, OWNER)]
        others = [dict(c, evidences=[ev]) for c in cards for ev in c["evidences"] if ev["note_id"] != item.note.note_id]
        pieces = self.card_sources(others)
        unique = {p.note.note_id: p for p in pieces}
        return Batch(list(unique.values())[:10], {"more": len(unique) > 10 or len(rows) == 32})

    def history(self, item):
        if not item.card or item.clue:
            raise InvalidAction("History requires an exposed memory card")
        versions = self.ret.get_memory_history(self.sid, item.card)
        notes = self.ret._live_notes(self.sid, {e["note_id"] for v in versions for e in v["evidences"]})
        pieces = []
        for v in reversed(versions):
            refs = v["evidences"]
            if refs and all(
                (n := notes.get(e["note_id"])) and n.revision == e["note_revision"] and e["quote"] and e["quote"] in n.visible_content()
                for e in refs
            ):
                ev = refs[0]
                pieces.append(
                    Piece(
                        notes[ev["note_id"]],
                        item.card,
                        item.version,
                        f"history v{v['version']} {v['event_time']} {v['summary'][:220]}",
                        history=v["version"],
                        anchor=ev["quote"],
                    )
                )
        return Batch(pieces[:10], {"more": len(pieces) > 10})

    def events(self, action):
        params = dict(sid=self.sid, person=action.subject, topics=[action.topic, *action.other_topics], **action.bounds())
        with self.ret.store.read_conn() as conn:
            rows = (
                conn.execute(
                    text("""
                SELECT * FROM memories WHERE space_id=:sid AND status='active' AND memory_type='episodic'
                  AND lower(subject)=lower(:person) AND event_time>=:start AND event_time<:end
                  AND EXISTS (SELECT FROM unnest(CAST(:topics AS text[])) AS t(word)
                              WHERE strpos(lower(content),lower(t.word))>0)
                ORDER BY event_time,id LIMIT 101
            """),
                    params,
                )
                .mappings()
                .all()
            )
            cards = [c.to_dict() for c in mappings_to_cards(conn, rows[:100]) if memory_access_allowed(c, OWNER)]
            # Include raw observations even when extraction was held for review. They are not a counter.
            raw = (
                conn.execute(
                    text("""
                SELECT * FROM notes n WHERE n.space_id=:sid AND n.sensitivity='normal' AND NOT n.is_forgotten
                  AND n.event_time>=:start AND n.event_time<:end
                  AND (:person='user' OR strpos(lower(n.text),lower(:person))>0)
                  AND EXISTS (SELECT FROM unnest(CAST(:topics AS text[])) t(word)
                              WHERE strpos(lower(n.text),lower(t.word))>0)
                ORDER BY event_time,id LIMIT 32
            """),
                    params,
                )
                .mappings()
                .all()
            )
        pieces = self.card_sources(cards)
        # Stable exact identities only. No inferred co-reference across days or paraphrases.
        keys = {c["memory_id"]: (c["event_time"], " ".join(c["summary"].casefold().split())) for c in cards}
        events = {keys[p.card]: p for p in pieces}
        covered = {p.note.note_id for p in pieces}
        mentions = []
        for row in raw:
            note = mapping_to_note(row)
            if note.note_id in covered:
                continue
            for line in note.visible_content().splitlines():
                if action.subject != "user" and action.subject.casefold() not in line.casefold():
                    continue
                if any(word.casefold() in line.casefold() for word in params["topics"]):
                    mentions.append(Piece(note, label="raw mention, verify speaker and event", anchor=line))
                    break
        # Do not let several cards derived from one note crowd out an independent mention.
        distinct = {}
        for p in events.values():
            distinct.setdefault(p.note.note_id, p)
        items = list(distinct.values()) + mentions
        items.sort(key=lambda p: p.note.event_time)
        return Batch(
            items[:10],
            {
                "distinct_records": len(events),
                "additional_mentions": len(mentions),
                "more": len(items) > 10 or len(rows) > 100 or len(raw) == 32,
                "basis": "Exact time and normalized text deduplicate cards only. Verify events across sources. "
                "Mentions or several cards from one occasion do not prove separate events.",
            },
        )

    def validate(self, pieces):
        """Check all material exposed to the model, including non-citable hints, at one PG snapshot."""
        if not pieces:
            return
        with self.ret.store.read_conn() as conn:
            conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            notes = {
                r["id"]: mapping_to_note(r)
                for r in conn.execute(
                    text("""
                SELECT * FROM notes WHERE space_id=:sid AND id=ANY(:ids) AND NOT is_forgotten AND sensitivity='normal'
            """),
                    dict(sid=self.sid, ids=list({p.note.note_id for p in pieces})),
                ).mappings()
            }
            ids = list({p.card for p in pieces if p.card})
            versions = {}
            if ids:
                rows = (
                    conn.execute(
                        text("SELECT * FROM memories WHERE space_id=:sid AND id=ANY(:ids) AND status='active'"), dict(sid=self.sid, ids=ids)
                    )
                    .mappings()
                    .all()
                )
                versions = {c.memory_id: c.version for c in mappings_to_cards(conn, rows) if memory_access_allowed(c, OWNER)}
            history = set()
            if any(p.history for p in pieces):
                history = set(
                    conn.execute(
                        text("""SELECT memory_id,version FROM memory_versions
                    WHERE memory_id=ANY(:ids) AND status='active'"""),
                        dict(ids=ids),
                    ).all()
                )
            for p in pieces:
                n = notes.get(p.note.note_id)
                if not n or n.revision != p.note.revision or n.visible_content() != p.note.visible_content():
                    raise StaleEvidence
                if p.card and versions.get(p.card) != p.version:
                    raise StaleEvidence
                if p.history and (p.card, p.history) not in history:
                    raise StaleEvidence
