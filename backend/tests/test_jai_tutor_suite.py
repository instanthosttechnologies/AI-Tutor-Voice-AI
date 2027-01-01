"""Public synthetic regression suite for AI Tutor Voice AI.

Runs completely on a fresh checkout WITHOUT any confidential or proprietary handbook data.
Uses clearly labeled synthetic fixtures to verify database schema, Hybrid RAG, controlled tools,
intent parsing, guided navigation, clarification, adaptive teaching, assessment, conflict gating,
REST endpoints, voice safety latches, and real-time WebSocket communication.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.handbook import (
    Document,
    KnowledgeChunk,
    MaintenanceInterval,
    MaintenanceSchedule,
    PartDescription,
    Product,
    ServiceCentre,
    TechnicalInstruction,
    Topic,
    TorqueSpecification,
    WarrantyCondition,
)
from app.models.tutor import AssessmentQuestion
from app.services.rag.embeddings import cosine_similarity, embedding_service
from app.services.rag.hybrid_rag import hybrid_search_chunks
from app.services.tutor import tools
from app.services.tutor.engine import process_tutor_turn
from app.services.tutor.intent import parse_turn
from app.services.tutor.validator import validate_technical_answer
from app.services.voice.factory import MockTutorVoiceDriver, get_voice_driver


def _seed_synthetic_fixture(db) -> None:
    doc = Document(
        title="Synthetic Demo Technical Manual",
        doc_code="DEMO-R1",
        version="synthetic-1.0",
        source_filename="synthetic_demo.pdf",
        total_pdf_pages=10,
        is_active=True,
    )
    db.add(doc)
    db.flush()

    prods = {}
    for code, name, hi, order in [
        ("TMS", "Trailer Mechanical Suspension", "मैकेनिकल सस्पेंशन (TMS)", 1),
        ("TAS", "Trailer Air Suspension", "एयर सस्पेंशन (TAS)", 2),
        ("TA", "Trailer Axle", "ट्रेलर एक्सल (TA)", 3),
    ]:
        p = Product(code=code, name=name, hindi_name=hi, variants=["Standard"], sequence_order=order, is_active=True)
        db.add(p)
        db.flush()
        prods[code] = p

    for code in ("TMS", "TAS", "TA"):
        for idx, (slug, tname) in enumerate([
            ("dos", "Do's"),
            ("donts", "Don'ts"),
            ("torque", "Tightening Torque"),
            ("preventive_maintenance", "Preventive Maintenance Schedule"),
            ("parts", "Parts Description"),
            ("warranty", "Warranty Details"),
        ], start=1):
            t = Topic(
                product_id=prods[code].id,
                slug=slug,
                name=tname,
                sequence_order=idx,
                printed_page_range=str(idx),
                physical_pdf_page_range=str(idx),
            )
            db.add(t)
            db.flush()
            if slug == "donts":
                for pnum in range(1, 7):
                    txt = (
                        "Do not allow sample brake lining to wear down to rivets."
                        if pnum == 5 and code == "TA"
                        else f"Synthetic precaution {pnum} for {code}."
                    )
                    db.add(
                        TechnicalInstruction(
                            document_id=doc.id,
                            product_id=prods[code].id,
                            topic_id=t.id,
                            instruction_type="dont",
                            category="Servicing" if pnum >= 5 else "Maintenance",
                            point_number=pnum,
                            title=f"Precaution {pnum}",
                            content=txt,
                            is_safety_critical=(pnum == 5),
                            printed_page="5",
                            physical_pdf_page=5,
                        )
                    )

    # Synthetic torque specs incl. deliberate conflict test fixture
    db.add(
        TorqueSpecification(
            document_id=doc.id,
            product_id=prods["TMS"].id,
            sr_no=1,
            location_component="Sample Fastener A (U Bolt Nut)",
            fastener_size="M24",
            torque_text="100 - 120 Nm",
            torque_min_nm=100,
            torque_max_nm=120,
            printed_page="2",
            physical_pdf_page=2,
            has_conflict_flag=True,
            conflict_note="Synthetic conflict: Chart states 100 - 120 Nm (p.2) vs schedule states 80 - 95 Nm (p.4).",
        )
    )
    db.add(
        TorqueSpecification(
            document_id=doc.id,
            product_id=prods["TA"].id,
            sr_no=1,
            location_component="Sample Wheel Nut",
            fastener_size="M22",
            torque_text="120 - 140 Nm",
            torque_min_nm=120,
            torque_max_nm=140,
            printed_page="3",
            physical_pdf_page=3,
        )
    )

    # Synthetic maintenance schedule (daily + first_run + recurring)
    sched = MaintenanceSchedule(
        document_id=doc.id,
        product_id=prods["TA"].id,
        schedule_type="preventive_schedule",
        title="Synthetic TA Preventive Schedule",
        printed_page="4",
        physical_pdf_page=4,
    )
    db.add(sched)
    db.flush()
    for sr, label, code_iv, kind, act in [
        (1, "Daily", "daily", "daily", "Check sample stud condition daily."),
        (2, "After first run of 500 kms", "first_500", "first_run", "Inspect fastener torque after initial run."),
        (3, "Every 5,000 kms", "every_5000", "recurring", "Perform recurring lubrication check."),
    ]:
        db.add(
            MaintenanceInterval(
                schedule_id=sched.id,
                product_id=prods["TA"].id,
                sr_no=sr,
                interval_label=label,
                interval_code=code_iv,
                interval_kind=kind,
                activity=act,
                printed_page="4",
                physical_pdf_page=4,
            )
        )

    db.add(
        PartDescription(
            document_id=doc.id,
            product_id=prods["TA"].id,
            variant="Standard",
            item_no=1,
            description="Sample Axle Beam",
            quantity=1,
            printed_page="6",
            physical_pdf_page=6,
        )
    )
    db.add(
        WarrantyCondition(
            document_id=doc.id,
            product_id=prods["TA"].id,
            group_name="Sample Group",
            item_name="Sample Beam",
            warranty_months=12,
            warranty_kms=100000,
            is_covered=True,
            condition_type="coverage",
            printed_page="7",
            physical_pdf_page=7,
        )
    )
    db.add(
        ServiceCentre(
            document_id=doc.id,
            region="South",
            city="ExampleCity",
            asc_name="Synthetic Service Partner",
            address="100 Demo Road, ExampleCity",
            contact_person="Demo Contact",
            phone="000-000-0000",
            email="demo@example.invalid",
            state_code="EX",
            printed_page="8",
            physical_pdf_page=8,
        )
    )

    for pcode, tslug, title, content, page in [
        ("TMS", "torque", "TMS Synthetic Torque", "Sample Fastener A U Bolt Nut M24 torque 100 - 120 Nm.", "2"),
        ("TA", "donts", "TA Synthetic Don'ts", "Do not allow sample brake lining to wear down to rivets.", "5"),
        ("TAS", "warranty", "TAS Synthetic Warranty", "Synthetic air spring warranty coverage example.", "7"),
        ("GENERAL", "service_centres", "Synthetic Service Centres", "ExampleCity Synthetic Service Partner.", "8"),
    ]:
        db.add(
            KnowledgeChunk(
                document_id=doc.id,
                document_version=doc.version,
                product_code=pcode,
                topic_slug=tslug,
                chunk_type="text",
                title=title,
                content=content,
                printed_page=page,
                physical_pdf_page=int(page),
                embedding_model=embedding_service.model_label,
                embedding=embedding_service.embed_text(f"{pcode} {tslug} {title} {content}"),
            )
        )

    db.add(
        AssessmentQuestion(
            product_code="TA",
            topic_slug="donts",
            difficulty="easy",
            question_text="Should sample brake linings be allowed to wear down to the rivets?",
            question_hindi="क्या ब्रेक लाइनिंग को रिवेट्स तक घिसने देना चाहिए?",
            question_type="yes_no",
            expected_answer="No",
            accepted_keywords=["no", "never", "nahi", "नहीं"],
            rejected_keywords=["yes", "haan", "हाँ"],
            explanation="Brake linings must not be allowed to wear down to the rivets.",
            explanation_hindi="ब्रेक लाइनिंग को रिवेट्स तक घिसने नहीं देना चाहिए।",
            printed_page="5",
            physical_pdf_page=5,
        )
    )
    db.commit()


@pytest.fixture(scope="module")
def test_db():
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    db = sessionmaker(bind=eng)()
    _seed_synthetic_fixture(db)
    yield db
    db.close()
    eng.dispose()


@pytest.fixture(scope="module")
def client(test_db):
    import app.api.v1.voice_ws as voice_ws_mod

    class _NoCloseSession:
        def __init__(self, session):
            self._s = session
        def __getattr__(self, name):
            return getattr(self._s, name)
        def close(self):
            pass

    def _override_db():
        yield test_db

    orig_session_local = voice_ws_mod.SessionLocal
    voice_ws_mod.SessionLocal = lambda: _NoCloseSession(test_db)
    app.dependency_overrides[get_db] = _override_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        voice_ws_mod.SessionLocal = orig_session_local
        app.dependency_overrides.clear()


def test_product_sequence_exact(test_db):
    prods = test_db.query(Product).order_by(Product.sequence_order.asc()).all()
    assert [p.code for p in prods] == ["TMS", "TAS", "TA"]


def test_conflict_flag_surfaced(test_db):
    res = tools.get_torque_specification(test_db, "TMS", component_query="U Bolt")
    assert len(res["conflicts"]) == 1
    assert "100 - 120 Nm" in res["conflicts"][0]
    assert "80 - 95 Nm" in res["conflicts"][0]


def test_first_run_vs_recurring_intervals(test_db):
    first = tools.get_maintenance_schedule(test_db, "TA", interval_code="first_500")
    rec = tools.get_maintenance_schedule(test_db, "TA", interval_code="every_5000")
    assert all(it["interval_kind"] == "first_run" for it in first["items"])
    assert all(it["interval_kind"] == "recurring" for it in rec["items"])


def test_service_centre_lookup(test_db):
    res = tools.search_service_centres(test_db, city_or_region="ExampleCity")
    assert res["count"] == 1
    assert res["items"][0]["asc_name"] == "Synthetic Service Partner"


def test_hybrid_rag_en_hi(test_db):
    hits = hybrid_search_chunks(test_db, query="brake lining wear down to rivets", top_k=2)
    assert hits[0]["product_code"] == "TA" and hits[0]["topic_slug"] == "donts"
    v_en = embedding_service.embed_text("trailer axle torque")
    v_hi = embedding_service.embed_text("ट्रेलर एक्सल टॉर्क")
    assert cosine_similarity(v_en, v_hi) > 0.35


@pytest.mark.parametrize("utterance,expected_intent", [
    ("Hello", "greeting"),
    ("Trailer Axle", "product_selection"),
    ("I want to know about maintenance", "topic_selection"),
    ("Tell me the Don'ts of Trailer Axle", "technical_question"),
    ("After the first 500 kilometres", "clarification_response"),
    ("Explain simply", "style_change"),
    ("Tell me everything briefly", "style_change"),
    ("Explain step by step", "style_change"),
    ("I didn't understand", "style_change"),
    ("Give me an example", "style_change"),
    ("Why is this important?", "style_change"),
    ("Next point", "next_point"),
    ("Explain point number three", "follow_up_point"),
    ("Ask me a question", "assessment_request"),
    ("Switch to Hindi", "language_switch"),
])
def test_intent_detection(utterance, expected_intent):
    assert parse_turn(utterance).intent == expected_intent


def test_guided_and_adaptive_flow(test_db):
    sid = "syn-flow-1"
    r1 = process_tutor_turn(test_db, sid, "Hello")
    assert "Trailer Axle" in r1["answer"]
    r2 = process_tutor_turn(test_db, sid, "Tell me the Don'ts of Trailer Axle")
    assert "6" in r2["answer"]
    r3 = process_tutor_turn(test_db, sid, "I didn't understand. Explain step by step.")
    assert "point 1 of 6" in r3["answer"].lower()
    r4 = process_tutor_turn(test_db, sid, "Next point")
    assert "point 2 of 6" in r4["answer"].lower()
    r5 = process_tutor_turn(test_db, sid, "Tell me everything briefly")
    assert "brief summary" in r5["answer"].lower()
    assert r5["answer"] != r2["answer"]


def test_clarification_and_product_switch(test_db):
    r1 = process_tutor_turn(test_db, "syn-clarify", "I want to know about maintenance")
    assert "which product" in r1["answer"].lower()
    process_tutor_turn(test_db, "syn-switch", "Tell me the Don'ts of Trailer Axle")
    r2 = process_tutor_turn(test_db, "syn-switch", "Trailer Air Suspension")
    assert r2["selected_product_code"] == "TAS" and r2["selected_topic_slug"] is None


def test_assessment_and_hindi_switch(test_db):
    sid = "syn-assess"
    rq = process_tutor_turn(test_db, sid, "Ask me a question about Trailer Axle Don'ts")
    assert rq["active_question"] is not None
    ra_bad = process_tutor_turn(test_db, sid, "Yes")
    assert "incorrect" in ra_bad["answer"].lower()
    rq2 = process_tutor_turn(test_db, sid, "Ask me a question about Trailer Axle Don'ts")
    assert rq2["active_question"] is not None
    ra_ok = process_tutor_turn(test_db, sid, "No, never")
    assert "correct" in ra_ok["answer"].lower()
    r_hi = process_tutor_turn(test_db, "syn-hi", "Switch to Hindi")
    assert r_hi["language"] == "hi-IN"


def test_validation_gate():
    assert validate_technical_answer("", sources=[], is_technical=True).passed is False
    assert validate_technical_answer("999 Nm", sources=[], is_technical=True).passed is False
    ok = validate_technical_answer(
        "Weld only on side faces.",
        sources=[{"label": "Sample", "printed_page": "1", "physical_pdf_page": 1}],
        is_technical=True,
    )
    assert ok.passed is True and ok.safety_note_added is True


def test_api_and_websocket(client):
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/products").status_code == 200
    assert client.get("/api/v1/torque/TMS").status_code == 200
    assert client.get("/api/v1/conflicts").status_code == 200
    assert isinstance(get_voice_driver(), MockTutorVoiceDriver)
    with client.websocket_connect("/api/v1/ws/voice/syn-ws-1") as ws:
        assert ws.receive_json()["event"] == "session_started"
        ws.send_json({"type": "text_input", "text": "Trailer Axle Don'ts", "language": "en-IN"})
        assert ws.receive_json()["event"] == "thinking"
        resp = ws.receive_json()
        assert resp["event"] == "assistant_response" and "rivet" in resp["answer"].lower()
        assert ws.receive_json()["event"] == "audio_output"
        ws.send_json({"type": "end_session"})
        assert ws.receive_json()["event"] == "session_ended"
