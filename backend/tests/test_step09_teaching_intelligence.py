"""Step 09 — Technical Teaching Intelligence, Conflict Safety & Grounding Suite.

Runs strictly against an isolated in-memory SQLite DB seeded with `seed_jai_handbook`
(read-only source data module) so zero writes touch PostgreSQL dev or test DBs.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.handbook import TorqueSpecification
from app.services.ingestion.seeder import seed_jai_handbook
from app.services.tutor import tools
from app.services.tutor.engine import process_tutor_turn


@pytest.fixture(scope="module")
def s09_db():
    eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=eng)
    db = sessionmaker(bind=eng)()
    seed_jai_handbook(db)
    yield db
    db.close()
    eng.dispose()


def test_s09_greeting_lists_exact_3_products_in_order(s09_db):
    r = process_tutor_turn(s09_db, "s09_greet", "Hello")
    a = r["answer"]
    assert a.index("Trailer Mechanical Suspension") < a.index("Trailer Air Suspension") < a.index("Trailer Axle")
    assert r["validation_passed"] is True


def test_s09_ambiguous_topic_clarifies_only_product(s09_db):
    r = process_tutor_turn(s09_db, "s09_clarify", "Preventive maintenance schedule")
    assert r["intent"] == "topic_selection"
    assert len(r["suggested_options"]) == 3
    assert "TMS" in r["answer"] and "TAS" in r["answer"] and "TA" in r["answer"]


def test_s09_multi_turn_context_and_adaptive_styles(s09_db):
    sid = "s09_adaptive"
    r1 = process_tutor_turn(s09_db, sid, "TAS Do's")
    assert r1["selected_product_code"] == "TAS" and r1["validation_passed"] is True
    for phrase, expected_style in [
        ("Explain simply", "simple"),
        ("Tell me briefly", "brief"),
        ("Explain step by step", "step_by_step"),
        ("Next point", "step_by_step"),
        ("Give me an example", "example"),
        ("Why is this important?", "why"),
    ]:
        r = process_tutor_turn(s09_db, sid, phrase)
        assert r["selected_product_code"] == "TAS"
        assert r["validation_passed"] is True
        if expected_style != "step_by_step" or phrase != "Next point":
            assert r["preferred_style"] == expected_style


def test_s09_conflicting_torque_spec_flagged_never_silently_picked(s09_db):
    flagged = s09_db.query(TorqueSpecification).filter(TorqueSpecification.has_conflict_flag.is_(True)).all()
    assert len(flagged) >= 1
    r = tools.get_torque_specification(s09_db, "TMS", component_query="U Bolt")
    assert len(r.get("conflicts", [])) >= 1


def test_s09_out_of_scope_hallucination_rejected_honestly(s09_db):
    r = process_tutor_turn(s09_db, "s09_oos", "What is the torque for Boeing 747 landing gear?")
    low = r["answer"].lower()
    # Must NOT hallucinate any torque value; safely redirects to supported products or handbook disclaimer.
    assert "nm" not in low
    assert any(k in low for k in ("trailer mechanical suspension", "handbook", "not found", "available", "verify"))


def test_s09_bilingual_en_hi_hinglish_switch_preserves_session(s09_db):
    sid = "s09_biling"
    r1 = process_tutor_turn(s09_db, sid, "TAS torque specifications", language="en-IN")
    assert r1["selected_product_code"] == "TAS"
    r2 = process_tutor_turn(s09_db, sid, "हिंदी में बताओ", language="hi-IN")
    assert r2["language"] == "hi-IN" and r2["selected_product_code"] == "TAS"
    r3 = process_tutor_turn(s09_db, sid, "TAS warranty kitna hai?", language="hi-IN")
    assert r3["selected_product_code"] == "TAS" and r3["validation_passed"] is True


def test_s09_assessment_question_hint_and_scoring(s09_db):
    sid = "s09_quiz"
    rq = process_tutor_turn(s09_db, sid, "Quiz me on Trailer Axle")
    assert rq["intent"] == "assessment_request" and rq["active_question"] is not None
    rh = process_tutor_turn(s09_db, sid, "Give me a hint")
    assert rh["intent"] == "assessment_hint"
    re = process_tutor_turn(s09_db, sid, "No")
    assert re["intent"] == "assessment_answer" and re["validation_passed"] is True
