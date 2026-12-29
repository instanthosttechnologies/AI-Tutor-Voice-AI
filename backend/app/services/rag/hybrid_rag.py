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
    """Executes metadata-filtered semantic + keyword Hybrid RAG search over `knowledge_chunks`."""
    q = db.query(KnowledgeChunk)
    if product_code:
        q = q.filter(KnowledgeChunk.product_code.in_([product_code.upper(), "GENERAL"]))
    if topic_slug:
        q = q.filter(KnowledgeChunk.topic_slug == topic_slug)

    candidates = q.all()
    if not candidates and (product_code or topic_slug):
        # Relax topic filter first, then product filter
        q2 = db.query(KnowledgeChunk)
        if product_code:
            q2 = q2.filter(KnowledgeChunk.product_code.in_([product_code.upper(), "GENERAL"]))
        candidates = q2.all()
    if not candidates:
        candidates = db.query(KnowledgeChunk).all()

    q_vec = embedding_service.embed_text(query)

    scored: list[tuple[float, Dict[str, Any]]] = []
    for c in candidates:
        vec_sim = cosine_similarity(q_vec, c.embedding)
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
