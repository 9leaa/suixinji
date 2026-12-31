"""PostgreSQL + pgvector hybrid retrieval, date-range note lookup, live 4-quadrant tasks, and profile reads.

Runs directly against PostgreSQL tables (`notes`, `note_embeddings`, `memories`,
`memory_vectors`, `memory_versions`, `memory_sources`) with strict `space_id` +
`AccessContext` isolation.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
import json
from typing import Any

from sqlalchemy import text

from core.time_tools import beijing_now, parse_iso_datetime, to_beijing
from memory import profile_view as profiles
from memory.access import AccessContext, memory_access_allowed
from memory.fts_tokenizer import extract_query_terms, split_compound_query
from memory.models import PermissionDeniedError
from memory.pg_evidence_store import (
    MemoryCardView,
    PostgresEvidenceStore,
    RawNoteRecord,
    _as_dt,
    _iso_beijing,
    _vector_literal,
    mapping_to_note,
    mappings_to_cards,
)
from memory.task_quadrants import normalize_quadrant_code, project_live_task_payload

_USE_STORE = object()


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


def _build_pg_or_tsquery(query: str) -> str:
    terms = extract_query_terms(query)
    if not terms:
        return ""
    safe_terms = [t.replace("'", "") for t in terms if t.replace("'", "")]
    return " | ".join(safe_terms)


def _sub_queries(query: str, enable_compound_split: bool) -> list[str]:
    if not enable_compound_split:
        return [query]
    return list(dict.fromkeys([query, *split_compound_query(query)]))[:7]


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
    """Single-path hybrid retrieval (BM25 + pgvector RRF + Cross-Encoder rerank) and structured read tools."""

    def __init__(
        self,
        store: PostgresEvidenceStore,
        *,
        rrf_k: int = 60,
        reranker: Any = _USE_STORE,
        rerank_min_prob: float = 0.08,
    ) -> None:
        self.store = store
        self.rrf_k = int(rrf_k)
        self.reranker = reranker if reranker is not _USE_STORE else getattr(store, "reranker", None)
        self.rerank_min_prob = float(rerank_min_prob)

    def _rerank(self, queries, pools, top_k):
        """Share Cross-Encoder calls across cards and notes while keeping each pool's RRF scale."""
        groups = [hits for hits, _ in pools]
        docs = [
            h.card.searchable_text(for_rerank=True) if isinstance(h, RankedMemoryHit) else h.note.visible_content()
            for hits in groups
            for h in hits
        ]
        if self.reranker is None or not docs:
            return [hits[:top_k] for hits in groups]
        scores = [self.reranker.score_pairs(query, docs) for query in queries]
        if scores[0] is None:
            return [hits[:top_k] for hits in groups]
        scores = [score for score in scores if score is not None]
        out, offset = [], 0
        for hits, trace in pools:
            max_rrf = max((h.rrf_score for h in hits), default=1.0) or 1.0
            ranked = []
            for i, hit in enumerate(hits, offset):
                prob, logit = max((p[i], lg[i]) for p, lg in scores)
                final = 0.58 * prob + 0.22 * max(0, hit.vector_score) + 0.20 * hit.rrf_score / max_rrf
                ranked.append(
                    replace(hit, pre_rerank_rank=i - offset + 1, rerank_score=prob, rerank_logit=logit, final_score=final)
                )
            ranked.sort(key=lambda h: (h.final_score, h.rerank_score, h.rrf_score), reverse=True)
            if len(scores) > 1:
                def identity(h):
                    return h.card.memory_id if isinstance(h, RankedMemoryHit) else h.note.note_id

                per_query = [[identity(h) for h in ranked]]
                for probs, _ in scores[1:]:
                    order = sorted(range(len(hits)), key=lambda k: probs[offset + k], reverse=True)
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
            vparams: dict[str, Any] = {
                "model": self.store.embed_model_name,
                "sid": space_id,
                "qvec": qvec,
                "lim": pool_size,
                "min_sim": min_vector_score,
            }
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
            cards = {
                card.memory_id: card
                for card in mappings_to_cards(conn, list(unique.values()))
                if access_context is None or memory_access_allowed(card, access_context)
            }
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
        sub_queries = _sub_queries(query, enable_compound_split)
        items_by_id: dict[str, MemoryCardView] = {}
        rrf_scores: dict[str, float] = {}
        best_bm25: dict[str, tuple[int, float]] = {}
        best_vec: dict[str, tuple[int, float]] = {}
        per_sq_ids: list[list[str]] = []
        pool_trace: dict[str, Any] = {"bm25_ids": [], "vector_ids": [], "sub_queries": sub_queries}

        for q_idx, sq in enumerate(sub_queries):
            weight = 1.0 if q_idx == 0 else 0.85
            bm25_hits, vec_hits = self._search_memories_single(
                space_id,
                sq,
                memory_type=memory_type,
                pool_size=pool_size,
                min_vector_score=min_vector_score,
                access_context=access_context,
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
        sub_queries = _sub_queries(query, enable_compound_split)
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

    def _link_sources(self, space_id, hits, note_hits, access_context, pool_size):
        """Follow recalled original words back to cards even when a later revision changed their vocabulary."""
        if not note_hits:
            return hits
        notes = {h.note.note_id: i for i, h in enumerate(note_hits, 1)}
        with self.store.read_conn() as conn:
            rows = conn.execute(
                text("""
                WITH linked AS (
                    SELECT s.memory_id, min(array_position(CAST(:nids AS text[]), s.note_id::text)) AS source_rank
                    FROM memory_sources s JOIN notes n ON n.id=s.note_id
                    WHERE n.space_id=:sid AND s.note_id=ANY(:nids) AND n.revision=s.note_revision AND NOT n.is_forgotten
                    GROUP BY s.memory_id
                )
                SELECT m.*, l.source_rank FROM linked l JOIN memories m ON m.id=l.memory_id
                WHERE m.space_id=:sid AND m.status='active'
                ORDER BY l.source_rank, m.event_time DESC, m.id LIMIT :lim
            """),
                dict(nids=list(notes), sid=space_id, lim=pool_size),
            ).mappings().all()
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

    def _filter_non_user_hits(self, space_id: str, query: str, mem_hits: list[Any], note_hits: list[Any]):
        """When the query does not name a third party, exclude pure third-party cards and notes before reranking."""
        from memory.preference_themes import is_non_user_memory, is_pure_non_user_note, query_mentions_third_party

        known_labels: set[str] = set()
        non_user_mems: set[str] = set()
        for h in mem_hits:
            flag, label, _, _ = is_non_user_memory(h.card)
            if flag:
                non_user_mems.add(h.card.memory_id)
                if label:
                    known_labels.add(label)

        note_ids = [h.note.note_id for h in note_hits]
        cards_by_note: dict[str, list[Any]] = {}
        if note_ids:
            with self.store.read_conn() as conn:
                rows = conn.execute(
                    text("""
                        SELECT s.note_id, m.*
                        FROM memory_sources s
                        JOIN memories m ON m.id = s.memory_id
                        WHERE m.space_id = :sid AND m.status = 'active' AND s.note_id = ANY(:nids)
                    """),
                    {"sid": space_id, "nids": note_ids},
                ).mappings().all()
                if rows:
                    unique_rows = {r["id"]: r for r in rows}
                    cards_by_id = {c.memory_id: c for c in mappings_to_cards(conn, list(unique_rows.values()))}
                    for r in rows:
                        card = cards_by_id.get(str(r["id"]))
                        if card is not None:
                            cards_by_note.setdefault(str(r["note_id"]), []).append(card)
                            flag, label, _, _ = is_non_user_memory(card)
                            if flag and label:
                                known_labels.add(label)

        if query_mentions_third_party(query, known_labels):
            return mem_hits, note_hits

        filtered_mems = [h for h in mem_hits if h.card.memory_id not in non_user_mems]
        filtered_notes = [
            h for h in note_hits if not is_pure_non_user_note(h.note.visible_content(), cards_by_note.get(h.note.note_id, ()))
        ]
        return filtered_mems, filtered_notes

    def catalog_hints(
        self,
        space_id: str,
        query: str,
        *,
        limit: int = 16,
        access_context: AccessContext | dict[str, Any] | None = None,
        exclude_texts: list[str] | None = None,
    ) -> list[str]:
        """Return a compact, deduplicated list of this space's own short memory titles/aliases for low-confidence rewrites."""
        from memory.preference_themes import is_non_user_memory, query_mentions_third_party

        cards: list[MemoryCardView] = []
        try:
            qvec = _vector_literal(self.store.embed_text(query, is_query=True))
        except Exception:
            qvec = ""

        with self.store.read_conn() as conn:
            rows = []
            if qvec:
                rows = conn.execute(
                    text("""
                        SELECT m.*
                        FROM memory_vectors mv
                        JOIN memories m ON m.id = mv.memory_id
                        WHERE m.space_id = :sid
                          AND m.status = 'active'
                          AND mv.status = 'ready'
                          AND mv.model = :model
                          AND mv.embedding IS NOT NULL
                        ORDER BY mv.embedding <=> CAST(:qvec AS vector) ASC
                        LIMIT 96
                    """),
                    {"sid": space_id, "model": self.store.embed_model_name, "qvec": qvec},
                ).mappings().all()
            if not rows:
                rows = conn.execute(
                    text("""
                        SELECT m.*
                        FROM memories m
                        WHERE m.space_id = :sid AND m.status = 'active'
                        ORDER BY m.updated_at DESC
                        LIMIT 96
                    """),
                    {"sid": space_id},
                ).mappings().all()
            if rows:
                cards = [
                    c for c in mappings_to_cards(conn, list(rows))
                    if access_context is None or memory_access_allowed(c, access_context)
                ]

        known_labels: set[str] = set()
        non_user_ids: set[str] = set()
        for c in cards:
            flag, label, _, _ = is_non_user_memory(c)
            if flag:
                non_user_ids.add(c.memory_id)
                if label:
                    known_labels.add(label)
        allow_third_party = query_mentions_third_party(query, known_labels)

        seen_titles: set[str] = set()
        fact_like: list[str] = []
        task_like: list[str] = []
        skip_blob = "\n".join(exclude_texts or [])
        for c in cards:
            if not allow_third_party and c.memory_id in non_user_ids:
                continue
            p = c.payload or {}
            if c.memory_type == "task" and str(p.get("close_reason") or "").strip() == "dropped":
                continue
            title = str(c.title or "").strip()[:32]
            if not title or title in seen_titles or (skip_blob and title in skip_blob):
                continue
            seen_titles.add(title)
            aliases = [str(a).strip() for a in (p.get("search_aliases") or []) if str(a).strip() and str(a).strip() not in title][:2]
            entry = f"{title}({ '/'.join(aliases) })" if aliases else title
            if c.memory_type == "task":
                task_like.append(entry)
            else:
                fact_like.append(entry)

        pool_cap = max(limit * 4, 48)
        fact_cap = max(pool_cap - 12, int(pool_cap * 0.75))
        candidates = fact_like[:fact_cap] + task_like[: max(0, pool_cap - len(fact_like[:fact_cap]))]
        if len(candidates) < pool_cap:
            candidates += [x for x in fact_like[fact_cap:] if x not in candidates][: pool_cap - len(candidates)]
        if self.reranker is not None and len(candidates) > 1:
            try:
                scored = self.reranker.score_pairs(query, candidates)
                if scored is not None:
                    _, logits = scored
                    candidates = [item for _, item in sorted(zip(logits, candidates), key=lambda x: x[0], reverse=True)]
            except Exception:
                pass
        return candidates[:limit]

    def search_evidence(
        self,
        space_id: str,
        query: str,
        *,
        top_k: int = 10,
        min_vector_score: float = 0.25,
        access_context: AccessContext | dict[str, Any] | None = None,
        enable_compound_split: bool = True,
    ) -> dict[str, Any]:
        """Retrieve live, revision-checked notes, cards, and low-confidence clues for the M9 QA agent."""
        sub_queries = _sub_queries(query, enable_compound_split)
        self.store.prewarm_embeddings(sub_queries, is_query=True)
        recall_k = max(top_k, 12)
        mem_hits, mem_pool = self.search_memories(
            space_id,
            query,
            top_k=recall_k,
            min_vector_score=min_vector_score,
            access_context=access_context,
            enable_compound_split=enable_compound_split,
            _pool_only=True,
        )
        ctx = AccessContext.from_value(access_context)
        allow_raw = (ctx.requester or "owner") == (ctx.owner_id or "owner")
        if allow_raw:
            note_hits, note_pool = self.search_notes(
                space_id,
                query,
                top_k=recall_k,
                min_vector_score=min_vector_score,
                enable_compound_split=enable_compound_split,
                _pool_only=True,
            )
        else:
            note_hits, note_pool = [], {"bm25_ids": [], "vector_ids": [], "sub_queries": sub_queries}

        pool_size = max(36, 3 * recall_k)
        rerank_k = max(top_k, 18)
        mem_hits = self._link_sources(space_id, mem_hits, note_hits, access_context, pool_size)
        mem_hits, note_hits = self._filter_non_user_hits(space_id, query, mem_hits, note_hits)
        initial_notes = [h.note.note_id for h in note_hits]
        mem_hits, note_hits = self._rerank(sub_queries, [(mem_hits[:pool_size], mem_pool), (note_hits, note_pool)], rerank_k)

        all_rerank_scores = sorted(
            (h.rerank_score for h in (*mem_hits, *note_hits) if h.rerank_score is not None),
            reverse=True,
        )
        top1_score = round(float(all_rerank_scores[0]), 4) if all_rerank_scores else None
        score_at_6 = float(all_rerank_scores[5]) if len(all_rerank_scores) >= 6 else 0.0
        if top1_score is None:
            confidence_band = "lexical_only"
            effective_k = top_k
            low_confidence = False
        elif top1_score < 0.15:
            confidence_band = "low_confidence"
            effective_k = top_k
            low_confidence = True
        elif top1_score >= 0.70 and (top1_score - score_at_6) >= 0.45:
            confidence_band = "high_precision"
            effective_k = min(top_k, 8)
            low_confidence = False
        else:
            confidence_band = "mid_expand"
            effective_k = max(top_k, 18)
            low_confidence = False

        mem_hits = mem_hits[:effective_k]
        note_hits = note_hits[:effective_k]

        accepted_mems = [
            h
            for h in mem_hits
            if (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
            or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42 or h.source_rank))
        ]
        accepted_notes = [
            h
            for h in note_hits
            if (h.rerank_score is not None and h.rerank_score >= self.rerank_min_prob)
            or (h.rerank_score is None and (h.bm25_rank is not None or h.vector_score >= 0.42))
        ]
        dropped_notes = {h.note.note_id for h in note_hits if h not in accepted_notes}

        # Recheck card versions and live notes after inference so concurrent edits/forgets are never exposed.
        if accepted_mems:
            with self.store.read_conn() as conn:
                versions = dict(
                    conn.execute(
                        text(
                            "SELECT id,current_version FROM memories WHERE space_id=:sid AND status='active' AND id=ANY(:ids)"
                        ),
                        dict(sid=space_id, ids=[h.card.memory_id for h in accepted_mems]),
                    ).all()
                )
            accepted_mems = [replace(h, card=profiles.current_view(h.card)) for h in accepted_mems if versions.get(h.card.memory_id) == h.card.version]

        note_ids = {h.note.note_id for h in accepted_notes}
        source_ids = {e.note_id for h in accepted_mems for e in h.card.evidences}
        live = self._live_notes(space_id, note_ids | source_ids)
        notes_by_id = {
            h.note.note_id: h.note
            for h in accepted_notes
            if h.note.note_id in live and live[h.note.note_id].revision == h.note.revision
        }
        accepted_mems = [
            h
            for h in accepted_mems
            if all(e.note_id in live and live[e.note_id].revision == e.note_revision for e in h.card.evidences)
        ]
        for nid in sorted({e.note_id for h in accepted_mems for e in h.card.evidences}.difference(notes_by_id)):
            notes_by_id[nid] = live[nid]

        if low_confidence:
            shown_texts = [h.note.visible_content() for h in note_hits[:4]]
            hints = self.catalog_hints(
                space_id, query, limit=16, access_context=access_context, exclude_texts=shown_texts
            )
        else:
            hints = []

        return {
            "notes": list(notes_by_id.values()) if allow_raw else [],
            "cards": [h.card.to_dict() for h in accepted_mems],
            "clues": [
                h.note
                for h in note_hits
                if allow_raw
                and h.note.note_id in dropped_notes
                and h.note.note_id not in notes_by_id
                and h.rerank_score is not None
                and h.rerank_score < self.rerank_min_prob
            ][:2],
            "pre": initial_notes,
            "top": [h.note.note_id for h in note_hits],
            "scores": [h.rerank_score for h in note_hits],
            "subqueries": len(sub_queries),
            "confidence_band": confidence_band,
            "top1_score": top1_score,
            "effective_k": effective_k,
            "low_confidence": low_confidence,
            "catalog_hints": hints,
        }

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
        """Live `as_of` Eisenhower quadrant projection + `task_status` & `close_reason` filtering."""
        ref_now = to_beijing(as_of) if isinstance(as_of, datetime) else (parse_iso_datetime(str(as_of)) if as_of else beijing_now())
        assert ref_now is not None
        want_quads = {normalize_quadrant_code(q) for q in quadrants if normalize_quadrant_code(q)}

        filters = ["space_id=:sid", "memory_type='task'", "status='active'"]
        params: dict[str, Any] = {"sid": space_id}
        if task_status != "all":
            filters.append("coalesce(task_status, 'todo')=:state")
            params["state"] = task_status
        if subjects:
            owners = sorted(subjects)
            if "user" in subjects:
                owners.extend(profiles.SELF)
            filters.append("lower(coalesce(scope_json->'payload'->>'assignee','self'))=ANY(:owners)")
            params["owners"] = owners
        with self.store.read_conn() as conn:
            rows = conn.execute(text("SELECT * FROM memories WHERE " + " AND ".join(filters)), params).mappings().all()
            cards = mappings_to_cards(conn, rows)

        matched: list[dict[str, Any]] = []
        for card in cards:
            if access_context is not None and not memory_access_allowed(card, access_context):
                continue
            card = profiles.current_view(card)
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

        def _task_sort_key(t: dict[str, Any]):
            p = t["payload"]
            st = p["task_status"]
            cr = p.get("close_reason") or ""
            # Rank active todos first, then real completed/cancelled tasks, leaving dropped decoys last.
            tier = 2 if st == "todo" else (1 if cr in ("completed", "cancelled") else 0)
            return (tier, float(p["priority_score"]), t["memory_id"])

        matched.sort(key=_task_sort_key, reverse=True)
        return matched[offset : offset + limit], len(matched)

    def _resolve_person(self, space_id, subject, access_context):
        """Expand only a unique, live, one-hop naming relation in the owner's space."""
        owner = profiles.subject_id(subject)
        if owner == "user" or access_context is not None or len(owner) < 2:
            return {owner}, {}
        with self.store.read_conn() as conn:
            labels = conn.execute(
                text("""
                SELECT DISTINCT lower(m.subject) FROM memories m
                WHERE m.space_id=:sid AND m.status='active'
                  AND m.memory_type IN ('semantic','preference')
                  AND (lower(m.subject)=:label OR (strpos(lower(m.subject),:label)>0 AND EXISTS (
                      SELECT 1 FROM memory_sources s JOIN notes n ON n.id=s.note_id
                      WHERE s.memory_id=m.id AND n.space_id=m.space_id AND NOT n.is_forgotten
                        AND n.revision=s.note_revision AND strpos(s.quote,m.subject)>0
                        AND strpos(n.text,s.quote)>0)))
            """),
                dict(sid=space_id, label=owner),
            ).scalars().all()
            rows = conn.execute(
                text("""
                SELECT m.* FROM memories m WHERE m.space_id=:sid AND m.status='active'
                  AND m.memory_type='semantic'
                  AND EXISTS (
                    SELECT 1 FROM memory_sources s JOIN notes n ON n.id=s.note_id
                    WHERE s.memory_id=m.id AND n.space_id=m.space_id AND NOT n.is_forgotten
                      AND n.revision=s.note_revision AND s.quote ~ :markers
                      AND strpos(s.quote,m.subject)>0 AND strpos(n.text,s.quote)>0
                  )
                ORDER BY m.event_time,m.id
            """),
                dict(sid=space_id, markers=profiles.ALIAS_MARKERS),
            ).mappings().all()
            active, _ = profiles.profile_assertions(mappings_to_cards(conn, rows))
        matches = [label for label in labels if owner in profiles.person_labels(label)]
        name = matches[0] if owner not in labels and len(matches) == 1 else owner
        claims: dict[str, dict[str, Any]] = {}
        for card in active:
            base = profiles.subject_of(card)
            for ev in card.evidences:
                if alias := profiles.explicit_alias(base, ev.quote):
                    claims.setdefault(alias, {})[base] = ev
        if name in claims:
            if len(claims[name]) != 1 or matches:
                return set(), {}
            base, ev = next(iter(claims[name].items()))
            if base in claims or any(name in group for group in claims.values()):
                return set(), {}
            return {base, name}, {base: ev}
        links = {
            a: group[name]
            for a, group in claims.items()
            if len(group) == 1 and name in group and not any(a in others for others in claims.values())
        }
        return {name, *links}, links

    def _profile_cards(self, space_id, owners, access_context, predicates=(), *, same_person=False):
        labels = set(owners)
        if "user" in labels:
            labels.update(profiles.SELF)
        with self.store.read_conn() as conn:
            rows = conn.execute(
                text("""
                SELECT * FROM memories WHERE space_id=:sid AND lower(subject)=ANY(:labels)
                  AND status='active' AND memory_type IN ('semantic','preference')
                  AND (:all_fields OR predicate=ANY(:predicates))
                ORDER BY event_time DESC, updated_at DESC, id
            """),
                dict(sid=space_id, labels=list(labels), all_fields=not predicates, predicates=list(predicates)),
            ).mappings().all()
            from memory.preference_themes import is_non_user_memory

            cards = [
                c
                for c in mappings_to_cards(conn, rows)
                if profiles.subject_of(c) in owners
                and (access_context is None or memory_access_allowed(c, access_context))
                and ("user" not in owners or not is_non_user_memory(c)[0])
            ]
        return profiles.profile_assertions(cards, same_person=same_person)

    def profile(self, space_id: str, subject: str, *, access_context=None):
        """Read through current assertions so edits and erasures need no profile cache invalidation."""
        owners, links = self._resolve_person(space_id, subject, access_context)
        active, conflicts = self._profile_cards(space_id, owners, access_context, same_person=True)
        if links and (owners, links) != self._resolve_person(space_id, subject, access_context):
            active, conflicts = [], []
        return {
            "subject": subject,
            "items": [card.to_dict() for card in active],
            "summary": "。".join(profiles.statement(card).rstrip("。") for card in active),
            "conflicts": conflicts,
            "identity_sources": [
                ev.to_dict() for owner, ev in links.items() if any(profiles.subject_of(c) == owner for c in active)
            ],
        }

    def _live_notes(self, space_id, ids):
        if not ids:
            return {}
        with self.store.read_conn() as conn:
            rows = conn.execute(
                text("SELECT * FROM notes WHERE space_id=:sid AND id=ANY(:ids) AND NOT is_forgotten"),
                dict(sid=space_id, ids=list(ids)),
            ).mappings()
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
