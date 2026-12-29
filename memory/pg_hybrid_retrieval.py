"""PostgreSQL + pgvector hybrid retrieval, date-range note lookup, live 4-quadrant tasks, and grounded QA.

Runs entirely against Suixinji's host PostgreSQL tables (`notes`, `note_embeddings`,
`memories`, `memory_vectors`, `memory_versions`, `memory_sources`) with strict
`space_id` + `AccessContext` isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import re
import time
from typing import Any

from sqlalchemy import text

from core.time_tools import beijing_now, parse_iso_datetime, to_beijing
from memory.access import AccessContext, memory_access_allowed
from memory.fts_tokenizer import extract_query_terms, split_compound_query
from memory.models import PermissionDeniedError
from memory.pg_evidence_store import (
    OFFLINE_EMBED_MODEL,
    MemoryCardView,
    PostgresEvidenceStore,
    RawNoteRecord,
    _as_dt,
    _iso_beijing,
    _vector_literal,
    mapping_to_card,
    mapping_to_note,
)
from memory.task_quadrants import normalize_quadrant_code, project_live_task_payload


_HISTORY_CUES = (
    "历史", "以前", "之前", "曾经", "过去", "变迁", "变化", "改过", "最早",
    "演进", "那时", "原来", "后来", "搬去", "history", "previously", "used to",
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.card.memory_id,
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
    return "history" if any(cue in q for cue in _HISTORY_CUES) else "current"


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
    {"什么", "哪里", "哪儿", "多少", "情况", "安排", "计划", "内容", "原因", "方式", "城市", "时间", "日期", "地方", "事情", "记录", "要求", "偏好", "习惯", "讲究"}
)


def _extract_focus_attribute(question: str) -> str:
    q = str(question or "")
    for pat in _FOCUS_ATTR_PATTERNS:
        m = pat.search(q)
        if not m:
            continue
        attr = m.group("attr").strip()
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
        reranker: Any = None,
        llm_verifier: Any = None,
        rerank_min_prob: float = 0.08,
        abstain_rerank_threshold: float = 0.28,
    ) -> None:
        self.store = store
        self.rrf_k = int(rrf_k)
        self.reranker = reranker if reranker is not None else getattr(store, "reranker", None)
        self.llm_verifier = llm_verifier
        self.rerank_min_prob = float(rerank_min_prob)
        self.abstain_rerank_threshold = float(abstain_rerank_threshold)

    def _rerank_candidates(
        self,
        sub_queries: list[str],
        docs: list[str],
    ) -> tuple[list[float], list[float]] | None:
        """Score candidates against full query + compound sub-queries (max-pool over sub-queries)."""
        if self.reranker is None or not docs:
            return None
        scored = self.reranker.score_pairs(sub_queries[0], docs)
        if scored is None:
            return None
        best_probs, best_logits = list(scored[0]), list(scored[1])
        # For compound queries, take the maximum relevance across sub-queries so every half stays high-ranked
        for sq in sub_queries[1:]:
            sub_scored = self.reranker.score_pairs(sq, docs)
            if sub_scored is None:
                continue
            for i, (p, lg) in enumerate(zip(sub_scored[0], sub_scored[1])):
                if p > best_probs[i]:
                    best_probs[i] = p
                    best_logits[i] = lg
        return best_probs, best_logits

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
                for r in rows:
                    card = mapping_to_card(conn, r)
                    if access_context is None or memory_access_allowed(card, access_context):
                        bm25_hits.append((card, float(r["lex_score"] or 0.0)))

            type_sql = "AND m.memory_type = :mtype" if memory_type else ""
            vparams: dict[str, Any] = {"sid": space_id, "qvec": qvec, "lim": pool_size, "min_sim": min_vector_score}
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
                      AND mv.status = 'ready'
                      AND mv.embedding IS NOT NULL
                      {type_sql}
                      AND (1.0 - (mv.embedding <=> CAST(:qvec AS vector))) >= :min_sim
                    ORDER BY mv.embedding <=> CAST(:qvec AS vector) ASC
                    LIMIT :lim
                    """
                ),
                vparams,
            ).mappings().all()
            for r in vrows:
                card = mapping_to_card(conn, r)
                if access_context is None or memory_access_allowed(card, access_context):
                    vec_hits.append((card, float(r["sim"] or 0.0)))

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
        access_context: AccessContext | dict[str, Any] | None = None,
    ) -> tuple[list[RankedMemoryHit], dict[str, Any]]:
        pool_size = max(top_k * 3, 24)
        sub_queries = [query] + (split_compound_query(query) if enable_compound_split else [])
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
        pre_limit = max(top_k * 3, 24) if self.reranker is not None else top_k
        pre_ranked = _round_robin_top_k(fused, per_sq_ids, lambda h: h.card.memory_id, pre_limit)
        if self.reranker is None or not pre_ranked:
            return pre_ranked[:top_k], pool_trace

        docs = [h.card.searchable_text() for h in pre_ranked]
        scored = self._rerank_candidates(sub_queries, docs)
        if scored is None:
            return pre_ranked[:top_k], pool_trace

        probs, logits = scored
        max_rrf = max((h.rrf_score for h in pre_ranked), default=1.0) or 1.0
        reranked: list[RankedMemoryHit] = []
        for idx, (h, p, lg) in enumerate(zip(pre_ranked, probs, logits), start=1):
            norm_rrf = h.rrf_score / max_rrf
            final_s = 0.58 * p + 0.22 * max(0.0, h.vector_score) + 0.20 * norm_rrf
            reranked.append(
                RankedMemoryHit(
                    card=h.card,
                    rrf_score=h.rrf_score,
                    bm25_rank=h.bm25_rank,
                    bm25_score=h.bm25_score,
                    vector_rank=h.vector_rank,
                    vector_score=h.vector_score,
                    rerank_score=p,
                    rerank_logit=lg,
                    pre_rerank_rank=idx,
                    final_score=final_s,
                )
            )
        reranked.sort(key=lambda h: (h.final_score, h.rerank_score or 0.0, h.rrf_score), reverse=True)
        # For compound queries, still guarantee top reranked evidence per child sub-query
        if len(sub_queries) > 1:
            per_sq_reranked: list[list[str]] = [[h.card.memory_id for h in reranked]]
            for sq in sub_queries[1:]:
                sq_scored = self.reranker.score_pairs(sq, docs)
                if sq_scored is not None:
                    sq_order = sorted(range(len(pre_ranked)), key=lambda i: sq_scored[0][i], reverse=True)
                    per_sq_reranked.append([pre_ranked[i].card.memory_id for i in sq_order])
            out = _round_robin_top_k(reranked, per_sq_reranked, lambda h: h.card.memory_id, top_k)
        else:
            out = reranked[:top_k]
        pool_trace["rerank_applied"] = True
        pool_trace["rerank_model"] = getattr(self.reranker, "active_model", "cross-encoder")
        return out, pool_trace

    def search_notes(
        self,
        space_id: str,
        query: str,
        *,
        top_k: int = 8,
        min_vector_score: float = 0.25,
        enable_compound_split: bool = True,
    ) -> tuple[list[RankedNoteHit], dict[str, Any]]:
        pool_size = max(top_k * 3, 20)
        sub_queries = [query] + (split_compound_query(query) if enable_compound_split else [])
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
        pre_limit = max(top_k * 3, 24) if self.reranker is not None else top_k
        pre_ranked = _round_robin_top_k(fused, per_sq_ids, lambda h: h.note.note_id, pre_limit)
        if self.reranker is None or not pre_ranked:
            return pre_ranked[:top_k], pool_trace

        docs = [h.note.visible_content() for h in pre_ranked]
        scored = self._rerank_candidates(sub_queries, docs)
        if scored is None:
            return pre_ranked[:top_k], pool_trace

        probs, logits = scored
        max_rrf = max((h.rrf_score for h in pre_ranked), default=1.0) or 1.0
        reranked: list[RankedNoteHit] = []
        for idx, (h, p, lg) in enumerate(zip(pre_ranked, probs, logits), start=1):
            norm_rrf = h.rrf_score / max_rrf
            final_s = 0.58 * p + 0.22 * max(0.0, h.vector_score) + 0.20 * norm_rrf
            reranked.append(
                RankedNoteHit(
                    note=h.note,
                    rrf_score=h.rrf_score,
                    bm25_rank=h.bm25_rank,
                    bm25_score=h.bm25_score,
                    vector_rank=h.vector_rank,
                    vector_score=h.vector_score,
                    rerank_score=p,
                    rerank_logit=lg,
                    pre_rerank_rank=idx,
                    final_score=final_s,
                )
            )
        reranked.sort(key=lambda h: (h.final_score, h.rerank_score or 0.0, h.rrf_score), reverse=True)
        if len(sub_queries) > 1:
            per_sq_reranked = [[h.note.note_id for h in reranked]]
            for sq in sub_queries[1:]:
                sq_scored = self.reranker.score_pairs(sq, docs)
                if sq_scored is not None:
                    sq_order = sorted(range(len(pre_ranked)), key=lambda i: sq_scored[0][i], reverse=True)
                    per_sq_reranked.append([pre_ranked[i].note.note_id for i in sq_order])
            out = _round_robin_top_k(reranked, per_sq_reranked, lambda h: h.note.note_id, top_k)
        else:
            out = reranked[:top_k]
        pool_trace["rerank_applied"] = True
        pool_trace["rerank_model"] = getattr(self.reranker, "active_model", "cross-encoder")
        return out, pool_trace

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

        with self.store.read_conn() as conn:
            rows = conn.execute(
                text("SELECT * FROM memories WHERE space_id = :sid AND memory_type = 'task' AND status = 'active'"),
                {"sid": space_id},
            ).mappings().all()
            cards = [mapping_to_card(conn, r) for r in rows]

        matched: list[dict[str, Any]] = []
        for card in cards:
            if access_context is not None and not memory_access_allowed(card, access_context):
                continue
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

    def get_memory_history(self, space_id: str, memory_id: str) -> list[dict[str, Any]]:
        with self.store.read_conn() as conn:
            owner_space = conn.execute(text("SELECT space_id FROM memories WHERE id = :mid"), {"mid": memory_id}).scalar_one_or_none()
            if owner_space is not None and str(owner_space) != space_id:
                raise PermissionDeniedError("Access denied to memory history in another space")
            rows = conn.execute(
                text(
                    "SELECT * FROM memory_versions WHERE memory_id = :mid ORDER BY version ASC"
                ),
                {"mid": memory_id},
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
                        "evidences": evs or [],
                        "created_at": _iso_beijing(r["created_at"]),
                    }
                )
            return out

    def retrieve_grounded_context(
        self,
        space_id: str,
        question: str,
        *,
        top_k: int = 8,
        min_vector_score: float = 0.25,
        access_context: AccessContext | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Conflict 06: Retrieve dual-source grounded context with full stage-by-stage telemetry."""
        total_t0 = time.perf_counter()
        trace_stages: list[dict[str, Any]] = []

        # Stage 1: Route & query analysis
        t0 = time.perf_counter()
        query_mode = detect_query_mode(question)
        sub_queries = [question] + split_compound_query(question)
        focus_attr = _extract_focus_attribute(question)
        wants_tasks = any(k in question for k in ("待办", "任务", "没完成", "没做完", "Q1", "Q2", "Q3", "Q4", "象限", "取消掉", "已完成"))
        trace_stages.append({
            "stage": "1. 意图分析与拆句",
            "kind": "route",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"模式={query_mode}，拆出 {len(sub_queries)} 个查询" + (f"，焦点属性=「{focus_attr}」" if focus_attr else ""),
            "detail": {"query_mode": query_mode, "sub_queries": sub_queries, "focus_attr": focus_attr, "task_tool_hint": wants_tasks},
        })

        # Stage 2: Dual-channel recall (BM25/tsvector + pgvector) & optional Cross-Encoder rerank on Memories
        t_mem = time.perf_counter()
        mem_hits, mem_pool = self.search_memories(
            space_id, question, top_k=top_k, min_vector_score=min_vector_score, access_context=access_context
        )
        mem_ms = round((time.perf_counter() - t_mem) * 1000, 2)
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
                        "title": h.card.title,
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
        t_note = time.perf_counter()
        note_hits, note_pool = self.search_notes(
            space_id, question, top_k=top_k, min_vector_score=min_vector_score
        )
        note_ms = round((time.perf_counter() - t_note) * 1000, 2)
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
                        "preview": h.note.visible_content()[:60],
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

        # Stage 4: Calibrated threshold filter & source provenance expansion
        t_gate = time.perf_counter()
        if rerank_used or note_rerank_used:
            accepted_mems = [
                h for h in mem_hits
                if (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
                or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42))
            ]
            accepted_notes = [
                h for h in note_hits
                if (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
                or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42))
            ]
        else:
            accepted_mems = [h for h in mem_hits if h.bm25_rank is not None or h.vector_score >= 0.42]
            accepted_notes = [h for h in note_hits if h.bm25_rank is not None or h.vector_score >= 0.42]
        dropped_mems = [h.card.memory_id for h in mem_hits if h not in accepted_mems]
        dropped_notes = [h.note.note_id for h in note_hits if h not in accepted_notes]

        notes_by_id: dict[str, RawNoteRecord] = {h.note.note_id: h.note for h in accepted_notes}
        expanded_source_ids: list[str] = []
        with self.store.read_conn() as conn:
            for mh in accepted_mems[:4]:
                for ev in mh.card.evidences:
                    if ev.note_id not in notes_by_id:
                        nr = conn.execute(
                            text("SELECT * FROM notes WHERE id = :nid AND space_id = :sid AND is_forgotten = false"),
                            {"nid": ev.note_id, "sid": space_id},
                        ).mappings().one_or_none()
                        if nr:
                            notes_by_id[ev.note_id] = mapping_to_note(nr)
                            expanded_source_ids.append(ev.note_id)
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
            for mh in accepted_mems[:4]:
                vers = self.get_memory_history(space_id, mh.card.memory_id)
                history_versions.extend(vers)
                with self.store.read_conn() as conn:
                    for v in vers:
                        for ev in v.get("evidences") or []:
                            nid = str(ev.get("note_id") or "")
                            if nid and nid not in notes_by_id:
                                nr = conn.execute(
                                    text("SELECT * FROM notes WHERE id = :nid AND space_id = :sid AND is_forgotten = false"),
                                    {"nid": nid, "sid": space_id},
                                ).mappings().one_or_none()
                                if nr:
                                    notes_by_id[nid] = mapping_to_note(nr)
                                    hist_note_added.append(nid)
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
            want_status = "done" if any(k in question for k in ("已完成", "做完的", "取消掉")) else "todo"
            want_cr = "cancelled" if "取消" in question else ""
            want_quads = [q for q in ("Q1", "Q2", "Q3", "Q4") if q in question.upper()]
            tool_tasks, task_total = self.query_tasks(
                space_id, task_status=want_status, close_reason=want_cr, quadrants=want_quads, limit=20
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

        # Stage 6: Grounding & calibrated abstention gate (+ optional CRAG LLM Answerability Verifier)
        t_final = time.perf_counter()
        has_evidence = bool(accepted_mems or accepted_notes or tool_tasks)
        abstain_reason = ""
        verifier_result: dict[str, Any] | None = None

        if has_evidence and not tool_tasks and self.llm_verifier is not None and getattr(self.llm_verifier, "enabled", False):
            # CRAG Grounded Answerability Verification Gate: checks whether retrieved evidence truly answers the asked attribute
            ev_blocks = (
                [f"[记忆卡:{h.card.title}] {h.card.summary}" for h in accepted_mems[:6]]
                + [f"[原话] {n.visible_content()}" for n in list(notes_by_id.values())[:6]]
            )
            verifier_result = self.llm_verifier.verify_evidence_answerable(question, ev_blocks)
            if not verifier_result.get("answerable", True):
                has_evidence = False
                abstain_reason = f"CRAG 证据可回答性精核拒答：{verifier_result.get('reason') or '证据未包含所问具体细节'}"
        else:
            if has_evidence and not tool_tasks and max_rerank_prob is not None and max_rerank_prob < self.abstain_rerank_threshold:
                has_evidence = False
                abstain_reason = (
                    f"最高语义精排置信度 {max_rerank_prob:.3f} 低于门控阈值 {self.abstain_rerank_threshold:.2f}，判定证据不足、拒绝编造"
                )
            if has_evidence and focus_attr and not tool_tasks:
                # When Cross-Encoder is highly confident (>= 0.72), allow semantic paraphrases (e.g. 履历↔简历)
                if max_rerank_prob is None or max_rerank_prob < 0.72:
                    evidence_blob = "\n".join(
                        [h.card.title + " " + h.card.summary for h in accepted_mems]
                        + [n.visible_content() for n in notes_by_id.values()]
                    ).lower()
                    fa = focus_attr.lower()
                    candidates = [fa]
                    if len(fa) >= 4:
                        candidates.append(fa[-3:])
                        candidates.append(fa[-2:])
                    if not any(c in evidence_blob for c in candidates):
                        has_evidence = False
                        abstain_reason = f"召回内容中未出现所追问的焦点属性「{focus_attr}」，判定证据不足"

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
            "question": question,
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
                "notes": [n.to_dict() for n in notes_by_id.values()],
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
