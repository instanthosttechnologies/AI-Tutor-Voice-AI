"""11 Controlled, Validated Backend Knowledge Tools for the AI Tutor (Step 09).

Never allows unrestricted model-generated SQL.
Every tool validates inputs, reads from the active database, and returns structured evidence + source pages.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.handbook import (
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
from app.models.tutor import AssessmentQuestion, AssessmentResponse, LearningProgress
try:
    from app.services.ingestion.jai_handbook_data import COMMON_WARRANTY_TERMS
except ImportError:
    COMMON_WARRANTY_TERMS = []  # Populated when an authorized local dataset module is present.
from app.services.rag.hybrid_rag import hybrid_search_chunks

VALID_PRODUCTS = {"TMS", "TAS", "TA"}


def _norm_product(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    c = str(code).strip().upper()
    aliases = {
        "TRAILER MECHANICAL SUSPENSION": "TMS",
        "MECHANICAL SUSPENSION": "TMS",
        "MECHANICAL": "TMS",
        "TMS": "TMS",
        "TRAILER AIR SUSPENSION": "TAS",
        "AIR SUSPENSION": "TAS",
        "TAS": "TAS",
        "TRAILER AXLE": "TA",
        "AXLE": "TA",
        "TA": "TA",
    }
    return aliases.get(c, c if c in VALID_PRODUCTS else None)


def get_available_products(db: Session) -> Dict[str, Any]:
    rows = db.query(Product).filter(Product.is_active.is_(True)).order_by(Product.sequence_order.asc()).all()
    return {
        "products": [
            {
                "code": p.code,
                "name": p.name,
                "hindi_name": p.hindi_name,
                "short_description": p.short_description,
                "variants": p.variants or [],
                "sequence_order": p.sequence_order,
            }
            for p in rows
        ],
        "sources": [{"label": "Handbook Cover & Contents", "printed_page": "1", "physical_pdf_page": 3}],
    }


def get_product_topics(db: Session, product_code: str) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": f"Unknown product code: {product_code}", "topics": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": f"Product not found: {pc}", "topics": [], "sources": []}
    topics = (
        db.query(Topic)
        .filter(Topic.product_id == prod.id, Topic.is_active.is_(True))
        .order_by(Topic.sequence_order.asc())
        .all()
    )
    return {
        "product": {"code": prod.code, "name": prod.name, "hindi_name": prod.hindi_name},
        "topics": [
            {
                "slug": t.slug,
                "name": t.name,
                "hindi_name": t.hindi_name,
                "printed_page_range": t.printed_page_range,
                "physical_pdf_page_range": t.physical_pdf_page_range,
            }
            for t in topics
        ],
        "sources": [{"label": f"{prod.code} Contents", "printed_page": "1", "physical_pdf_page": 3}],
    }


def get_topic_details(db: Session, product_code: str, topic_slug: str, category: Optional[str] = None) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": "Invalid product code", "items": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": "Product not found", "items": [], "sources": []}

    if topic_slug == "torque":
        return get_torque_specification(db, pc)
    if topic_slug in ("preventive_maintenance", "maintenance_check_points"):
        return get_maintenance_schedule(db, pc, schedule_type="preventive_schedule" if topic_slug == "preventive_maintenance" else "maintenance_check_points")
    if topic_slug == "warranty":
        return get_warranty_details(db, pc)
    if topic_slug == "parts":
        return get_part_information(db, pc)

    topic = db.query(Topic).filter(Topic.product_id == prod.id, Topic.slug == topic_slug).first()
    q = db.query(TechnicalInstruction).filter(TechnicalInstruction.product_id == prod.id)
    if topic:
        q = q.filter(TechnicalInstruction.topic_id == topic.id)
    if category:
        q = q.filter(TechnicalInstruction.category.ilike(f"%{category}%"))
    rows = q.order_by(TechnicalInstruction.point_number.asc()).all()

    sources = []
    seen_p = set()
    items = []
    for r in rows:
        items.append(
            {
                "point_number": r.point_number,
                "category": r.category,
                "instruction_type": r.instruction_type,
                "title": r.title,
                "content": r.content,
                "is_safety_critical": r.is_safety_critical,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
            }
        )
        pk = (r.printed_page, r.physical_pdf_page)
        if pk not in seen_p:
            seen_p.add(pk)
            sources.append(
                {
                    "label": f"{pc} {topic.name if topic else topic_slug}",
                    "printed_page": r.printed_page,
                    "physical_pdf_page": r.physical_pdf_page,
                }
            )
    return {
        "product_code": pc,
        "topic_slug": topic_slug,
        "topic_name": topic.name if topic else topic_slug,
        "count": len(items),
        "items": items,
        "sources": sources,
    }


def get_maintenance_schedule(
    db: Session,
    product_code: str,
    interval_code: Optional[str] = None,
    schedule_type: Optional[str] = None,
) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": "Invalid product code", "intervals": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": "Product not found", "intervals": [], "sources": []}

    sched_q = db.query(MaintenanceSchedule).filter(MaintenanceSchedule.product_id == prod.id)
    if schedule_type:
        sched_q = sched_q.filter(MaintenanceSchedule.schedule_type == schedule_type)
    schedules = sched_q.all()
    if not schedules:
        return {"product_code": pc, "intervals": [], "available_intervals": [], "sources": []}

    sched_ids = [s.id for s in schedules]
    all_rows = (
        db.query(MaintenanceInterval)
        .filter(MaintenanceInterval.schedule_id.in_(sched_ids))
        .order_by(MaintenanceInterval.sr_no.asc())
        .all()
    )

    avail_map: dict[str, dict[str, Any]] = {}
    for r in all_rows:
        if r.interval_code not in avail_map:
            avail_map[r.interval_code] = {
                "code": r.interval_code,
                "label": r.interval_label,
                "kind": r.interval_kind,
            }

    filtered = [r for r in all_rows if (not interval_code or r.interval_code == interval_code)]
    sources = [
        {"label": s.title, "printed_page": s.printed_page, "physical_pdf_page": s.physical_pdf_page}
        for s in schedules
    ]
    conflicts = [r.conflict_note for r in filtered if r.has_conflict_flag and r.conflict_note]
    return {
        "product_code": pc,
        "interval_code": interval_code,
        "available_intervals": list(avail_map.values()),
        "count": len(filtered),
        "items": [
            {
                "sr_no": r.sr_no,
                "interval_label": r.interval_label,
                "interval_code": r.interval_code,
                "interval_kind": r.interval_kind,
                "activity": r.activity,
                "action_code": r.action_code,
                "spec_value": r.spec_value,
                "conditions": r.conditions,
                "has_conflict_flag": r.has_conflict_flag,
                "conflict_note": r.conflict_note,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
            }
            for r in filtered
        ],
        "conflicts": conflicts,
        "sources": sources,
    }


def get_torque_specification(
    db: Session,
    product_code: str,
    component_query: Optional[str] = None,
) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": "Invalid product code", "items": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": "Product not found", "items": [], "sources": []}

    rows = (
        db.query(TorqueSpecification)
        .filter(TorqueSpecification.product_id == prod.id)
        .order_by(TorqueSpecification.sr_no.asc(), TorqueSpecification.id.asc())
        .all()
    )
    if component_query:
        ql = component_query.lower().replace("-", " ")
        matched = [
            r for r in rows
            if any(tok in r.location_component.lower().replace("-", " ") or tok in (r.fastener_size or "").lower()
                   for tok in ql.split() if len(tok) >= 2)
        ]
        if matched:
            rows = matched

    conflicts = [r.conflict_note for r in rows if r.has_conflict_flag and r.conflict_note]
    sources = []
    if rows:
        sources.append(
            {
                "label": f"{pc} Tightening Torque Chart",
                "printed_page": rows[0].printed_page,
                "physical_pdf_page": rows[0].physical_pdf_page,
            }
        )
    if conflicts and pc == "TMS":
        sources.append(
            {
                "label": "TMS Preventive Maintenance Schedule (U-bolt conflict)",
                "printed_page": "9",
                "physical_pdf_page": 11,
            }
        )
    return {
        "product_code": pc,
        "count": len(rows),
        "items": [
            {
                "sr_no": r.sr_no,
                "location_component": r.location_component,
                "fastener_size": r.fastener_size,
                "torque_text": r.torque_text,
                "torque_min_nm": r.torque_min_nm,
                "torque_max_nm": r.torque_max_nm,
                "tolerance_text": r.tolerance_text,
                "stage": r.stage,
                "variant": r.variant,
                "procedure_note": r.procedure_note,
                "has_conflict_flag": r.has_conflict_flag,
                "conflict_note": r.conflict_note,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
            }
            for r in rows
        ],
        "conflicts": conflicts,
        "sources": sources,
    }


def get_part_information(
    db: Session,
    product_code: str,
    part_query: Optional[str] = None,
    variant: Optional[str] = None,
) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": "Invalid product code", "items": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": "Product not found", "items": [], "sources": []}

    q = db.query(PartDescription).filter(PartDescription.product_id == prod.id)
    if variant:
        q = q.filter(PartDescription.variant.ilike(f"%{variant}%"))
    rows = q.order_by(PartDescription.variant.asc(), PartDescription.item_no.asc()).all()
    if part_query:
        ql = part_query.lower()
        matched = [r for r in rows if ql in r.description.lower() or ql == str(r.item_no)]
        if matched:
            rows = matched

    sources = []
    seen = set()
    for r in rows:
        key = (r.variant, r.printed_page)
        if key not in seen:
            seen.add(key)
            sources.append(
                {
                    "label": f"{pc} {r.variant} Parts List",
                    "printed_page": r.printed_page,
                    "physical_pdf_page": r.physical_pdf_page,
                }
            )
            if r.exploded_view_printed_page:
                sources.append(
                    {
                        "label": f"{pc} {r.variant} Exploded View",
                        "printed_page": r.exploded_view_printed_page,
                        "physical_pdf_page": r.exploded_view_pdf_page,
                    }
                )
    return {
        "product_code": pc,
        "count": len(rows),
        "items": [
            {
                "variant": r.variant,
                "item_no": r.item_no,
                "description": r.description,
                "quantity": r.quantity,
                "exploded_view_printed_page": r.exploded_view_printed_page,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
                "needs_review": r.needs_review,
                "review_note": r.review_note,
            }
            for r in rows
        ],
        "sources": sources,
    }


def get_warranty_details(db: Session, product_code: str, item_query: Optional[str] = None) -> Dict[str, Any]:
    pc = _norm_product(product_code)
    if not pc:
        return {"error": "Invalid product code", "coverage": [], "exclusions": [], "sources": []}
    prod = db.query(Product).filter(Product.code == pc).first()
    if not prod:
        return {"error": "Product not found", "coverage": [], "exclusions": [], "sources": []}

    rows = db.query(WarrantyCondition).filter(WarrantyCondition.product_id == prod.id).all()
    if item_query:
        ql = item_query.lower()
        narrowed = [r for r in rows if ql in r.item_name.lower() or ql in (r.group_name or "").lower()]
        if narrowed:
            rows = narrowed

    coverage = [
        {
            "group": r.group_name,
            "item": r.item_name,
            "months": r.warranty_months,
            "kms": r.warranty_kms,
            "printed_page": r.printed_page,
            "physical_pdf_page": r.physical_pdf_page,
        }
        for r in rows if r.is_covered
    ]
    exclusions = [r.item_name for r in rows if not r.is_covered]
    sources = []
    if rows:
        sources.append(
            {
                "label": f"{pc} Warranty Details",
                "printed_page": rows[0].printed_page,
                "physical_pdf_page": rows[0].physical_pdf_page,
            }
        )
    return {
        "product_code": pc,
        "coverage": coverage,
        "exclusions": exclusions,
        "terms": COMMON_WARRANTY_TERMS,
        "sources": sources,
    }


def search_service_centres(db: Session, city_or_region: Optional[str] = None) -> Dict[str, Any]:
    q = db.query(ServiceCentre)
    if city_or_region:
        term = f"%{city_or_region.strip()}%"
        q = q.filter(
            (ServiceCentre.city.ilike(term))
            | (ServiceCentre.region.ilike(term))
            | (ServiceCentre.state_code.ilike(term))
            | (ServiceCentre.asc_name.ilike(term))
        )
    rows = q.order_by(ServiceCentre.city.asc()).all()
    return {
        "count": len(rows),
        "items": [
            {
                "region": r.region,
                "city": r.city,
                "asc_name": r.asc_name,
                "address": r.address,
                "contact_person": r.contact_person,
                "phone": r.phone,
                "email": r.email,
                "printed_page": r.printed_page,
                "physical_pdf_page": r.physical_pdf_page,
            }
            for r in rows
        ],
        "sources": [{"label": "JAI Authorised Service Centres", "printed_page": "33 to 38", "physical_pdf_page": 34}],
    }


def search_technical_knowledge(
    db: Session,
    query: str,
    product_code: Optional[str] = None,
    topic_slug: Optional[str] = None,
    top_k: int = 4,
) -> Dict[str, Any]:
    pc = _norm_product(product_code) if product_code else None
    hits = hybrid_search_chunks(db, query=query, product_code=pc, topic_slug=topic_slug, top_k=top_k)
    sources = [
        {
            "label": h["title"],
            "printed_page": h["printed_page"],
            "physical_pdf_page": h["physical_pdf_page"],
        }
        for h in hits
    ]
    return {"query": query, "results": hits, "sources": sources}


def get_related_source_information(db: Session, printed_page: str) -> Dict[str, Any]:
    from app.models.handbook import KnowledgeChunk
    rows = db.query(KnowledgeChunk).filter(KnowledgeChunk.printed_page == str(printed_page)).all()
    return {
        "printed_page": printed_page,
        "chunks": [
            {
                "title": r.title,
                "product_code": r.product_code,
                "topic_slug": r.topic_slug,
                "physical_pdf_page": r.physical_pdf_page,
                "content": r.content,
            }
            for r in rows
        ],
    }


def get_training_question(
    db: Session,
    product_code: Optional[str] = None,
    topic_slug: Optional[str] = None,
    exclude_ids: Optional[List[int]] = None,
) -> Dict[str, Any]:
    q = db.query(AssessmentQuestion)
    if product_code:
        pc = _norm_product(product_code)
        if pc:
            q = q.filter(AssessmentQuestion.product_code == pc)
    if topic_slug:
        q = q.filter(AssessmentQuestion.topic_slug == topic_slug)
    if exclude_ids:
        q = q.filter(~AssessmentQuestion.id.in_(exclude_ids))
    question = q.first()
    if not question and topic_slug:
        q2 = db.query(AssessmentQuestion)
        if product_code:
            pc = _norm_product(product_code)
            if pc:
                q2 = q2.filter(AssessmentQuestion.product_code == pc)
        question = q2.first()
    if not question:
        question = db.query(AssessmentQuestion).first()
    if not question:
        return {"error": "No training questions available."}
    return {
        "id": question.id,
        "product_code": question.product_code,
        "topic_slug": question.topic_slug,
        "difficulty": question.difficulty,
        "question_text": question.question_text,
        "question_hindi": question.question_hindi,
        "question_type": question.question_type,
        "printed_page": question.printed_page,
        "physical_pdf_page": question.physical_pdf_page,
    }


def evaluate_training_answer(
    db: Session,
    session_id: str,
    question_id: int,
    user_answer: str,
    language: str = "en-IN",
) -> Dict[str, Any]:
    q = db.query(AssessmentQuestion).filter(AssessmentQuestion.id == question_id).first()
    if not q:
        return {"error": "Question not found."}
    ans_low = (user_answer or "").strip().lower()
    accepted = [k.lower() for k in (q.accepted_keywords or [])]
    rejected = [k.lower() for k in (q.rejected_keywords or [])]

    is_correct = False
    if q.question_type == "yes_no":
        if any(r in ans_low for r in rejected) and not any(a in ans_low for a in accepted):
            is_correct = False
        elif any(a in ans_low for a in accepted):
            is_correct = True
    else:
        hits = sum(1 for a in accepted if a in ans_low)
        is_correct = hits >= (1 if len(accepted) <= 2 else 2)

    is_hi = language.lower().startswith("hi")
    if is_correct:
        feedback = (
            f"बिल्कुल सही! {q.explanation_hindi or q.explanation}"
            if is_hi else
            f"That is correct! {q.explanation}"
        )
    else:
        feedback = (
            f"यह सही नहीं है। सही उत्तर: {q.expected_answer}. {q.explanation_hindi or q.explanation}"
            if is_hi else
            f"That is incorrect. Expected answer: {q.expected_answer}. {q.explanation}"
        )

    db.add(
        AssessmentResponse(
            session_id=session_id,
            question_id=q.id,
            user_answer=user_answer,
            is_correct=is_correct,
            feedback=feedback,
            score=1.0 if is_correct else 0.0,
        )
    )
    prog = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.session_id == session_id,
            LearningProgress.product_code == q.product_code,
            LearningProgress.topic_slug == q.topic_slug,
        )
        .first()
    )
    if not prog:
        prog = LearningProgress(
            session_id=session_id,
            product_code=q.product_code,
            topic_slug=q.topic_slug,
            status="in_progress",
            mastery_score=0.0,
            interactions_count=0,
            quiz_attempts=0,
            quiz_correct=0,
        )
        db.add(prog)
    prog.quiz_attempts += 1
    if is_correct:
        prog.quiz_correct += 1
    prog.mastery_score = round((prog.quiz_correct / max(1, prog.quiz_attempts)) * 100.0, 1)
    if prog.quiz_correct >= 1:
        prog.status = "completed"
    db.commit()

    return {
        "question_id": q.id,
        "is_correct": is_correct,
        "expected_answer": q.expected_answer,
        "feedback": feedback,
        "sources": [
            {
                "label": f"{q.product_code} {q.topic_slug.replace('_', ' ').title()}",
                "printed_page": q.printed_page,
                "physical_pdf_page": q.physical_pdf_page,
            }
        ],
    }


TOOL_REGISTRY = {
    "get_available_products": get_available_products,
    "get_product_topics": get_product_topics,
    "get_topic_details": get_topic_details,
    "get_maintenance_schedule": get_maintenance_schedule,
    "get_torque_specification": get_torque_specification,
    "get_part_information": get_part_information,
    "get_warranty_details": get_warranty_details,
    "search_service_centres": search_service_centres,
    "search_technical_knowledge": search_technical_knowledge,
    "get_related_source_information": get_related_source_information,
    "get_training_question": get_training_question,
    "evaluate_training_answer": evaluate_training_answer,
}
