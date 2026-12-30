"""Hybrid RAG Retrieval Engine (Step 08).

Combines:
1. Structured PostgreSQL/SQL retrieval (exact torque, maintenance intervals, warranty, parts, ASCs)
2. Semantic exact cosine vector similarity (pgvector native on PG, numpy exact cosine on SQLite)
3. Keyword / token lexical overlap scoring
4. Product & topic metadata filtering
5. Reciprocal-rank & weighted evidence fusion
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.handbook import KnowledgeChunk
from app.services.rag.embeddings import canonicalize_bilingual, cosine_similarity, embedding_service

_WORD_RE = re.compile(r"[a-zA-Z0-9]+")


def _keyword_score(query: str, text: str) -> float:
    q_words = set(_WORD_RE.findall(canonicalize_bilingual(query)))
    stop = {"the", "is", "are", "of", "for", "to", "in", "a", "an", "on", "what", "tell", "me", "about", "please", "give", "and", "or", "with"}
    q_words -= stop
    if not q_words:
        return 0.0
    t_words = set(_WORD_RE.findall((text or "").lower()))
    hits = len(q_words & t_words)
    return hits / len(q_words)


def hybrid_search_chunks(
    db: Session,
    query: str,
    product_code: Optional[str] = None,
    topic_slug: Optional[str] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Executes metadata-filtered semantic + keyword Hybrid RAG search over `knowledge_chunks`.

    Uses native pgvector cosine distance (`<=>`) on PostgreSQL, and exact numpy cosine
    similarity on SQLite for isolated offline tests.
    """
    q_vec = embedding_service.embed_text(query)
    is_pg = db.bind is not None and db.bind.dialect.name == "postgresql"

    def _base_filter(stmt):
        if product_code:
            stmt = stmt.filter(KnowledgeChunk.product_code.in_([product_code.upper(), "GENERAL"]))
        if topic_slug:
            stmt = stmt.filter(KnowledgeChunk.topic_slug == topic_slug)
        return stmt

    if is_pg:
        from sqlalchemy import text as _sql_text

        qvec_literal = "[" + ",".join(f"{float(x):.6f}" for x in q_vec) + "]"
        dist_sql = _sql_text("embedding <=> CAST(:qvec AS vector) AS cosine_dist")
        order_sql = _sql_text("cosine_dist ASC")
        rows = (
            _base_filter(
                db.query(KnowledgeChunk, dist_sql)
                .filter(KnowledgeChunk.embedding.is_not(None))
            )
            .params(qvec=qvec_literal)
            .order_by(order_sql)
            .limit(max(top_k * 4, 20))
            .all()
        )
        if not rows and (product_code or topic_slug):
            q2 = db.query(KnowledgeChunk, dist_sql).filter(KnowledgeChunk.embedding.is_not(None))
            if product_code:
                q2 = q2.filter(KnowledgeChunk.product_code.in_([product_code.upper(), "GENERAL"]))
            rows = q2.params(qvec=qvec_literal).order_by(order_sql).limit(max(top_k * 4, 20)).all()
        if not rows:
            rows = (
                db.query(KnowledgeChunk, dist_sql)
                .filter(KnowledgeChunk.embedding.is_not(None))
                .params(qvec=qvec_literal)
                .order_by(order_sql)
                .limit(max(top_k * 4, 20))
                .all()
            )
        candidates_with_sim = [(c, max(0.0, 1.0 - float(d)) if d is not None else 0.0) for c, d in rows]
    else:
        candidates = _base_filter(db.query(KnowledgeChunk)).all()
        if not candidates and (product_code or topic_slug):
            q2 = db.query(KnowledgeChunk)
            if product_code:
                q2 = q2.filter(KnowledgeChunk.product_code.in_([product_code.upper(), "GENERAL"]))
            candidates = q2.all()
        if not candidates:
            candidates = db.query(KnowledgeChunk).all()
        candidates_with_sim = [(c, cosine_similarity(q_vec, c.embedding)) for c in candidates]

    scored: list[tuple[float, Dict[str, Any]]] = []
    for c, vec_sim in candidates_with_sim:
        kw_sim = _keyword_score(query, f"{c.title} {c.numeric_values or ''} {c.content}")
        meta_boost = 0.12 if (product_code and c.product_code == product_code.upper()) else 0.0
        if topic_slug and c.topic_slug == topic_slug:
            meta_boost += 0.12
        total = 0.55 * max(0.0, vec_sim) + 0.45 * kw_sim + meta_boost
        scored.append(
            (
                total,
                {
                    "chunk_id": c.id,
                    "product_code": c.product_code,
                    "topic_slug": c.topic_slug,
                    "chunk_type": c.chunk_type,
                    "title": c.title,
                    "content": c.content,
                    "numeric_values": c.numeric_values,
                    "printed_page": c.printed_page,
                    "physical_pdf_page": c.physical_pdf_page,
                    "document_version": c.document_version,
                    "vector_score": round(vec_sim, 4),
                    "keyword_score": round(kw_sim, 4),
                    "hybrid_score": round(total, 4),
                },
            )
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]
