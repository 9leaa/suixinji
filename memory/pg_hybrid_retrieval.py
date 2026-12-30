"""PostgreSQL + pgvector hybrid retrieval, date-range note lookup, live 4-quadrant tasks, and grounded QA.

Runs entirely against Suixinji's host PostgreSQL tables (`notes`, `note_embeddings`,
`memories`, `memory_vectors`, `memory_versions`, `memory_sources`) with strict
`space_id` + `AccessContext` isolation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
import json
import re
import time
from typing import Any

from sqlalchemy import text

from core.time_tools import beijing_now, parse_iso_datetime, to_beijing
from memory.access import AccessContext, memory_access_allowed
from memory import grounded_answers as answers
from memory.fts_tokenizer import extract_query_terms
from memory.models import PermissionDeniedError
from memory.pg_evidence_store import (
    MemoryCardView,
    PostgresEvidenceStore,
    RawNoteRecord,
    _as_dt,
    _iso_beijing,
    _vector_literal,
    mappings_to_cards,
    mapping_to_note,
)
from memory.task_quadrants import normalize_quadrant_code, project_live_task_payload


_USE_STORE = object()
_HISTORY_CUES = (
    "历史", "以前", "之前", "曾经", "过去", "变迁", "变化", "改过", "最早",
    "演进", "那时", "原来", "后来", "原先", "最初", "上一个", "history", "previously", "used to",
)


@dataclass(frozen=True)
class RankedMemoryHit:
    card: MemoryCardView
    rrf_score: float
    bm25_rank: int | None
    bm25_score: float
    vector_rank: int | None
    vector_score: float
    rerank_score: float | None = None
    rerank_logit: float | None = None
    pre_rerank_rank: int | None = None
    final_score: float = 0.0
    source_rank: int | None = None
    # Retain the individual CE probabilities for clause-level answer checks.
    # A high score on one part of the question cannot certify another part.
    clause_scores: tuple[tuple[str, float], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.card.memory_id,
            "source_rank": self.source_rank,
            "memory": self.card.to_dict(),
            "rrf_score": round(self.rrf_score, 6),
            "bm25_rank": self.bm25_rank,
            "bm25_score": round(self.bm25_score, 4),
            "vector_rank": self.vector_rank,
            "vector_score": round(self.vector_score, 4),
            "rerank_score": round(self.rerank_score, 4) if self.rerank_score is not None else None,
            "rerank_logit": round(self.rerank_logit, 4) if self.rerank_logit is not None else None,
            "pre_rerank_rank": self.pre_rerank_rank,
            "final_score": round(self.final_score or self.rrf_score, 6),
        }


@dataclass(frozen=True)
class RankedNoteHit:
    note: RawNoteRecord
    rrf_score: float
    bm25_rank: int | None
    bm25_score: float
    vector_rank: int | None
    vector_score: float
    rerank_score: float | None = None
    rerank_logit: float | None = None
    pre_rerank_rank: int | None = None
    final_score: float = 0.0
    clause_scores: tuple[tuple[str, float], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.note.note_id,
            "note": self.note.to_dict(),
            "rrf_score": round(self.rrf_score, 6),
            "bm25_rank": self.bm25_rank,
            "bm25_score": round(self.bm25_score, 4),
            "vector_rank": self.vector_rank,
            "vector_score": round(self.vector_score, 4),
            "rerank_score": round(self.rerank_score, 4) if self.rerank_score is not None else None,
            "rerank_logit": round(self.rerank_logit, 4) if self.rerank_logit is not None else None,
            "pre_rerank_rank": self.pre_rerank_rank,
            "final_score": round(self.final_score or self.rrf_score, 6),
        }


def detect_query_mode(question: str) -> str:
    q = str(question or "").lower()
    historical = any(cue in q for cue in _HISTORY_CUES) or answers.asks_original_deadline(q)
    return "history" if historical or re.search(r"(?:19|20)\d{2}年", q) else "current"


def _build_pg_or_tsquery(query: str) -> str:
    terms = extract_query_terms(query)
    if not terms:
        return ""
    safe_terms = [t.replace("'", "") for t in terms if t.replace("'", "")]
    return " | ".join(safe_terms)


_FOCUS_ATTR_PATTERNS = (
    re.compile(r"(?:哪一本|哪一家|哪家|哪位|哪款|哪种)(?P<attr>[\u4e00-\u9fffA-Za-z0-9]{2,6})"),
    re.compile(r"(?:的|里)(?P<attr>[\u4e00-\u9fffA-Za-z0-9]{2,8}?)(?:是(?:多少|什么|谁|哪)|叫什么|在哪里|在哪儿|有哪些)"),
    re.compile(r"(?P<attr>[\u4e00-\u9fffA-Za-z0-9]{2,5}?)(?:叫什么名字|手机号是多少|房间号是多少|电话是多少|地址在哪里)"),
)
_GENERIC_FOCUS_WORDS = frozenset(
    {"什么", "哪里", "哪儿", "多少", "情况", "安排", "计划", "内容", "原因", "方式", "城市", "时间", "日期", "地方", "事情", "记录", "要求", "偏好", "习惯", "讲究", "分别", "各自"}
)


def _extract_focus_attribute(question: str) -> str:
    q = str(question or "")
    for pat in _FOCUS_ATTR_PATTERNS:
        m = pat.search(q)
        if not m:
            continue
        # A second predicate may come directly after the requested noun.
        # Never require a truncated verb or question word as part of its name.
        attr = re.split(r"担任|任职|负责|就职|上班|从事|在哪|叫什|是什|干活|工作|务工", m.group("attr").strip(), maxsplit=1)[0]
        if len(attr) >= 2 and attr not in _GENERIC_FOCUS_WORDS:
            return attr
    return ""


def _round_robin_top_k(
    fused: list[Any],
    per_subquery_ids: list[list[str]],
    id_getter: Any,
    top_k: int,
) -> list[Any]:
    """Guarantee top-hit coverage across compound sub-queries before filling remaining slots by RRF."""
    if len(per_subquery_ids) <= 1 or top_k <= 1:
        return fused[:top_k]
    by_id = {id_getter(item): item for item in fused}
    selected: list[Any] = []
    seen: set[str] = set()
    # Reserve up to 2 top hits per child sub-query (skip index 0 which is the full query)
    child_lists = [ids for ids in per_subquery_ids[1:] if ids]
    for depth in range(2):
        for ids in child_lists:
            if len(selected) >= top_k:
                break
            for doc_id in ids[depth:]:
                if doc_id in by_id and doc_id not in seen:
                    seen.add(doc_id)
                    selected.append(by_id[doc_id])
                    break
    for item in fused:
        if len(selected) >= top_k:
            break
        doc_id = id_getter(item)
        if doc_id not in seen:
            seen.add(doc_id)
            selected.append(item)
    return selected[:top_k]


class PostgresHybridRetriever:
    """RRF hybrid search + exact date/task tools + current/history evidence assembly over PG."""

    def __init__(
        self,
        store: PostgresEvidenceStore,
        *,
        rrf_k: int = 60,
        reranker: Any = _USE_STORE,
        llm_verifier: Any = None,
        rerank_min_prob: float = 0.08,
        abstain_rerank_threshold: float = 0.28,
    ) -> None:
        self.store = store
        self.rrf_k = int(rrf_k)
        self.reranker = reranker if reranker is not _USE_STORE else getattr(store, "reranker", None)
        self.llm_verifier = llm_verifier
        self.rerank_min_prob = float(rerank_min_prob)
        self.abstain_rerank_threshold = float(abstain_rerank_threshold)

    def _rerank(self, queries, pools, top_k):
        """Share the CE calls across cards and notes, keeping each pool's own RRF scale."""
        groups = [hits for hits, _ in pools]
        docs = [h.card.searchable_text(for_rerank=True) if isinstance(h, RankedMemoryHit) else h.note.visible_content()
                for hits in groups for h in hits]
        if self.reranker is None or not docs:
            return [hits[:top_k] for hits in groups]
        scores = [self.reranker.score_pairs(query, docs) for query in queries]
        if scores[0] is None:
            return [hits[:top_k] for hits in groups]
        scored = [(q, score) for q, score in zip(queries, scores, strict=True) if score is not None]
        scores = [score for _, score in scored]
        out, offset = [], 0
        for hits, trace in pools:
            max_rrf = max((h.rrf_score for h in hits), default=1.0) or 1.0
            ranked = []
            for i, hit in enumerate(hits, offset):
                prob, logit = max((p[i], lg[i]) for p, lg in scores)
                final = 0.58 * prob + 0.22 * max(0, hit.vector_score) + 0.20 * hit.rrf_score / max_rrf
                if len(queries) > 1:
                    hit = replace(hit, clause_scores=tuple((q, p[i]) for q, (p, _) in scored))
                ranked.append(replace(hit, pre_rerank_rank=i-offset+1, rerank_score=prob,
                                      rerank_logit=logit, final_score=final))
            ranked.sort(key=lambda h: (h.final_score, h.rerank_score, h.rrf_score), reverse=True)
            if len(scores) > 1:
                def identity(h):
                    return h.card.memory_id if isinstance(h, RankedMemoryHit) else h.note.note_id
                per_query = [[identity(h) for h in ranked]]
                for probs, _ in scores[1:]:
                    order = sorted(range(len(hits)), key=lambda k: probs[offset+k], reverse=True)
                    per_query.append([identity(hits[k]) for k in order])
                ranked = _round_robin_top_k(ranked, per_query, identity, top_k)
            offset += len(hits)
            trace["rerank_applied"] = bool(hits)
            trace["rerank_model"] = getattr(self.reranker, "active_model", "cross-encoder")
            out.append(ranked[:top_k])
        return out

    def _search_memories_single(
        self,
        space_id: str,
        query: str,
        *,
        memory_type: str = "",
        pool_size: int = 32,
        min_vector_score: float = 0.25,
        access_context: AccessContext | dict[str, Any] | None = None,
    ) -> tuple[list[tuple[MemoryCardView, float]], list[tuple[MemoryCardView, float]]]:
        tsq = _build_pg_or_tsquery(query)
        qvec = _vector_literal(self.store.embed_text(query, is_query=True))
        bm25_hits: list[tuple[MemoryCardView, float]] = []
        vec_hits: list[tuple[MemoryCardView, float]] = []

        with self.store.read_conn() as conn:
            if tsq:
                type_sql = "AND m.memory_type = :mtype" if memory_type else ""
                params: dict[str, Any] = {"sid": space_id, "tsq": tsq, "lim": pool_size}
                if memory_type:
                    params["mtype"] = memory_type
                rows = conn.execute(
                    text(
                        f"""
                        SELECT m.*,
                               (2.2 * ts_rank_cd(to_tsvector('simple', coalesce(m.fts_title_tokens, '')), to_tsquery('simple', :tsq))
                                + ts_rank_cd(to_tsvector('simple', coalesce(m.fts_body_tokens, '')), to_tsquery('simple', :tsq))) AS lex_score
                        FROM memories m
                        WHERE m.space_id = :sid
                          AND m.status = 'active'
                          {type_sql}
                          AND to_tsvector('simple', coalesce(m.fts_title_tokens, '') || ' ' || coalesce(m.fts_body_tokens, ''))
                              @@ to_tsquery('simple', :tsq)
                        ORDER BY lex_score DESC, m.updated_at DESC
                        LIMIT :lim
                        """
                    ),
                    params,
                ).mappings().all()
            else:
                rows = []

            type_sql = "AND m.memory_type = :mtype" if memory_type else ""
            vparams: dict[str, Any] = {"model": self.store.embed_model_name, "sid": space_id, "qvec": qvec, "lim": pool_size, "min_sim": min_vector_score}
            if memory_type:
                vparams["mtype"] = memory_type
            vrows = conn.execute(
                text(
                    f"""
                    SELECT m.*, (1.0 - (mv.embedding <=> CAST(:qvec AS vector))) AS sim
                    FROM memory_vectors mv
                    JOIN memories m ON m.id = mv.memory_id
                    WHERE m.space_id = :sid
                      AND m.status = 'active'
                      AND mv.status = 'ready' AND mv.model = :model
                      AND mv.embedding IS NOT NULL
                      {type_sql}
                      AND (1.0 - (mv.embedding <=> CAST(:qvec AS vector))) >= :min_sim
                    ORDER BY mv.embedding <=> CAST(:qvec AS vector) ASC
                    LIMIT :lim
                    """
                ),
                vparams,
            ).mappings().all()
            unique = {r["id"]: r for r in (*rows, *vrows)}
            cards = {card.memory_id: card for card in mappings_to_cards(conn, list(unique.values()))
                     if access_context is None or memory_access_allowed(card, access_context)}
            bm25_hits = [(cards[r["id"]], float(r["lex_score"])) for r in rows if r["id"] in cards]
            vec_hits = [(cards[r["id"]], float(r["sim"])) for r in vrows if r["id"] in cards]

        return bm25_hits, vec_hits

    def _search_notes_single(
        self,
        space_id: str,
        query: str,
        *,
        pool_size: int = 28,
        min_vector_score: float = 0.25,
    ) -> tuple[list[tuple[RawNoteRecord, float]], list[tuple[RawNoteRecord, float]]]:
        tsq = _build_pg_or_tsquery(query)
        qvec = _vector_literal(self.store.embed_text(query, is_query=True))
        bm25_hits: list[tuple[RawNoteRecord, float]] = []
        vec_hits: list[tuple[RawNoteRecord, float]] = []

        with self.store.read_conn() as conn:
            if tsq:
                rows = conn.execute(
                    text(
                        """
                        SELECT n.*, ts_rank_cd(to_tsvector('simple', coalesce(n.fts_tokens, '')), to_tsquery('simple', :tsq)) AS lex_score
                        FROM notes n
                        WHERE n.space_id = :sid
                          AND n.is_forgotten = false
                          AND to_tsvector('simple', coalesce(n.fts_tokens, '')) @@ to_tsquery('simple', :tsq)
                        ORDER BY lex_score DESC, n.created_at DESC
                        LIMIT :lim
                        """
                    ),
                    {"sid": space_id, "tsq": tsq, "lim": pool_size},
                ).mappings().all()
                bm25_hits = [(mapping_to_note(r), float(r["lex_score"] or 0.0)) for r in rows]

            vrows = conn.execute(
                text(
                    """
                    SELECT n.*, (1.0 - (ne.embedding <=> CAST(:qvec AS vector))) AS sim
                    FROM note_embeddings ne
                    JOIN notes n ON n.id = ne.note_id
                    WHERE n.space_id = :sid
                      AND n.is_forgotten = false
                      AND ne.model = :model
                      AND (1.0 - (ne.embedding <=> CAST(:qvec AS vector))) >= :min_sim
                    ORDER BY ne.embedding <=> CAST(:qvec AS vector) ASC
                    LIMIT :lim
                    """
                ),
                {"sid": space_id, "qvec": qvec, "model": self.store.embed_model_name, "min_sim": min_vector_score, "lim": pool_size},
            ).mappings().all()
            vec_hits = [(mapping_to_note(r), float(r["sim"] or 0.0)) for r in vrows]

        return bm25_hits, vec_hits

    def search_memories(
        self,
        space_id: str,
        query: str,
        *,
        memory_type: str = "",
        top_k: int = 10,
        min_vector_score: float = 0.25,
        enable_compound_split: bool = True,
        _pool_only: bool = False,
        access_context: AccessContext | dict[str, Any] | None = None,
    ) -> tuple[list[RankedMemoryHit], dict[str, Any]]:
        pool_size = max(top_k * 3, 24)
        sub_queries = answers.recall_queries(query) if enable_compound_split else [query]
        items_by_id: dict[str, MemoryCardView] = {}
        rrf_scores: dict[str, float] = {}
        best_bm25: dict[str, tuple[int, float]] = {}
        best_vec: dict[str, tuple[int, float]] = {}
        per_sq_ids: list[list[str]] = []
        pool_trace: dict[str, Any] = {"bm25_ids": [], "vector_ids": [], "sub_queries": sub_queries}

        for q_idx, sq in enumerate(sub_queries):
            weight = 1.0 if q_idx == 0 else 0.85
            bm25_hits, vec_hits = self._search_memories_single(
                space_id, sq, memory_type=memory_type, pool_size=pool_size,
                min_vector_score=min_vector_score, access_context=access_context,
            )
            sq_local: dict[str, float] = {}
            for rank, (card, score) in enumerate(bm25_hits, start=1):
                items_by_id[card.memory_id] = card
                add = 1.20 / (self.rrf_k + rank)
                rrf_scores[card.memory_id] = rrf_scores.get(card.memory_id, 0.0) + weight * add
                sq_local[card.memory_id] = sq_local.get(card.memory_id, 0.0) + add
                if card.memory_id not in best_bm25 or rank < best_bm25[card.memory_id][0]:
                    best_bm25[card.memory_id] = (rank, score)
                if card.memory_id not in pool_trace["bm25_ids"]:
                    pool_trace["bm25_ids"].append(card.memory_id)
            for rank, (card, score) in enumerate(vec_hits, start=1):
                items_by_id[card.memory_id] = card
                add = 1.0 / (self.rrf_k + rank) + 0.02 * score
                rrf_scores[card.memory_id] = rrf_scores.get(card.memory_id, 0.0) + weight * add
                sq_local[card.memory_id] = sq_local.get(card.memory_id, 0.0) + add
                if card.memory_id not in best_vec or rank < best_vec[card.memory_id][0]:
                    best_vec[card.memory_id] = (rank, score)
                if card.memory_id not in pool_trace["vector_ids"]:
                    pool_trace["vector_ids"].append(card.memory_id)
            per_sq_ids.append([mid for mid, _ in sorted(sq_local.items(), key=lambda x: x[1], reverse=True)])

        fused = [
            RankedMemoryHit(
                card=card,
                rrf_score=rrf_scores[mid],
                bm25_rank=best_bm25[mid][0] if mid in best_bm25 else None,
                bm25_score=best_bm25[mid][1] if mid in best_bm25 else 0.0,
                vector_rank=best_vec[mid][0] if mid in best_vec else None,
                vector_score=best_vec[mid][1] if mid in best_vec else 0.0,
                final_score=rrf_scores[mid],
            )
            for mid, card in items_by_id.items()
        ]
        fused.sort(key=lambda h: (h.rrf_score, h.vector_score, h.bm25_score), reverse=True)
        # Keep wider candidate pool when reranker is active so Cross-Encoder can promote paraphrases
        pre_limit = max(top_k * 3, 24) if self.reranker is not None or _pool_only else top_k
        pre_ranked = _round_robin_top_k(fused, per_sq_ids, lambda h: h.card.memory_id, pre_limit)
        if _pool_only:
            return pre_ranked, pool_trace
        return self._rerank(sub_queries, [(pre_ranked, pool_trace)], top_k)[0], pool_trace

    def search_notes(
        self,
        space_id: str,
        query: str,
        *,
        top_k: int = 8,
        min_vector_score: float = 0.25,
        enable_compound_split: bool = True,
        _pool_only: bool = False,
    ) -> tuple[list[RankedNoteHit], dict[str, Any]]:
        pool_size = max(top_k * 3, 20)
        sub_queries = answers.recall_queries(query) if enable_compound_split else [query]
        notes_by_id: dict[str, RawNoteRecord] = {}
        rrf_scores: dict[str, float] = {}
        best_bm25: dict[str, tuple[int, float]] = {}
        best_vec: dict[str, tuple[int, float]] = {}
        per_sq_ids: list[list[str]] = []
        pool_trace: dict[str, Any] = {"bm25_ids": [], "vector_ids": [], "sub_queries": sub_queries}

        for q_idx, sq in enumerate(sub_queries):
            weight = 1.0 if q_idx == 0 else 0.85
            bm25_hits, vec_hits = self._search_notes_single(
                space_id, sq, pool_size=pool_size, min_vector_score=min_vector_score
            )
            sq_local: dict[str, float] = {}
            for rank, (note, score) in enumerate(bm25_hits, start=1):
                notes_by_id[note.note_id] = note
                add = 1.20 / (self.rrf_k + rank)
                rrf_scores[note.note_id] = rrf_scores.get(note.note_id, 0.0) + weight * add
                sq_local[note.note_id] = sq_local.get(note.note_id, 0.0) + add
                if note.note_id not in best_bm25 or rank < best_bm25[note.note_id][0]:
                    best_bm25[note.note_id] = (rank, score)
                if note.note_id not in pool_trace["bm25_ids"]:
                    pool_trace["bm25_ids"].append(note.note_id)
            for rank, (note, score) in enumerate(vec_hits, start=1):
                notes_by_id[note.note_id] = note
                add = 1.0 / (self.rrf_k + rank) + 0.02 * score
                rrf_scores[note.note_id] = rrf_scores.get(note.note_id, 0.0) + weight * add
                sq_local[note.note_id] = sq_local.get(note.note_id, 0.0) + add
                if note.note_id not in best_vec or rank < best_vec[note.note_id][0]:
                    best_vec[note.note_id] = (rank, score)
                if note.note_id not in pool_trace["vector_ids"]:
                    pool_trace["vector_ids"].append(note.note_id)
            per_sq_ids.append([nid for nid, _ in sorted(sq_local.items(), key=lambda x: x[1], reverse=True)])

        fused = [
            RankedNoteHit(
                note=note,
                rrf_score=rrf_scores[nid],
                bm25_rank=best_bm25[nid][0] if nid in best_bm25 else None,
                bm25_score=best_bm25[nid][1] if nid in best_bm25 else 0.0,
                vector_rank=best_vec[nid][0] if nid in best_vec else None,
                vector_score=best_vec[nid][1] if nid in best_vec else 0.0,
                final_score=rrf_scores[nid],
            )
            for nid, note in notes_by_id.items()
        ]
        fused.sort(key=lambda h: (h.rrf_score, h.vector_score, h.bm25_score), reverse=True)
        pre_limit = max(top_k * 3, 24) if self.reranker is not None or _pool_only else top_k
        pre_ranked = _round_robin_top_k(fused, per_sq_ids, lambda h: h.note.note_id, pre_limit)
        if _pool_only:
            return pre_ranked, pool_trace
        return self._rerank(sub_queries, [(pre_ranked, pool_trace)], top_k)[0], pool_trace

    def list_notes_by_created_range(
        self,
        space_id: str,
        *,
        start_inclusive: str,
        end_exclusive: str,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[RawNoteRecord], int]:
        """Exact half-open `[start_inclusive, end_exclusive)` note listing ordered by `(created_at, id)`."""
        st = _as_dt(start_inclusive)
        ed = _as_dt(end_exclusive)
        with self.store.read_conn() as conn:
            total = int(
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM notes "
                        "WHERE space_id = :sid AND is_forgotten = false AND created_at >= :st AND created_at < :ed"
                    ),
                    {"sid": space_id, "st": st, "ed": ed},
                ).scalar_one()
            )
            rows = conn.execute(
                text(
                    "SELECT * FROM notes "
                    "WHERE space_id = :sid AND is_forgotten = false AND created_at >= :st AND created_at < :ed "
                    "ORDER BY created_at ASC, id ASC LIMIT :lim OFFSET :off"
                ),
                {"sid": space_id, "st": st, "ed": ed, "lim": int(limit), "off": int(offset)},
            ).mappings().all()
            return [mapping_to_note(r) for r in rows], total

    def query_tasks(
        self,
        space_id: str,
        *,
        task_status: str = "todo",
        close_reason: str = "",
        subjects: set[str] | None = None,
        quadrants: list[str] | tuple[str, ...] = (),
        as_of: str | datetime | None = None,
        limit: int = 100,
        offset: int = 0,
        access_context: AccessContext | dict[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """Conflict 03: Live `as_of` Eisenhower quadrant projection + `task_status` & `close_reason` filtering."""
        ref_now = to_beijing(as_of) if isinstance(as_of, datetime) else (parse_iso_datetime(str(as_of)) if as_of else beijing_now())
        assert ref_now is not None
        want_quads = {normalize_quadrant_code(q) for q in quadrants if normalize_quadrant_code(q)}

        filters = ["space_id=:sid", "memory_type='task'", "status='active'"]
        params = {"sid": space_id}
        if task_status != "all":
            filters.append("coalesce(task_status, 'todo')=:state")
            params["state"] = task_status
        if subjects:
            owners = sorted(subjects)
            if "user" in subjects:
                owners.extend(answers.SELF)
            filters.append("lower(coalesce(scope_json->'payload'->>'assignee','self'))=ANY(:owners)")
            params["owners"] = owners
        with self.store.read_conn() as conn:
            rows = conn.execute(text("SELECT * FROM memories WHERE " + " AND ".join(filters)), params).mappings().all()
            cards = mappings_to_cards(conn, rows)

        matched: list[dict[str, Any]] = []
        for card in cards:
            if access_context is not None and not memory_access_allowed(card, access_context):
                continue
            card = answers.current_view(card)
            live_payload = project_live_task_payload(card.payload, user_locked=card.user_locked, now=ref_now)
            if task_status != "all" and live_payload["task_status"] != task_status:
                continue
            if close_reason and live_payload.get("close_reason") != close_reason:
                continue
            if want_quads and live_payload["quadrant"] not in want_quads:
                continue
            d = card.to_dict()
            d["payload"] = live_payload
            matched.append(d)

        matched.sort(key=lambda t: (t["payload"]["task_status"] == "todo", float(t["payload"]["priority_score"]), t["memory_id"]), reverse=True)
        return matched[offset : offset + limit], len(matched)

    def _link_sources(self, space_id, hits, note_hits, access_context, pool_size):
        """Follow recalled original words back to cards even when a later revision changed their vocabulary."""
        if not note_hits:
            return hits
        notes = {h.note.note_id: i for i, h in enumerate(note_hits, 1)}
        with self.store.read_conn() as conn:
            rows = conn.execute(text("""
                WITH linked AS (
                    SELECT s.memory_id, min(array_position(CAST(:nids AS text[]), s.note_id::text)) AS source_rank
                    FROM memory_sources s JOIN notes n ON n.id=s.note_id
                    WHERE n.space_id=:sid AND s.note_id=ANY(:nids) AND n.revision=s.note_revision AND NOT n.is_forgotten
                    GROUP BY s.memory_id
                )
                SELECT m.*, l.source_rank FROM linked l JOIN memories m ON m.id=l.memory_id
                WHERE m.space_id=:sid AND m.status='active'
                ORDER BY l.source_rank, m.event_time DESC, m.id LIMIT :lim
            """), dict(nids=list(notes), sid=space_id, lim=pool_size)).mappings().all()
            by_id = {h.card.memory_id: h for h in hits}
            added = mappings_to_cards(conn, [r for r in rows if r["id"] not in by_id])
        for card in added:
            if access_context is None or memory_access_allowed(card, access_context):
                by_id[card.memory_id] = RankedMemoryHit(card, 0.0, None, 0.0, None, 0.0)
        for r in rows:
            hit = by_id.get(r["id"])
            if hit is not None:
                score = hit.rrf_score + 0.75 / (self.rrf_k + r["source_rank"])
                by_id[r["id"]] = replace(hit, source_rank=r["source_rank"], rrf_score=score, final_score=score)
        return sorted(by_id.values(), key=lambda h: h.rrf_score, reverse=True)

    def _resolve_person(self, space_id, subject, access_context):
        """Expand only a unique, live, one-hop naming relation in the owner's space."""
        owner = answers.subject_id(subject)
        if owner == "user" or access_context is not None or len(owner) < 2:
            return {owner}, {}
        with self.store.read_conn() as conn:
            labels = conn.execute(text("""
                SELECT DISTINCT lower(m.subject) FROM memories m
                WHERE m.space_id=:sid AND m.status='active'
                  AND m.memory_type IN ('semantic','preference')
                  AND (lower(m.subject)=:label OR (strpos(lower(m.subject),:label)>0 AND EXISTS (
                      SELECT 1 FROM memory_sources s JOIN notes n ON n.id=s.note_id
                      WHERE s.memory_id=m.id AND n.space_id=m.space_id AND NOT n.is_forgotten
                        AND n.revision=s.note_revision AND strpos(s.quote,m.subject)>0
                        AND strpos(n.text,s.quote)>0)))
            """), dict(sid=space_id, label=owner)).scalars().all()
            # Inspect all explicit labels, not just the first CE result. Two
            # people can use the same nickname in completely unrelated notes.
            rows = conn.execute(text("""
                SELECT m.* FROM memories m WHERE m.space_id=:sid AND m.status='active'
                  AND m.memory_type='semantic'
                  AND EXISTS (
                    SELECT 1 FROM memory_sources s JOIN notes n ON n.id=s.note_id
                    WHERE s.memory_id=m.id AND n.space_id=m.space_id AND NOT n.is_forgotten
                      AND n.revision=s.note_revision AND s.quote ~ :markers
                      AND strpos(s.quote,m.subject)>0 AND strpos(n.text,s.quote)>0
                  )
                ORDER BY m.event_time,m.id
            """), dict(sid=space_id, markers=answers.ALIAS_MARKERS)).mappings().all()
            active, _ = answers.profile_assertions(mappings_to_cards(conn, rows))
        matches = [label for label in labels if owner in answers.person_labels(label)]
        name = matches[0] if owner not in labels and len(matches) == 1 else owner
        claims = {}
        for card in active:
            base = answers.subject_of(card)
            for ev in card.evidences:
                if alias := answers.explicit_alias(base, ev.quote):
                    claims.setdefault(alias, {})[base] = ev
        if name in claims:
            if len(claims[name]) != 1 or matches:
                return set(), {}
            base, ev = next(iter(claims[name].items()))
            # Never follow chains, including cycles.
            if base in claims or any(name in group for group in claims.values()):
                return set(), {}
            return {base, name}, {base: ev}
        links = {a: group[name] for a, group in claims.items()
                 if len(group) == 1 and name in group and not any(a in others for others in claims.values())}
        return {name, *links}, links

    def _profile_peers(self, conn, space_id, hits, access_context, aliases):
        """Check competing values and scoped withdrawals even when top_k is one."""
        fields = {"semantic": set(), "attribute": set(), "preference": set()}
        owners = set(aliases)
        for h in hits:
            slot = answers.profile_slot(h.card)
            if slot[0] in fields:
                fields[slot[0]].add(slot[1])
                owners.add(answers.subject_of(h.card))
        if not any(fields.values()):
            return []
        if "user" in owners:
            owners.update(answers.SELF)
        rows = conn.execute(text("""
            SELECT * FROM memories WHERE space_id=:sid AND status='active' AND lower(subject)=ANY(:owners)
              AND id<>ALL(:ids) AND (
                (memory_type='preference' AND lower(object_value)=ANY(:targets))
                OR (memory_type='semantic' AND (predicate=ANY(:predicates)
                    OR scope_json->'payload'->>'slot'=ANY(:slots)
                    OR lower(coalesce(scope_json->'payload'->>'attribute',scope_json->'payload'->>'slot'))=ANY(:fields))))
            ORDER BY event_time DESC, updated_at DESC, id
        """), dict(sid=space_id, owners=list(owners), ids=[h.card.memory_id for h in hits],
                   targets=list(fields["preference"]), predicates=list(fields["semantic"]),
                   fields=list(fields["attribute"]), slots=answers.legacy_slots(fields["semantic"]))).mappings().all()
        return [c for c in mappings_to_cards(conn, rows)
                if access_context is None or memory_access_allowed(c, access_context)]

    def _profile_cards(self, space_id, owners, access_context, predicates=(), *, same_person=False):
        labels = set(owners)
        if "user" in labels:
            labels.update(answers.SELF)
        with self.store.read_conn() as conn:
            rows = conn.execute(text("""
                SELECT * FROM memories WHERE space_id=:sid AND lower(subject)=ANY(:labels)
                  AND status='active' AND memory_type IN ('semantic','preference')
                  AND (:all_fields OR predicate=ANY(:predicates) OR scope_json->'payload'->>'slot'=ANY(:slots))
                ORDER BY event_time DESC, updated_at DESC, id
            """), dict(sid=space_id, labels=list(labels), all_fields=not predicates, predicates=list(predicates),
                       slots=answers.legacy_slots(predicates))).mappings().all()
            cards = [c for c in mappings_to_cards(conn, rows) if answers.subject_of(c) in owners
                     and (access_context is None or memory_access_allowed(c, access_context))]
        return answers.profile_assertions(cards, same_person=same_person)

    def profile(self, space_id: str, subject: str, *, access_context=None):
        """Read through current assertions so edits and erasures need no profile cache invalidation."""
        owners, links = self._resolve_person(space_id, subject, access_context)
        active, conflicts = self._profile_cards(space_id, owners, access_context, same_person=True)
        if links and (owners, links) != self._resolve_person(space_id, subject, access_context):
            active, conflicts = [], []
        return {
            "subject": subject, "items": [card.to_dict() for card in active],
            "summary": "。".join(answers.statement(card).rstrip("。") for card in active),
            "conflicts": conflicts,
            "identity_sources": [ev.to_dict() for owner, ev in links.items()
                                 if any(answers.subject_of(c) == owner for c in active)],
        }

    def _live_notes(self, space_id, ids):
        if not ids:
            return {}
        with self.store.read_conn() as conn:
            rows = conn.execute(text("""
                SELECT * FROM notes WHERE space_id=:sid AND id=ANY(:ids) AND NOT is_forgotten
            """), dict(sid=space_id, ids=list(ids))).mappings()
            return {row["id"]: mapping_to_note(row) for row in rows}

    def get_memory_history(self, space_id: str, memory_id: str) -> list[dict[str, Any]]:
        with self.store.read_conn() as conn:
            owner_space = conn.execute(text("SELECT space_id FROM memories WHERE id = :mid"), {"mid": memory_id}).scalar_one_or_none()
            if owner_space is not None and str(owner_space) != space_id:
                raise PermissionDeniedError("Access denied to memory history in another space")
        return self._history_for(space_id, [memory_id])

    def _history_for(self, space_id, ids):
        if not ids:
            return []
        with self.store.read_conn() as conn:
            rows = conn.execute(
                text(
                    """SELECT v.*,sn.event_time AS source_time FROM memory_versions v JOIN memories m ON m.id=v.memory_id
                       LEFT JOIN notes sn ON sn.id=v.source_note_id AND sn.space_id=m.space_id
                       WHERE v.memory_id=ANY(:ids) AND m.space_id=:sid AND m.status='active' AND v.status='active'
                       AND NOT EXISTS (
                         SELECT 1 FROM memory_version_sources s JOIN notes n ON n.id=s.note_id
                         WHERE s.version_id=v.id AND (n.is_forgotten OR n.space_id<>m.space_id))
                       ORDER BY v.memory_id, v.version ASC"""
                ),
                {"ids": ids, "sid": space_id},
            ).mappings().all()
            out: list[dict[str, Any]] = []
            for r in rows:
                evs = r["evidences_json"]
                if isinstance(evs, str):
                    evs = json.loads(evs or "[]")
                payload = r["payload_json"]
                if isinstance(payload, str):
                    payload = json.loads(payload or "{}")
                out.append(
                    {
                        "memory_id": str(r["memory_id"]),
                        "version": int(r["version"]),
                        "title": str(r["title"] or ""),
                        "summary": str(r["content"]),
                        "payload": payload or {},
                        "status": str(r["status"]),
                        "assertion_kind": str(r["assertion_kind"] or "stated"),
                        "change_reason": str(r["reason"] or ""),
                        "event_time": _iso_beijing(r["valid_from"] or r["created_at"]),
                        "source_time": _iso_beijing(r["source_time"] or r["valid_from"] or r["created_at"]),
                        "source_note_id": str(r["source_note_id"] or ""),
                        "evidences": evs or [],
                        "created_at": _iso_beijing(r["created_at"]),
                    }
                )
            return out

    def _history_owners(self, space_id, note_hits, subjects, access_context, limit):
        """A historical quote may no longer appear anywhere on the current card."""
        if not note_hits:
            return []
        ids = [h.note.note_id for h in note_hits]
        with self.store.read_conn() as conn:
            rows = conn.execute(text("""
                WITH sources AS (
                    SELECT v.memory_id, min(array_position(CAST(:ids AS text[]),s.note_id::text)) AS pos
                    FROM memory_version_sources s
                    JOIN memory_versions v ON v.id=s.version_id
                    JOIN notes n ON n.id=s.note_id
                    WHERE s.note_id=ANY(:ids) AND n.space_id=:sid AND NOT n.is_forgotten
                      AND v.status='active' AND EXISTS (
                        SELECT FROM jsonb_array_elements(v.evidences_json) e
                        WHERE e->>'note_id'=n.id AND (e->>'note_revision')::int=n.revision
                          AND e->>'quote'<>'' AND strpos(n.text,e->>'quote')>0)
                    GROUP BY v.memory_id
                )
                SELECT m.* FROM sources s JOIN memories m ON m.id=s.memory_id
                WHERE m.space_id=:sid AND m.status='active'
                ORDER BY s.pos,m.id LIMIT :lim
            """), dict(ids=ids, sid=space_id, lim=limit)).mappings().all()
            return [c for c in mappings_to_cards(conn, rows)
                    if (not subjects or answers.subject_of(c) in subjects)
                    and (access_context is None or memory_access_allowed(c, access_context))]

    def retrieve_grounded_context(
        self,
        space_id: str,
        question: str,
        *,
        top_k: int = 8,
        min_vector_score: float = 0.25,
        access_context: AccessContext | dict[str, Any] | None = None,
        evidence_only: bool = False,
        enable_compound_split: bool = True,
    ) -> dict[str, Any]:
        """Conflict 06: Retrieve dual-source grounded context with full stage-by-stage telemetry."""
        total_t0 = time.perf_counter()
        trace_stages: list[dict[str, Any]] = []

        # Stage 1: Route & query analysis
        t0 = time.perf_counter()
        original_question = question
        question = answers.answer_scope(question)
        query_mode = detect_query_mode(question)
        sub_queries = answers.recall_queries(question) if enable_compound_split else [question]
        focus_attr = _extract_focus_attribute(question)
        wants_tasks = any(k in question for k in ("待办", "任务", "没完成", "没做完", "Q1", "Q2", "Q3", "Q4", "象限", "取消掉", "已完成", "仍然有效"))
        if len(sub_queries) == 1 and answers.task_status_question(question):
            # Filtering by a presumed outcome would hide a completed task
            # from "is it done?" or an active task from "was it cancelled?".
            wants_tasks = False
        trace_stages.append({
            "stage": "1. 意图分析与拆句",
            "kind": "route",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"模式={query_mode}，拆出 {len(sub_queries)} 个查询" + (f"，焦点属性=「{focus_attr}」" if focus_attr else ""),
            "detail": {"query_mode": query_mode, "sub_queries": sub_queries, "focus_attr": focus_attr, "task_tool_hint": wants_tasks},
        })

        # Stage 2: Dual-channel recall (BM25/tsvector + pgvector) & optional Cross-Encoder rerank on Memories
        t_mem = time.perf_counter()
        self.store.prewarm_embeddings(sub_queries, is_query=True)
        mem_hits, mem_pool = self.search_memories(
            space_id, question, top_k=top_k, min_vector_score=min_vector_score, access_context=access_context,
            enable_compound_split=enable_compound_split, _pool_only=True
        )
        mem_ms = round((time.perf_counter() - t_mem) * 1000, 2)
        t_note = time.perf_counter()
        # Notes do not carry per-card permissions. Never send a whole note to
        # the scorer for a caller that can only read individually shared cards.
        ctx = AccessContext.from_value(access_context)
        allow_raw = (ctx.requester or "owner") == (ctx.owner_id or "owner")
        if allow_raw:
            note_hits, note_pool = self.search_notes(
                space_id, question, top_k=top_k, min_vector_score=min_vector_score,
                enable_compound_split=enable_compound_split, _pool_only=True
            )
        else:
            note_hits, note_pool = [], {"bm25_ids": [], "vector_ids": [], "sub_queries": sub_queries}
        note_ms = round((time.perf_counter() - t_note) * 1000, 2)
        t_rank = time.perf_counter()
        # One source can describe multiple changes. Limit linked cards by
        # the candidate budget, not by how many notes matched the query.
        pool_size = max(24, 3 * top_k)
        mem_hits = self._link_sources(space_id, mem_hits, note_hits, access_context, pool_size)
        mem_pool["linked_ids"] = [h.card.memory_id for h in mem_hits if h.source_rank]
        cards = [h.card for h in mem_hits]
        subjects = answers.named_subjects(question, cards)
        intent = answers.focus(question) if len(sub_queries) == 1 else ""
        multiple = len(sub_queries) > 1 or len(subjects) > 1
        targets = list(answers.answer_targets(question, cards, subjects, multiple))
        identity_links = {}
        ambiguous_person = False
        if len(subjects) == 1 and "user" not in subjects:
            requested_person = next(iter(subjects))
            subjects, identity_links = self._resolve_person(space_id, requested_person, access_context)
            targets = [(part, subjects if people else set()) for part, people in targets]
            ambiguous_person = not subjects
        # A mixed query can ask who took over an object and then ask
        # about a named person. Scope the name to its own clause.
        if subjects and all(people for _, people in targets):
            mem_hits = [h for h in mem_hits if answers.subject_of(h.card) in subjects]

        # Resolve all requested structured slots in one profile read. A
        # conflict for one person must not block another person's answer.
        slots = dict.fromkeys(
            (who, attr) for part, people in targets
            if answers.asks_attribute_value(part, attr := answers.focus(part))
            for who in people
        )
        direct = {}
        if slots and self.abstain_rerank_threshold <= 0.28:
            active, _ = self._profile_cards(
                space_id, {who for who, _ in slots}, access_context, {attr for _, attr in slots},
                same_person=bool(identity_links),
            )
            if query_mode == "current":
                visible = {c.memory_id for c in active}
                mem_hits = [h for h in mem_hits if h.card.memory_id in visible or
                            (answers.subject_of(h.card), answers.profile_attribute(h.card)) not in slots]
            existing = {h.card.memory_id: h for h in mem_hits}
            by_slot = {(answers.subject_of(c), answers.profile_attribute(c)): c for c in active}
            for slot in slots:
                card = by_slot.get(slot)
                if card and (value := card.payload.get("value")) and any(value in e.quote for e in card.evidences):
                    direct[card.memory_id] = existing.get(card.memory_id) or RankedMemoryHit(card, 0., None, 0., None, 0.)
            mem_hits = list(direct.values()) + [h for h in mem_hits if h.card.memory_id not in direct]
        mem_pool["profile_ids"] = list(direct)
        mem_pool["profile_id"] = next(iter(direct), None)
        if query_mode == "current" and self.abstain_rerank_threshold <= 0.28:
            # CE often scores the repeated old name higher than the new
            # choice. Only preserve a literal, same-person, same-revision switch.
            changes = set()
            for part, people in targets:
                changes.update(answers.replacement_ids(part, people, [h.card for h in mem_hits]))
            if changes:
                mem_pool["replacement_ids"] = sorted(changes)
                direct.update((h.card.memory_id, h) for h in mem_hits if h.card.memory_id in changes)
        if intent:
            mem_hits.sort(key=lambda h: answers.matches(h.card, intent), reverse=True)
        if evidence_only:
            initial_notes = [h.note.note_id for h in note_hits]
        mem_hits, note_hits = self._rerank(sub_queries, [(mem_hits[:pool_size], mem_pool), (note_hits, note_pool)], top_k)
        if direct:
            direct.update((h.card.memory_id, h) for h in mem_hits if h.card.memory_id in direct)
            mem_hits = (list(direct.values()) + [h for h in mem_hits if h.card.memory_id not in direct])[:top_k]
        if intent:
            mem_hits.sort(key=lambda h: (h.card.memory_id in direct, answers.matches(h.card, intent)), reverse=True)
        rank_ms = round((time.perf_counter() - t_rank) * 1000, 2)
        rerank_used = bool(mem_pool.get("rerank_applied"))
        trace_stages.append({
            "stage": "2. 记忆卡双路召回与精排" if rerank_used else "2. 记忆卡双路召回（词法 + 向量）",
            "kind": "recall",
            "duration_ms": mem_ms,
            "summary": (
                f"向量模型={self.store.embed_model_name}｜词法 {len(mem_pool['bm25_ids'])} 条 + 向量 {len(mem_pool['vector_ids'])} 条"
                + (f" → Cross-Encoder({mem_pool.get('rerank_model')}) 精排输出 {len(mem_hits)} 条" if rerank_used else f" → RRF 融合输出 {len(mem_hits)} 条")
            ),
            "detail": {
                "embed_model": self.store.embed_model_name,
                "rerank_model": mem_pool.get("rerank_model", "none"),
                "bm25_ids": mem_pool["bm25_ids"][:10],
                "vector_ids": mem_pool["vector_ids"][:10],
                "ranked_top": [
                    {
                        "id": h.card.memory_id,
                        "post_rank": post_idx,
                        "pre_rank": h.pre_rerank_rank or post_idx,
                        "rank_delta": (h.pre_rerank_rank - post_idx) if h.pre_rerank_rank is not None else 0,
                        "bm25_rank": h.bm25_rank,
                        "bm25_score": round(h.bm25_score, 4),
                        "vector_rank": h.vector_rank,
                        "vector_score": round(h.vector_score, 4),
                        "rrf_score": round(h.rrf_score, 5),
                        "rerank_score": round(h.rerank_score, 4) if h.rerank_score is not None else None,
                        "final_score": round(h.final_score or h.rrf_score, 5),
                    }
                    for post_idx, h in enumerate(mem_hits, start=1)
                ],
            },
        })

        # Stage 3: Dual-channel recall & optional Cross-Encoder rerank on Raw Notes
        note_rerank_used = bool(note_pool.get("rerank_applied"))
        trace_stages.append({
            "stage": "3. 原话双路召回与精排" if note_rerank_used else "3. 原话双路召回（词法 + 向量）",
            "kind": "recall",
            "duration_ms": note_ms,
            "summary": (
                f"词法 {len(note_pool['bm25_ids'])} 条 + 向量 {len(note_pool['vector_ids'])} 条"
                + (f" → Cross-Encoder 精排输出 {len(note_hits)} 条" if note_rerank_used else f" → RRF 融合输出 {len(note_hits)} 条")
            ),
            "detail": {
                "bm25_ids": note_pool["bm25_ids"][:10],
                "vector_ids": note_pool["vector_ids"][:10],
                "ranked_top": [
                    {
                        "id": h.note.note_id,
                        "post_rank": post_idx,
                        "pre_rank": h.pre_rerank_rank or post_idx,
                        "rank_delta": (h.pre_rerank_rank - post_idx) if h.pre_rerank_rank is not None else 0,
                        "bm25_rank": h.bm25_rank,
                        "bm25_score": round(h.bm25_score, 4),
                        "vector_rank": h.vector_rank,
                        "vector_score": round(h.vector_score, 4),
                        "rrf_score": round(h.rrf_score, 5),
                        "rerank_score": round(h.rerank_score, 4) if h.rerank_score is not None else None,
                        "final_score": round(h.final_score or h.rrf_score, 5),
                    }
                    for post_idx, h in enumerate(note_hits, start=1)
                ],
            },
        })

        trace_stages.append({
            "stage": "3b. 主体与属性筛选、两路联合精排",
            "kind": "rerank", "duration_ms": rank_ms,
            "summary": f"主体 {len(subjects)} 个，查询类型 {intent or '通用'}",
            "detail": {"intent": intent, "subjects": sorted(subjects), "joint_ce": rerank_used or note_rerank_used},
        })
        # Stage 4: Calibrated threshold filter & source provenance expansion
        t_gate = time.perf_counter()
        if rerank_used or note_rerank_used:
            accepted_mems = [
                h for h in mem_hits
                if h.card.memory_id in direct or (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
                or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42))
            ]
            accepted_notes = [
                h for h in note_hits
                if (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
                or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42))
            ]
            # A changed card describes the present. Its old source may be the
            # best history hit, even if the current wording scores poorly.
            # A strongly ranked source can recover a structured card that lost
            # the original phrasing. Require the live quote and subject below.
            sources = {(h.note.note_id, h.note.revision) for h in accepted_notes
                       if query_mode == "history" or len(sub_queries) > 1
                       or (h.rerank_score or 0) >= self.abstain_rerank_threshold}
            accepted_mems = [
                h for h in mem_hits if h in accepted_mems or (
                    answers.matches(h.card, intent)
                    and any((e.note_id, e.note_revision) in sources for e in h.card.evidences)
                )
            ]
        else:
            accepted_mems = [h for h in mem_hits if h.card.memory_id in direct
                             or h.bm25_rank is not None or h.vector_score >= 0.42 or h.source_rank]
            accepted_notes = [h for h in note_hits if h.bm25_rank is not None or h.vector_score >= 0.42]
        if query_mode == "history" and accepted_notes:
            linked = self._history_owners(space_id, accepted_notes, subjects, access_context, top_k)
            already = {h.card.memory_id for h in accepted_mems}
            for c in linked:
                if c.memory_id not in already:
                    accepted_mems.append(RankedMemoryHit(c, 0., None, 0., None, 0.))
        dropped_mems = [h.card.memory_id for h in mem_hits if h not in accepted_mems]
        dropped_notes = [h.note.note_id for h in note_hits if h not in accepted_notes]

        # Recheck after network inference. An edit/forget may have committed while CE was running.
        profile_peers = []
        if accepted_mems:
            with self.store.read_conn() as conn:
                versions = dict(conn.execute(text("""
                    SELECT id,current_version FROM memories
                    WHERE space_id=:sid AND status='active' AND id=ANY(:ids)
                """), dict(sid=space_id, ids=[h.card.memory_id for h in accepted_mems])).all())
                accepted_mems = [h for h in accepted_mems if versions.get(h.card.memory_id) == h.card.version]
                if query_mode == "current" or multiple:
                    profile_peers = self._profile_peers(
                        conn, space_id, accepted_mems, access_context, subjects if identity_links else (),
                    )
        if query_mode == "current":
            accepted_mems = [replace(h, card=answers.current_view(h.card)) for h in accepted_mems]
        note_ids = {h.note.note_id for h in accepted_notes}
        source_ids = {e.note_id for h in accepted_mems for e in h.card.evidences}
        live = self._live_notes(space_id, note_ids | source_ids)
        notes_by_id = {h.note.note_id: h.note for h in accepted_notes if h.note.note_id in live
                       and live[h.note.note_id].revision == h.note.revision}
        accepted_mems = [h for h in accepted_mems if all(
            e.note_id in live and live[e.note_id].revision == e.note_revision for e in h.card.evidences)]
        source_ids = {e.note_id for h in accepted_mems for e in h.card.evidences}
        expanded_source_ids = sorted(source_ids.difference(notes_by_id))
        notes_by_id.update((nid, live[nid]) for nid in expanded_source_ids)
        accepted_notes = [h for h in accepted_notes if h.note.note_id in notes_by_id]
        max_rerank_prob = max(
            [h.rerank_score for h in accepted_mems if h.rerank_score is not None]
            + [h.rerank_score for h in accepted_notes if h.rerank_score is not None],
            default=None,
        )
        trace_stages.append({
            "stage": "4. 重排阈值过滤与原文溯源补全",
            "kind": "rerank",
            "duration_ms": round((time.perf_counter() - t_gate) * 1000, 2),
            "summary": (
                f"保留记忆 {len(accepted_mems)} 条（滤除 {len(dropped_mems)} 条干扰）、原话 {len(notes_by_id)} 条（溯源补全 {len(expanded_source_ids)} 条）"
                + (f"，最高精排置信度 {max_rerank_prob:.3f}" if max_rerank_prob is not None else "")
            ),
            "detail": {
                "accepted_memory_ids": [h.card.memory_id for h in accepted_mems],
                "dropped_memory_ids": dropped_mems,
                "dropped_note_ids": dropped_notes,
                "expanded_source_note_ids": expanded_source_ids,
                "max_rerank_prob": round(max_rerank_prob, 4) if max_rerank_prob is not None else None,
            },
        })

        # Stage 5: Optional tool calls (History version lookup & Live task matrix tool)
        history_versions: list[dict[str, Any]] = []
        tool_tasks: list[dict[str, Any]] = []
        if query_mode == "history":
            t_hist = time.perf_counter()
            hist_note_added: list[str] = []
            history_versions = self._history_for(space_id, [h.card.memory_id for h in accepted_mems])
            history_ids = {ev["note_id"] for v in history_versions for ev in v.get("evidences", [])}
            supplemental = self._live_notes(space_id, history_ids.difference(notes_by_id))
            hist_note_added.extend(supplemental)
            notes_by_id.update(supplemental)
            history_versions = [v for v in history_versions if all(
                ev["note_id"] in notes_by_id and notes_by_id[ev["note_id"]].revision == ev["note_revision"]
                and ev["quote"] and ev["quote"] in notes_by_id[ev["note_id"]].visible_content()
                for ev in v["evidences"])]
            trace_stages.append({
                "stage": "5. 工具调用：get_memory_history（历史版本回溯）",
                "kind": "tool",
                "duration_ms": round((time.perf_counter() - t_hist) * 1000, 2),
                "summary": f"拉取 {len(history_versions)} 条版本快照，补回历史原话 {len(hist_note_added)} 条",
                "detail": {
                    "tool": "get_memory_history",
                    "versions": [{"memory_id": v["memory_id"], "version": v["version"], "summary": v["summary"]} for v in history_versions],
                    "added_note_ids": hist_note_added,
                },
            })

        if wants_tasks:
            t_task = time.perf_counter()
            want_status = "done" if any(k in question for k in ("已完成", "做完的", "取消")) else "todo"
            want_cr = "cancelled" if "取消" in question else "completed" if want_status == "done" else ""
            want_quads = [q for q in ("Q1", "Q2", "Q3", "Q4") if q in question.upper()]
            tool_tasks, task_total = self.query_tasks(
                space_id, task_status=want_status, close_reason=want_cr, subjects=subjects,
                quadrants=want_quads, limit=20, access_context=access_context
            )
            trace_stages.append({
                "stage": "5. 工具调用：query_tasks（动态四象限任务清单）",
                "kind": "tool",
                "duration_ms": round((time.perf_counter() - t_task) * 1000, 2),
                "summary": f"status={want_status} quadrants={want_quads or '全部'} → 命中 {task_total} 条任务",
                "detail": {
                    "tool": "query_tasks",
                    "args": {"task_status": want_status, "close_reason": want_cr, "quadrants": want_quads},
                    "total": task_total,
                    "task_ids": [t["memory_id"] for t in tool_tasks],
                },
            })

        if evidence_only:
            return {
                "notes": list(notes_by_id.values()) if allow_raw else [],
                "cards": [h.card.to_dict() for h in accepted_mems],
                "clues": [h.note for h in note_hits if allow_raw and h.note.note_id in dropped_notes
                          and h.note.note_id not in notes_by_id and h.rerank_score is not None
                          and h.rerank_score < self.rerank_min_prob][:2],
                "pre": initial_notes,
                "top": [h.note.note_id for h in note_hits],
                "scores": [h.rerank_score for h in note_hits],
                "subqueries": len(sub_queries),
            }

        # Stage 6: Grounding & calibrated abstention gate (+ optional CRAG LLM Answerability Verifier)
        t_final = time.perf_counter()
        has_evidence = bool(accepted_mems or accepted_notes or tool_tasks)
        abstain_reason = ""
        verifier_result: dict[str, Any] | None = None

        if has_evidence and not tool_tasks and self.llm_verifier is not None and getattr(self.llm_verifier, "enabled", False):
            # CRAG Grounded Answerability Verification Gate: checks whether retrieved evidence truly answers the asked attribute
            ev_blocks = (
                [f"[记忆卡:{h.card.title}] {h.card.summary}" for h in accepted_mems[:6]]
                + [f"[原话] {n.visible_content()}" for n in list(notes_by_id.values())[:6] if allow_raw]
            )
            verifier_result = self.llm_verifier.verify_evidence_answerable(question, ev_blocks)
            if not verifier_result.get("answerable", True):
                has_evidence = False
                abstain_reason = f"CRAG 证据可回答性精核拒答：{verifier_result.get('reason') or '证据未包含所问具体细节'}"
        else:
            predicates = {answers.focus(part) for part in sub_queries} - {""}
            exact_attr = any(h.card.payload.get("predicate") in predicates for h in accepted_mems)
            # Older records may carry a literal relationship and its value
            # without the new predicate. Only accept the asked-for field.
            explicit_value = any(
                answers.asks_attribute_value(part, kind := answers.focus(part))
                and answers.matches(h.card, kind)
                and (not people or answers.subject_of(h.card) in people)
                and (value := h.card.payload.get("value")) and isinstance(value, str)
                and any(value in e.quote for e in h.card.evidences)
                for part, people in targets for h in accepted_mems
            )
            # Use lexical agreement only for a jointly retrieved, revision-checked
            # quote and card. Do not lower the threshold on an unlinked hit.
            strong_notes = {h.note.note_id for h in accepted_notes if h.bm25_rank == 1}
            terms = extract_query_terms(question.casefold())
            corroborated = any(
                h.bm25_rank == 1 and answers.matches(h.card, intent)
                and any(e.note_id in strong_notes and any(
                    len(term) >= 2 and term in e.quote.casefold() and term in h.card.searchable_text().casefold()
                    for term in terms
                ) for e in h.card.evidences)
                for h in accepted_mems
            )
            if query_mode == "history" and exact_attr and subjects:
                hits_by_note = {h.note.note_id for h in accepted_notes}
                corroborated |= any(h.card.payload.get("predicate") in predicates and h.bm25_rank
                                    and any(e.note_id in hits_by_note for e in h.card.evidences)
                                    for h in accepted_mems)
            corroborated |= any(h.card.memory_id in direct for h in accepted_mems)
            if (has_evidence and not tool_tasks and max_rerank_prob is not None
                    and max_rerank_prob < self.abstain_rerank_threshold
                    and (not corroborated or self.abstain_rerank_threshold > 0.28)):
                has_evidence = False
                abstain_reason = (
                    f"最高语义精排置信度 {max_rerank_prob:.3f} 低于门控阈值 {self.abstain_rerank_threshold:.2f}，判定证据不足、拒绝编造"
                )
            if has_evidence and focus_attr and not tool_tasks and not (exact_attr or explicit_value):
                # When Cross-Encoder is highly confident (>= 0.72), allow semantic paraphrases (e.g. 履历↔简历)
                if max_rerank_prob is None or max_rerank_prob < 0.72:
                    evidence_blob = "\n".join(
                        [h.card.title + " " + h.card.summary for h in accepted_mems]
                        + [n.visible_content() for n in notes_by_id.values() if allow_raw]
                    ).lower()
                    fa = focus_attr.lower()
                    candidates = [fa]
                    if len(fa) >= 4:
                        candidates.append(fa[-3:])
                        candidates.append(fa[-2:])
                    if not any(c in evidence_blob for c in candidates):
                        has_evidence = False
                        abstain_reason = f"召回内容中未出现所追问的焦点属性「{focus_attr}」，判定证据不足"

        if identity_links and (subjects, identity_links) != self._resolve_person(space_id, requested_person, access_context):
            ambiguous_person = True
        if ambiguous_person:
            has_evidence, abstain_reason = False, "称呼有歧义或来源已变更，请明确所指的人"
        answer = ""
        unanswered = 0
        answer_citations = {"memory_ids": [], "note_ids": []}
        if has_evidence:
            # Raw note fallback is for unstructured, committed observations only.
            raw = []
            qualified = []
            check_source = answers.reliability_question(question)
            candidates = {h.note.note_id: h for h in accepted_notes if h.note.note_id not in source_ids}
            if access_context is None and notes_by_id and (check_source or (candidates and query_mode == "current")):
                with self.store.read_conn() as conn:
                    free_ids = set(conn.execute(text("""
                        SELECT n.id FROM notes n WHERE n.space_id=:sid AND n.id=ANY(:ids)
                          AND NOT n.is_forgotten AND (:qualified OR (
                              NOT EXISTS (SELECT 1 FROM memory_sources s WHERE s.note_id=n.id)
                              AND NOT EXISTS (SELECT 1 FROM memory_version_sources v WHERE v.note_id=n.id)))
                          AND NOT EXISTS (SELECT 1 FROM write_events e WHERE e.note_id=n.id
                                          AND e.revision=n.revision AND e.phase<>'completed')
                          AND NOT EXISTS (SELECT 1 FROM memory_ingest_jobs j WHERE j.space_id=n.space_id
                                          AND j.note_id=n.id AND j.status<>'completed')
                    """), dict(sid=space_id, ids=list(notes_by_id if check_source else candidates),
                               qualified=check_source)).scalars())
                if check_source:
                    qualified = [n for nid, n in notes_by_id.items() if nid in free_ids]
                else:
                    raw = [h for nid, h in candidates.items() if nid in free_ids]
            answer, answer_citations, unanswered = answers.compose_answer(
                question, accepted_mems, history_versions, tool_tasks, history=query_mode == "history",
                subjects=subjects, multiple=multiple, raw_notes=raw, task_list=wants_tasks, targets=targets,
                same_person=bool(identity_links), qualified_notes=qualified, profile_peers=profile_peers,
                source_notes=notes_by_id if access_context is None else None,
            )
            if not answer:
                has_evidence = False
                abstain_reason = "现有证据无法确认所问人物、时间或属性"
        if not has_evidence and not abstain_reason:
            abstain_reason = "没有可引用的相关记录"
        cited = set(answer_citations["note_ids"])
        # Several claims may use different spans in one note. Count only
        # selected cards, and compare the original revision before quoting.
        chosen = set(answer_citations["memory_ids"])
        evidence = [e.to_dict() for h in accepted_mems if h.card.memory_id in chosen for e in h.card.evidences]
        evidence.extend(answer_citations.pop("source_quotes", []))
        evidence += [e for task in tool_tasks if task["memory_id"] in chosen for e in task["evidences"]]
        evidence += [e for v in history_versions if v["memory_id"] in chosen for e in v["evidences"]]
        for owner, ev in identity_links.items():
            if any(h.card.memory_id in chosen and answers.subject_of(h.card) == owner for h in accepted_mems):
                evidence.append(ev.to_dict())
                if ev.note_id not in cited:
                    answer_citations["note_ids"].append(ev.note_id)
                    cited.add(ev.note_id)
        if missing := cited.difference(notes_by_id):
            notes_by_id.update(self._live_notes(space_id, missing))
        sources = {}
        for ev in evidence:
            nid, quote = ev["note_id"], ev["quote"]
            if nid not in cited or nid not in notes_by_id:
                continue
            n = notes_by_id[nid]
            if n.revision == ev["note_revision"] and quote and quote in n.visible_content():
                sources[nid, quote] = dict(note_id=nid, note_revision=n.revision, quote=quote)
        answer_citations["sources"] = list(sources.values())
        if cited != {s["note_id"] for s in sources.values()}:
            has_evidence, abstain_reason = False, "引用的原话已变更，请重新查询"
            answer_citations = {"memory_ids": [], "note_ids": [], "sources": []}
        total_ms = round((time.perf_counter() - total_t0) * 1000, 2)
        trace_stages.append({
            "stage": "6. 证据门控与回答装配",
            "kind": "gate",
            "duration_ms": round((time.perf_counter() - t_final) * 1000, 2),
            "summary": ("证据充分，允许带引用作答" if has_evidence else (abstain_reason or "未找到相关证据，拒答不编造")),
            "detail": {
                "has_sufficient_evidence": has_evidence,
                "abstain_reason": abstain_reason,
                "cited_memories": len(accepted_mems),
                "cited_notes": len(notes_by_id),
                "cited_versions": len(history_versions),
                "total_duration_ms": total_ms,
            },
        })

        return {
            "question": original_question,
            "answer": answer if has_evidence else "现有记录不足，无法确认。",
            "answer_status": ("partial" if unanswered else "complete") if has_evidence else "insufficient",
            "answer_citations": answer_citations,
            "query_mode": query_mode,
            "has_sufficient_evidence": has_evidence,
            "abstain_reason": abstain_reason,
            "pools": {"memories": mem_pool, "notes": note_pool},
            "fused_top_k": {
                "memory_ids": [h.card.memory_id for h in mem_hits],
                "note_ids": [h.note.note_id for h in note_hits],
            },
            "context": {
                "memories": [h.card.to_dict() for h in accepted_mems],
                "notes": [n.to_dict() for n in notes_by_id.values()] if allow_raw else [],
                "memory_versions": history_versions,
                "tasks": tool_tasks,
            },
            "citations": {
                "memory_ids": [h.card.memory_id for h in accepted_mems],
                "note_ids": list(notes_by_id.keys()),
                "memory_versions": [(v["memory_id"], v["version"]) for v in history_versions],
            },
            "trace": {
                "operation": "ask",
                "space_id": space_id,
                "input": question,
                "total_duration_ms": total_ms,
                "stages": trace_stages,
            },
        }
