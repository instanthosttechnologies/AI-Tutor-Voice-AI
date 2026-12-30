"""End-to-end PostgreSQL 18 + pgvector 1.0.0 verification script."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

from sqlalchemy import create_engine, text
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.handbook import KnowledgeChunk
from app.services.ingestion.seeder import seed_jai_handbook
from app.services.rag.embeddings import EmbeddingService
from app.services.rag.hybrid_rag import hybrid_search_chunks
from app.services.tutor.engine import process_tutor_turn


def main() -> None:
    print("=== 1. ROLE, PRIVILEGE & PGVECTOR CHECK ===")
    for label, url in [("DEV", settings.DATABASE_URL), ("TEST", settings.TEST_DATABASE_URL)]:
        eng = create_engine(url)
        with eng.connect() as c:
            db_name, role, is_super = c.execute(
                text("SELECT current_database(), current_user, (SELECT rolsuper FROM pg_roles WHERE rolname = current_user)")
            ).one()
            vec_ver = c.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar_one()
            col_type = c.execute(
                text("SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a JOIN pg_class cl ON a.attrelid=cl.oid WHERE cl.relname='knowledge_chunks' AND a.attname='embedding'")
            ).scalar_one()
            print(f"{label}: db={db_name} role={role} superuser={is_super} pgvector={vec_ver} col_type={col_type}")
        eng.dispose()

    print("=== 2. SEED DEV DATABASE & EMBED WITH MULTILINGUAL SENTENCE-TRANSFORMER ===")
    db = SessionLocal()
    try:
        seed_info = seed_jai_handbook(db)
        print("SEED:", seed_info)

        svc = EmbeddingService(provider="sentence_transformer", dim=384)
        chunks = db.query(KnowledgeChunk).all()
        for c in chunks:
            parts = [c.product_code or "", c.topic_slug or "", c.title or "", c.component_name or "", c.numeric_values or "", c.content or ""]
            c.embedding = svc.embed_text(" ".join(p for p in parts if p))
            c.embedding_model = svc.model_label
        db.commit()
        print(f"EMBEDDED_CHUNKS={len(chunks)} MODEL={svc.model_label}")

        print("=== 3. TABLE ROW COUNTS (DEV) ===")
        tbls = db.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        ).scalars().all()
        for t in tbls:
            cnt = db.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar_one()
            print(f"  {t}: {cnt}")

        print("=== 4. NATIVE PGVECTOR HYBRID RAG RETRIEVAL & LATENCY ===")
        queries = [
            ("TMS U-bolt tightening torque Nm", "TMS", "torque"),
            ("brake lining wear down to rivets", "TA", "donts"),
            ("ट्रेलर एक्सल टॉर्क", "TA", None),
            ("एयर सस्पेंशन वारंटी", "TAS", "warranty"),
            ("TA warranty kitna hai", "TA", "warranty"),
        ]
        times = []
        for q, expected_p, expected_t in queries:
            t0 = time.perf_counter()
            hits = hybrid_search_chunks(db, q, top_k=2)
            ms = (time.perf_counter() - t0) * 1000.0
            times.append(ms)
            top = hits[0]
            print(f"  [{ms:.1f}ms] '{q}' -> {top['product_code']}/{top['topic_slug']} (vec={top['vector_score']}, kw={top['keyword_score']}, hybrid={top['hybrid_score']})")
        print(f"AVG_PG_RAG_MS={sum(times)/len(times):.2f}")

        print("=== 5. PERSISTENT CONVERSATION MEMORY & EN/HI/HINGLISH ===")
        sid = "pg-verify-mem-1"
        r1 = process_tutor_turn(db, sid, "Trailer Axle")
        r2 = process_tutor_turn(db, sid, "Don'ts")
        r3 = process_tutor_turn(db, sid, "Explain step by step")
        r4 = process_tutor_turn(db, sid, "Next point")
        r5 = process_tutor_turn(db, sid, "Switch to Hindi")
        r6 = process_tutor_turn(db, sid, "वारंटी कितनी है")
        print(f"  r1_prod={r1['selected_product_code']} r2_topic={r2['selected_topic_slug']} r3_pt={r3['current_point_index']} r4_pt={r4['current_point_index']} r5_lang={r5['language']} r6_lang={r6['language']}")
        assert r1["selected_product_code"] == "TA"
        assert r2["selected_topic_slug"] == "donts"
        assert r3["current_point_index"] == 0
        assert r4["current_point_index"] == 1
        assert r5["language"] == "hi-IN" and r6["language"] == "hi-IN"
        print("PG_MEMORY_AND_BILINGUAL=PASS")
    finally:
        db.close()


if __name__ == "__main__":
    main()
