"""Additional integration verification tests for Step 1 (PDF ingestion) & Step 5 (Real Nova Sonic reuse)."""
from __future__ import annotations

import tempfile
from pathlib import Path
import fitz
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.models.handbook import Document, KnowledgeChunk
from app.services.ingestion.pdf_pipeline import ingest_pdf_document
from app.services.voice.factory import get_voice_driver
from app.services.voice.nova_sonic_driver import AmazonNovaSonicDriver
from app.services.voice.tools_spec import JAI_TUTOR_TOOL_SPECS


def test_real_pdf_ingestion_pipeline_end_to_end():
    work_dir = Path(__file__).resolve().parents[1] / "data"
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work_dir) as td:
        pdf_path = Path(td) / "sample_jai_tech_doc.pdf"
        doc = fitz.open()
        page1 = doc.new_page()
        page1.insert_text(
            (72, 72),
            "TRAILER AXLE (TA)\nTightening Torque\nSample Wheel Nut (M22): 120 - 140 Nm\n- 26 -",
        )
        page2 = doc.new_page()
        page2.insert_text(
            (72, 72),
            "TRAILER AIR SUSPENSION (TAS)\nDo's\nMaintain Ride height 450 mm\n- 15 -",
        )
        doc.save(str(pdf_path))
        doc.close()

        eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(bind=eng)
        db = sessionmaker(bind=eng)()
        try:
            res = ingest_pdf_document(db, pdf_path, title="Sample Tech PDF", version="test-v1")
            assert res["total_pdf_pages"] == 2
            assert res["chunks_created"] == 2
            chunks = db.query(KnowledgeChunk).all()
            assert len(chunks) == 2
            assert chunks[0].product_code == "TA"
            assert chunks[0].printed_page == "26"
            assert "140 Nm" in (chunks[0].numeric_values or "")
            assert chunks[1].product_code == "TAS"
            assert chunks[1].printed_page == "15"
            assert db.query(Document).filter(Document.version == "test-v1").count() == 1
        finally:
            db.close()
            eng.dispose()


def test_nova_sonic_safety_latch_blocks_unapproved_live(monkeypatch):
    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", False)
    with pytest.raises(PermissionError):
        get_voice_driver()


def test_nova_sonic_real_driver_selected_when_approved(monkeypatch):
    monkeypatch.setattr(settings, "USE_MOCK_VOICE", False)
    monkeypatch.setattr(settings, "LIVE_TEST_APPROVED", True)
    # Without an authorized persistent acceptance run, factory MUST still block live driver!
    with pytest.raises(PermissionError):
        get_voice_driver()
    # With explicit authorized run bypass check mocked in test, returns real AmazonNovaSonicDriver
    from app.services.voice import persistent_safeguards as ps
    monkeypatch.setattr(ps, "is_effective_mock_mode", lambda _db, run_id=None: False)
    driver = get_voice_driver()
    assert isinstance(driver, AmazonNovaSonicDriver)
    assert driver.provider_name == "amazon_nova_sonic"
    assert driver.model_id == "amazon.nova-2-sonic-v1:0"


def test_nova_sonic_tool_specs_complete():
    names = [t["toolSpec"]["name"] for t in JAI_TUTOR_TOOL_SPECS]
    assert len(names) == 12
    assert "get_torque_specification" in names
    assert "get_maintenance_schedule" in names
    assert "search_technical_knowledge" in names
    assert "evaluate_training_answer" in names
