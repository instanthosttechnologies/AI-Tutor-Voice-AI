"""Re-embeds all handbook KnowledgeChunk records using the configured embedding provider."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal
from app.models.handbook import KnowledgeChunk
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.hybrid_rag import hybrid_search_chunks


def main() -> None:
    provider = os.environ.get("EMBEDDING_PROVIDER", "sentence_transformer")
    svc = EmbeddingService(provider=provider, dim=384)
    db = SessionLocal()
    try:
        chunks = db.query(KnowledgeChunk).all()
        for c in chunks:
            parts = [
                c.product_code or "",
                c.topic_slug or "",
                c.title or "",
                c.component_name or "",
                c.numeric_values or "",
                c.content or "",
            ]
            c.embedding = svc.embed_text(" ".join(p for p in parts if p))
            c.embedding_model = svc.model_label
        db.commit()
        print(f"REEMBEDDED_CHUNKS: {len(chunks)} | MODEL: {svc.model_label}")

        queries = [
            "TMS U-bolt tightening torque Nm",
            "brake lining wear down to rivets",
            "ट्रेलर एक्सल टॉर्क",
            "एयर सस्पेंशन वारंटी",
        ]
        for q in queries:
            hits = hybrid_search_chunks(db, q, top_k=2)
            top = hits[0]
            print(
                f"QUERY: {q} -> TOP: {top['product_code']}/{top['topic_slug']} "
                f"(vec={top['vector_score']}, kw={top['keyword_score']}, hybrid={top['hybrid_score']})"
            )
    finally:
        db.close()


if __name__ == "__main__":
    main()
