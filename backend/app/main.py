from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.guest_sessions import router as guest_router
from app.api.v1.tutor import router as tutor_router
from app.api.v1.voice_ws import router as voice_ws_router
from app.core.config import settings
from app.core.logging_config import configure_logging
from app.db.base import Base
from app.db.session import SessionLocal, engine, ensure_pgvector_extension
import app.models  # noqa: F401
from app.services.ingestion.seeder import seed_jai_handbook

logger = configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.core.security import validate_security_startup
    validate_security_startup(engine)
    ensure_pgvector_extension(engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        from app.services.voice.persistent_safeguards import recover_abandoned_sessions_on_startup
        recovered = recover_abandoned_sessions_on_startup(db)
        if recovered:
            logger.warning("Recovered %d abandoned live acceptance session(s) on startup.", recovered)
        info = seed_jai_handbook(db)
        logger.info("JAI Handbook seed status: %s", info)
    finally:
        db.close()
    # Safe single-worker startup embedding warm-up (eliminates cold first-query spike)
    from app.services.rag.embeddings import embedding_service
    if embedding_service.provider == "sentence_transformer":
        warmup_ms = embedding_service.warm_up()
        logger.info("Embedding model warmed up on CPU in %.2f ms", warmup_ms)
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.API_V1_STR, tags=["auth"])
app.include_router(guest_router, prefix=settings.API_V1_STR, tags=["guest"])
app.include_router(tutor_router, prefix=settings.API_V1_STR, tags=["tutor"])
app.include_router(voice_ws_router, prefix=settings.API_V1_STR, tags=["voice"])


@app.get("/")
def root():
    return {
        "name": settings.PROJECT_NAME,
        "status": "running",
        "docs": "/docs",
        "api_prefix": settings.API_V1_STR,
    }
