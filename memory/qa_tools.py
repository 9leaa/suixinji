"""Read-only M9 tools. Only a request-local handle can address a note or a card."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator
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


class Tasks(Strict):
    tool: Literal["query_tasks"]
    status: Literal["todo", "done", "cancelled", "closed", "all"] = "todo"
    subject: Label | None = None
    quadrant: Literal["Q1", "Q2", "Q3", "Q4"] | None = None


class Events(Period):
    tool: Literal["aggregate_events"]
    subject: Label
    topic: Label
    other_topics: list[Label] = Field(default_factory=list, max_length=3)


Tool = Annotated[Search | Source | ByTime | Profile | Tasks | Events, Field(discriminator="tool")]
TOOL = TypeAdapter(Tool)
# Also used as the model's compact tool specification. All fields not marked optional are required.
TOOLS = {
    "search": "按内容找独立记录。只要没有明确的同卡或关联边，即使主题相关也用此工具。query 填缺失的具体事实。",
    "read_source": "展开已命中笔记本身的原文，handle 例如 E1。",
    "search_by_time": "查一段时间的笔记清单，发生时间用 event，录入时间用 created。",
    "get_related_notes": "仅沿明确给出的卡片引用或关联边查其他来源笔记。无法按话题或关键词搜索。",
    "query_tasks": "任务与状态清单。todo 待办、done 已完成、cancelled 已取消、closed 两者合计、all 全部。可筛选象限与负责人。",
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
        return " ".join(str(payload.get(k) or "") for k in ("task_status", "close_reason", "quadrant", "assignee")) + " " + card["title"]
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
        items += [Piece(n, clue=True) for n in data["clues"]]
        return Batch(items, trace={k: data[k] for k in ("pre", "top", "scores", "subqueries")})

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
            cancelled = action.status == "cancelled"
            cards, total = self.ret.query_tasks(
                self.sid,
                task_status="done" if cancelled or action.status == "closed" else action.status,
                close_reason="cancelled" if cancelled else "completed" if action.status == "done" else "",
                subjects={action.subject.lower()} if action.subject else None,
                quadrants=[action.quadrant] if action.quadrant else [],
                access_context=OWNER,
                limit=10,
            )
            return Batch(self.card_sources(cards), {"matching_tasks": total, "more": total > len(cards)})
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
