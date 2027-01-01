"""Offline Voice Lifecycle, Nova Tool Bridge & PDF Deduplication Tests (Tasks 2, 3, 4)."""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.handbook import Document, KnowledgeChunk
from app.services.ingestion.pdf_pipeline import ingest_pdf_document
from app.services.voice.base import AudioFormat
from app.services.voice.factory import MockTutorVoiceDriver, get_voice_driver
from app.services.voice.languages import list_languages, resolve_language
from app.services.voice.nova_sonic_driver import AmazonNovaSonicDriver
from app.services.voice.tools_spec import JAI_TUTOR_TOOL_SPECS
from app.services.voice.tutor_tool_bridge import execute_nova_tool_call


def test_mock_driver_full_lifecycle_async():
    async def _run():
        driver = MockTutorVoiceDriver(model_id=settings.BEDROCK_MODEL_ID)
        sid = "lc-mock-1"
        await driver.start_session(
            session_id=sid,
            prompt_preamble="You are a technical tutor.",
            tools=JAI_TUTOR_TOOL_SPECS,
            audio_format=AudioFormat.PCM_24KHZ_16BIT_MONO,
            language="en-IN",
        )
        await driver.send_audio_chunk(sid, b"\x00\x00" * 320)
        await driver.send_text_input(sid, "Hello")
        await driver.send_tool_result(sid, "tool-1", {"ok": True}, is_error=False)
        await driver.interrupt(sid)
        assert await driver.renew_stream(sid, "Updated preamble") is True
        pcm = driver.synthesize_tone_pcm(duration_ms=120, sample_rate=24000)
        assert len(pcm) == int(24000 * 0.12) * 2
        await driver.end_session(sid)
        # Double end_session must be safe / idempotent
        await driver.end_session(sid)

    asyncio.run(_run())


def test_nova_driver_class_contract_offline():
    assert settings.USE_MOCK_VOICE is True
    assert settings.LIVE_TEST_APPROVED is False
    assert settings.BEDROCK_MODEL_ID == "amazon.nova-2-sonic-v1:0"
    assert isinstance(get_voice_driver(), MockTutorVoiceDriver)
    assert hasattr(AmazonNovaSonicDriver, "start_session")
    assert hasattr(AmazonNovaSonicDriver, "send_audio_chunk")
    assert hasattr(AmazonNovaSonicDriver, "send_tool_result")
    assert hasattr(AmazonNovaSonicDriver, "interrupt")
    assert hasattr(AmazonNovaSonicDriver, "end_session")
    assert hasattr(AmazonNovaSonicDriver, "receive_events")
    # Releasing a non-existent session slot is safe and idempotent
    AmazonNovaSonicDriver.release_session("nonexistent-offline-slot")


def test_language_registry_en_hi_only():
    langs = list_languages()
    assert [l["locale"] for l in langs] == ["en-IN", "hi-IN"]
    assert resolve_language("hi").locale == "hi-IN"
    assert resolve_language("hinglish").locale == "hi-IN"
    assert resolve_language("unknown-xx").locale == "en-IN"


def test_websocket_lifecycle_ping_language_mode_interrupt():
    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/ws/voice/ws-lc-offline-1") as ws:
            start = ws.receive_json()
            assert start["event"] == "session_started"
            assert start["driver"] == "mock"

            ws.send_json({"type": "ping"})
            assert ws.receive_json()["event"] == "pong"

            ws.send_json({"type": "set_language", "language": "hi-IN"})
            lang_ev = ws.receive_json()
            assert lang_ev["event"] == "language_changed"
            assert lang_ev["language"] == "hi-IN"

            ws.send_json({"type": "set_mode", "mode": "assessment"})
            mode_ev = ws.receive_json()
            assert mode_ev["event"] == "mode_changed"
            assert mode_ev["mode"] == "assessment"

            # Empty text_input should be safely ignored (no duplicate/crash)
            ws.send_json({"type": "text_input", "text": "   "})

            ws.send_json({"type": "interrupt"})
            assert ws.receive_json()["event"] == "interrupted"

            ws.send_json({"type": "end_session"})
            assert ws.receive_json()["event"] == "session_ended"


def test_pdf_ingestion_checksum_deduplication_and_force():
    work_dir = Path(__file__).resolve().parents[1] / "data"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as td:
        pdf_path = Path(td) / "dedupe_sample.pdf"
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((72, 72), "TRAILER AXLE (TA)\nTightening Torque\nSample Nut: 120 Nm\n- 2 -")
        doc.save(str(pdf_path))
        doc.close()

        eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=eng)
        db = sessionmaker(bind=eng)()
        try:
            r1 = ingest_pdf_document(db, pdf_path, title="Dedupe Test", version="v1")
            assert r1["chunks_created"] == 1
            assert db.query(Document).count() == 1

            # Re-ingesting identical PDF safely skips duplicate
            r2 = ingest_pdf_document(db, pdf_path, title="Dedupe Test", version="v1")
            assert r2["status"] == "duplicate_skipped"
            assert r2["chunks_created"] == 0
            assert db.query(Document).count() == 1
            assert db.query(KnowledgeChunk).count() == 1

            # force=True replaces cleanly without leaving orphan chunks
            r3 = ingest_pdf_document(db, pdf_path, title="Dedupe Test", version="v2", force=True)
            assert r3["chunks_created"] == 1
            assert db.query(Document).count() == 1
            assert db.query(KnowledgeChunk).count() == 1
        finally:
            db.close()
            eng.dispose()


def test_tool_bridge_against_live_configured_db():
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        prods = execute_nova_tool_call(db, "get_available_products", {})
        assert prods["is_error"] is False
        assert len(prods["products"]) == 3
        bad = execute_nova_tool_call(db, "sql_exec", {"sql": "DROP TABLE products"})
        assert bad["is_error"] is True
    finally:
        db.close()


def test_pdf_pipeline_rejects_invalid_and_rolls_back_preserving_existing():
    work_dir = Path(__file__).resolve().parents[1] / "data"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as td:
        valid_pdf = Path(td) / "valid.pdf"
        doc = fitz.open()
        p = doc.new_page()
        p.insert_text((72, 72), "TRAILER AXLE (TA)\nTightening Torque\nSample Nut: 120 Nm\n- 2 -")
        doc.save(str(valid_pdf))
        doc.close()

        bad_pdf = Path(td) / "corrupt.pdf"
        bad_pdf.write_bytes(b"NOT_A_REAL_PDF")

        eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=eng)
        db = sessionmaker(bind=eng)()
        try:
            r1 = ingest_pdf_document(db, valid_pdf, title="Existing Valid", version="v1")
            assert r1["chunks_created"] == 1
            with pytest.raises(ValueError):
                ingest_pdf_document(db, bad_pdf, title="Bad Replacement", version="v2", force=True)
            assert db.query(Document).count() == 1
            assert db.query(KnowledgeChunk).count() == 1
            assert db.query(Document).first().title == "Existing Valid"
        finally:
            db.close()
            eng.dispose()
