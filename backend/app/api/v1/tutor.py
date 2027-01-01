"""FastAPI REST Endpoints for JAI AI Technical Voice Tutor."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_auth_user_if_enabled
from app.core.config import settings
from app.db.session import get_db
from app.models.auth import AuthUser
from app.models.handbook import Document, KnowledgeChunk, Product, TorqueSpecification
from app.models.tutor import Conversation, ConversationMessage, LearningProgress
from app.services.auth_service import ensure_session_ownership
from app.services.ingestion.pdf_pipeline import ingest_pdf_document
from app.services.rag.embeddings import embedding_service
from app.services.tutor import tools
from app.services.tutor.engine import process_tutor_turn
from app.services.tutor.transcript_crypto import read_message_content
from app.services.voice.languages import list_languages

router = APIRouter()


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    language: Optional[str] = "en-IN"
    mode: Optional[str] = "guided"


class EvalRequest(BaseModel):
    session_id: str
    question_id: int
    answer: str
    language: Optional[str] = "en-IN"


@router.get("/health")
def health(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "service": settings.PROJECT_NAME,
        "database_dialect": db.bind.dialect.name if db.bind else "unknown",
        "embedding_provider": embedding_service.provider,
        "embedding_model": embedding_service.model_label,
        "embedding_warmed": embedding_service.is_warmed,
        "embedding_warmup_ms": embedding_service.warmup_ms,
        "voice_mode": "mock" if settings.USE_MOCK_VOICE else "nova_sonic",
        "bedrock_model_id": settings.BEDROCK_MODEL_ID,
        "products": db.query(Product).count(),
        "chunks": db.query(KnowledgeChunk).count(),
        "documents": db.query(Document).count(),
    }


@router.get("/languages")
def get_languages():
    return {"languages": list_languages()}


@router.get("/products")
def get_products(db: Session = Depends(get_db)):
    return tools.get_available_products(db)


@router.get("/products/{product_code}/topics")
def get_topics(product_code: str, db: Session = Depends(get_db)):
    res = tools.get_product_topics(db, product_code)
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@router.get("/products/{product_code}/topics/{topic_slug}")
def get_topic(product_code: str, topic_slug: str, interval: Optional[str] = Query(None), db: Session = Depends(get_db)):
    if topic_slug in ("preventive_maintenance", "maintenance_check_points"):
        return tools.get_maintenance_schedule(
            db,
            product_code,
            interval_code=interval,
            schedule_type="preventive_schedule" if topic_slug == "preventive_maintenance" else "maintenance_check_points",
        )
    return tools.get_topic_details(db, product_code, topic_slug)


@router.get("/torque/{product_code}")
def get_torque(product_code: str, component: Optional[str] = Query(None), db: Session = Depends(get_db)):
    return tools.get_torque_specification(db, product_code, component_query=component)


@router.get("/maintenance/{product_code}")
def get_maintenance(product_code: str, interval: Optional[str] = Query(None), db: Session = Depends(get_db)):
    return tools.get_maintenance_schedule(db, product_code, interval_code=interval)


@router.get("/parts/{product_code}")
def get_parts(product_code: str, variant: Optional[str] = Query(None), q: Optional[str] = Query(None), db: Session = Depends(get_db)):
    return tools.get_part_information(db, product_code, part_query=q, variant=variant)


@router.get("/warranty/{product_code}")
def get_warranty(product_code: str, db: Session = Depends(get_db)):
    return tools.get_warranty_details(db, product_code)


@router.get("/service-centres")
def get_service_centres(q: Optional[str] = Query(None), db: Session = Depends(get_db)):
    return tools.search_service_centres(db, city_or_region=q)


@router.get("/search")
def search(q: str, product: Optional[str] = None, topic: Optional[str] = None, top_k: int = 5, db: Session = Depends(get_db)):
    return tools.search_technical_knowledge(db, query=q, product_code=product, topic_slug=topic, top_k=top_k)


@router.get("/conflicts")
def get_conflicts(db: Session = Depends(get_db)):
    torque_conflicts = db.query(TorqueSpecification).filter(TorqueSpecification.has_conflict_flag.is_(True)).all()
    return {
        "conflicts": [
            {
                "component": r.location_component,
                "torque_text": r.torque_text,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
                "conflict_note": r.conflict_note,
            }
            for r in torque_conflicts
        ]
    }


@router.post("/tutor/chat")
def tutor_chat(
    req: ChatRequest,
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    sid = req.session_id or f"session-{uuid.uuid4().hex[:12]}"
    if current_user is not None:
        try:
            ensure_session_ownership(db, current_user, session_id=sid)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Session access denied.")
    return process_tutor_turn(db, session_id=sid, user_text=req.message, language=req.language, mode=req.mode)


@router.get("/tutor/session/{session_id}")
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    if current_user is not None:
        try:
            ensure_session_ownership(db, current_user, session_id=session_id)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Session access denied.")
    conv = db.query(Conversation).filter(Conversation.session_id == session_id).first()
    if not conv:
        return {"session_id": session_id, "messages": [], "progress": []}
    msgs = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.id.asc())
        .all()
    )
    prog = db.query(LearningProgress).filter(LearningProgress.session_id == session_id).all()
    return {
        "session_id": session_id,
        "language": conv.language,
        "mode": conv.mode,
        "selected_product_code": conv.selected_product_code,
        "selected_topic_slug": conv.selected_topic_slug,
        "preferred_style": conv.preferred_style,
        "messages": [
            {
                "role": m.role,
                "content": read_message_content(db, m),
                "intent": m.intent,
                "sources": m.sources_json or [],
                "tools_used": m.tools_used_json or [],
                "latency_ms": m.latency_ms,
            }
            for m in msgs
        ],
        "progress": [
            {
                "product_code": p.product_code,
                "topic_slug": p.topic_slug,
                "status": p.status,
                "mastery_score": p.mastery_score,
                "interactions_count": p.interactions_count,
                "quiz_attempts": p.quiz_attempts,
                "quiz_correct": p.quiz_correct,
            }
            for p in prog
        ],
    }


@router.post("/tutor/session/{session_id}/reset")
def reset_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    if current_user is not None:
        try:
            ensure_session_ownership(db, current_user, session_id=session_id)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Session access denied.")
    conv = db.query(Conversation).filter(Conversation.session_id == session_id).first()
    if conv:
        db.delete(conv)
        db.commit()
    return {"status": "reset", "session_id": session_id}


@router.get("/assessment/question")
def get_question(product: Optional[str] = None, topic: Optional[str] = None, db: Session = Depends(get_db)):
    return tools.get_training_question(db, product_code=product, topic_slug=topic)


@router.post("/assessment/evaluate")
def evaluate_answer(
    req: EvalRequest,
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    if current_user is not None:
        try:
            ensure_session_ownership(db, current_user, session_id=req.session_id)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Session access denied.")
    return tools.evaluate_training_answer(db, req.session_id, req.question_id, req.answer, language=req.language or "en-IN")


@router.get("/progress/{session_id}")
def get_progress(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    if current_user is not None:
        try:
            ensure_session_ownership(db, current_user, session_id=session_id)
        except PermissionError:
            raise HTTPException(status_code=403, detail="Session access denied.")
    rows = db.query(LearningProgress).filter(LearningProgress.session_id == session_id).all()
    return {
        "session_id": session_id,
        "progress": [
            {
                "product_code": p.product_code,
                "topic_slug": p.topic_slug,
                "status": p.status,
                "mastery_score": p.mastery_score,
                "interactions_count": p.interactions_count,
                "quiz_attempts": p.quiz_attempts,
                "quiz_correct": p.quiz_correct,
            }
            for p in rows
        ],
    }


MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB safety cap


@router.post("/documents/upload")
def upload_document(
    file: UploadFile = File(...),
    version: str = "uploaded",
    db: Session = Depends(get_db),
    current_user: Optional[AuthUser] = Depends(get_auth_user_if_enabled),
):
    # Fail-closed: ordinary authenticated tutor users cannot mutate the shared
    # knowledge base when AUTH_ENABLED=true. Use offline admin CLI ingestion instead.
    if settings.AUTH_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Document upload is restricted while AUTH_ENABLED=true. Use offline administrator ingestion.",
        )
    raw_name = Path(file.filename or "").name
    if not raw_name or ".." in raw_name or not raw_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only valid PDF files are supported.")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded PDF exceeds 50 MB size limit.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File content does not match valid PDF signature.")
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(ch for ch in raw_name if ch.isalnum() or ch in ("_", "-", "."))
    dest = (upload_dir / safe_name).resolve()
    if upload_dir.resolve() not in dest.parents:
        raise HTTPException(status_code=400, detail="Invalid upload destination path.")
    dest.write_bytes(data)
    result = ingest_pdf_document(db, dest, title=dest.stem, version=version)
    return result
