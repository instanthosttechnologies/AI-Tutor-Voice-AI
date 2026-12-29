"""Idempotent seeder that populates all structured handbook tables & section-aware vector chunks."""
from __future__ import annotations

from sqlalchemy.orm import Session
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
try:
    from app.services.ingestion import jai_handbook_data as data
except ImportError:
    data = None  # Proprietary dataset module is excluded from public source checkouts.
from app.services.rag.embeddings import embedding_service


def seed_jai_handbook(db: Session, force: bool = False) -> dict:
    if data is None:
        return {
            "status": "dataset_module_absent",
            "message": "Optional local dataset module (jai_handbook_data.py) is not present. Upload a PDF via /api/v1/documents/upload.",
            "products": db.query(Product).count(),
            "chunks": db.query(KnowledgeChunk).count(),
        }
    existing = db.query(Document).filter(Document.doc_code == data.DOCUMENT_META["doc_code"]).first()
    if existing and not force:
        return {
            "status": "already_seeded",
            "document_id": existing.id,
            "chunks": db.query(KnowledgeChunk).count(),
            "products": db.query(Product).count(),
        }

    if existing and force:
        db.delete(existing)
        db.flush()

    doc = Document(
        title=data.DOCUMENT_META["title"],
        doc_code=data.DOCUMENT_META["doc_code"],
        version=data.DOCUMENT_META["version"],
        source_filename=data.DOCUMENT_META["source_filename"],
        total_pdf_pages=data.DOCUMENT_META["total_pdf_pages"],
        is_active=True,
        ingestion_notes=data.DOCUMENT_META["ingestion_notes"],
    )
    db.add(doc)
    db.flush()

    # Products (strict approved sequence: TMS -> TAS -> TA)
    product_map: dict[str, Product] = {}
    for p in data.PRODUCTS:
        prod = db.query(Product).filter(Product.code == p["code"]).first()
        if not prod:
            prod = Product(
                code=p["code"],
                name=p["name"],
                hindi_name=p["hindi_name"],
                short_description=p["short_description"],
                variants=p["variants"],
                sequence_order=p["sequence_order"],
                is_active=True,
            )
            db.add(prod)
            db.flush()
        product_map[p["code"]] = prod

    # Topics
    topic_map: dict[tuple[str, str], Topic] = {}
    for t in data.TOPICS:
        prod = product_map[t["product"]]
        top = db.query(Topic).filter(Topic.product_id == prod.id, Topic.slug == t["slug"]).first()
        if not top:
            top = Topic(
                product_id=prod.id,
                slug=t["slug"],
                name=t["name"],
                hindi_name=t["hindi_name"],
                sequence_order=t["order"],
                printed_page_range=t["printed"],
                physical_pdf_page_range=t["pdf"],
                is_active=True,
            )
            db.add(top)
            db.flush()
        topic_map[(t["product"], t["slug"])] = top

    def add_chunk(
        product_code: str,
        topic_slug: str,
        chunk_type: str,
        title: str,
        content: str,
        printed_page: str,
        physical_pdf_page: int,
        component_name: str | None = None,
        numeric_values: str | None = None,
        metadata_json: dict | None = None,
    ) -> None:
        embed_input = f"{product_code} {topic_slug} {title} {component_name or ''} {numeric_values or ''} {content}"
        db.add(
            KnowledgeChunk(
                document_id=doc.id,
                document_version=doc.version,
                product_code=product_code,
                topic_slug=topic_slug,
                component_name=component_name,
                chunk_type=chunk_type,
                title=title,
                content=content,
                numeric_values=numeric_values,
                printed_page=printed_page,
                physical_pdf_page=physical_pdf_page,
                embedding_model=embedding_service.model_label,
                embedding=embedding_service.embed_text(embed_input),
                metadata_json=metadata_json,
            )
        )

    # Instructions (Do's, Don'ts, Greasing, Procedures)
    grouped_instr: dict[tuple[str, str], list[str]] = {}
    grouped_pages: dict[tuple[str, str], tuple[str, int]] = {}
    for row in data.INSTRUCTIONS:
        pcode, tslug, itype, cat, pnum, title, content, is_safety, pr_page, pdf_page = row
        prod = product_map[pcode]
        top = topic_map.get((pcode, tslug))
        db.add(
            TechnicalInstruction(
                document_id=doc.id,
                product_id=prod.id,
                topic_id=top.id if top else None,
                instruction_type=itype,
                category=cat,
                point_number=pnum,
                title=title,
                content=content,
                is_safety_critical=is_safety,
                printed_page=pr_page,
                physical_pdf_page=pdf_page,
            )
        )
        grouped_instr.setdefault((pcode, tslug), []).append(f"{pnum}. [{cat}] {content}")
        grouped_pages.setdefault((pcode, tslug), (pr_page, pdf_page))

    for (pcode, tslug), lines in grouped_instr.items():
        pr_page, pdf_page = grouped_pages[(pcode, tslug)]
        add_chunk(
            product_code=pcode,
            topic_slug=tslug,
            chunk_type="text",
            title=f"{pcode} — {tslug.replace('_', ' ').title()}",
            content="\n".join(lines),
            printed_page=pr_page,
            physical_pdf_page=pdf_page,
        )

    # Torque specs (kept whole per product table so specs never split!)
    torque_by_prod: dict[str, list[str]] = {}
    for row in data.TORQUE_SPECS:
        (
            pcode, sr_no, loc, fsize, ttext, tmin, tmax, tol, stage, variant, pnote, pr_page, pdf_page, conflict, cnote
        ) = row
        prod = product_map[pcode]
        db.add(
            TorqueSpecification(
                document_id=doc.id,
                product_id=prod.id,
                sr_no=sr_no,
                location_component=loc,
                fastener_size=fsize,
                torque_text=ttext,
                torque_min_nm=tmin,
                torque_max_nm=tmax,
                tolerance_text=tol,
                stage=stage,
                variant=variant,
                procedure_note=pnote,
                printed_page=pr_page,
                physical_pdf_page=pdf_page,
                has_conflict_flag=conflict,
                conflict_note=cnote,
            )
        )
        line = f"{sr_no}. {loc} ({fsize or 'N/A'}): {ttext}" + (f" [NOTE: {pnote}]" if pnote else "")
        torque_by_prod.setdefault(pcode, []).append(line)

    for pcode, lines in torque_by_prod.items():
        pr_p = "6" if pcode == "TMS" else ("18" if pcode == "TAS" else "26")
        add_chunk(
            product_code=pcode,
            topic_slug="torque",
            chunk_type="torque",
            title=f"{pcode} — Tightening Torque Specifications",
            content="\n".join(lines),
            numeric_values="; ".join(lines),
            printed_page=pr_p,
            physical_pdf_page=int(pr_p),
        )

    # Maintenance Schedules & Check Points
    for sched in data.MAINTENANCE_SCHEDULES:
        prod = product_map[sched["product"]]
        ms = MaintenanceSchedule(
            document_id=doc.id,
            product_id=prod.id,
            schedule_type=sched["schedule_type"],
            title=sched["title"],
            notes=sched["notes"],
            printed_page=sched["printed"],
            physical_pdf_page=sched["pdf"],
        )
        db.add(ms)
        db.flush()
        lines = []
        for iv in sched["intervals"]:
            sr_no, label, code, kind, km_v, t_v, activity, act_code, spec_v, cond, conflict, cnote = iv
            db.add(
                MaintenanceInterval(
                    schedule_id=ms.id,
                    product_id=prod.id,
                    sr_no=sr_no,
                    interval_label=label,
                    interval_code=code,
                    interval_kind=kind,
                    km_value=km_v,
                    time_value=t_v,
                    activity=activity,
                    action_code=act_code,
                    spec_value=spec_v,
                    conditions=cond,
                    printed_page=sched["printed"],
                    physical_pdf_page=sched["pdf"],
                    has_conflict_flag=conflict,
                    conflict_note=cnote,
                )
            )
            lines.append(f"[{label}] {sr_no}. {activity}" + (f" ({act_code})" if act_code else ""))
        add_chunk(
            product_code=sched["product"],
            topic_slug="preventive_maintenance" if sched["schedule_type"] == "preventive_schedule" else "maintenance_check_points",
            chunk_type="checklist",
            title=sched["title"],
            content="\n".join(lines),
            printed_page=sched["printed"],
            physical_pdf_page=sched["pdf"],
        )

    # Parts Descriptions
    parts_by_key: dict[tuple[str, str], list[str]] = {}
    parts_pages: dict[tuple[str, str], tuple[str, int]] = {}
    for row in data.PARTS:
        pcode, variant, item_no, desc, qty, exp_pr, exp_pdf, pr_p, pdf_p, review, rnote = row
        prod = product_map[pcode]
        db.add(
            PartDescription(
                document_id=doc.id,
                product_id=prod.id,
                variant=variant,
                item_no=item_no,
                description=desc,
                quantity=qty,
                exploded_view_printed_page=exp_pr,
                exploded_view_pdf_page=exp_pdf,
                printed_page=pr_p,
                physical_pdf_page=pdf_p,
                needs_review=review,
                review_note=rnote,
            )
        )
        parts_by_key.setdefault((pcode, variant), []).append(
            f"{item_no}. {desc}" + (f" (Qty: {qty})" if qty else "")
        )
        parts_pages.setdefault((pcode, variant), (pr_p, pdf_p))

    for (pcode, variant), lines in parts_by_key.items():
        pr_p, pdf_p = parts_pages[(pcode, variant)]
        add_chunk(
            product_code=pcode,
            topic_slug="parts",
            chunk_type="parts",
            title=f"{pcode} — {variant} Parts Description List",
            content="\n".join(lines),
            printed_page=pr_p,
            physical_pdf_page=pdf_p,
            metadata_json={"variant": variant},
        )

    # Warranties
    warr_by_prod: dict[str, list[str]] = {}
    warr_pages: dict[str, tuple[str, int]] = {}
    for row in data.WARRANTIES:
        pcode, grp, item, months, kms, covered, ctype, ctext, pr_p, pdf_p = row
        prod = product_map[pcode]
        db.add(
            WarrantyCondition(
                document_id=doc.id,
                product_id=prod.id,
                group_name=grp,
                item_name=item,
                warranty_months=months,
                warranty_kms=kms,
                is_covered=covered,
                condition_type=ctype,
                condition_text=ctext,
                printed_page=pr_p,
                physical_pdf_page=pdf_p,
            )
        )
        if covered:
            warr_by_prod.setdefault(pcode, []).append(f"- {item}: {months} months / {kms:,} km")
        else:
            warr_by_prod.setdefault(pcode, []).append(f"- NOT COVERED: {item}")
        warr_pages.setdefault(pcode, (pr_p, pdf_p))

    for pcode, lines in warr_by_prod.items():
        pr_p, pdf_p = warr_pages[pcode]
        terms_text = "\nTerms:\n" + "\n".join(f"* {t}" for t in data.COMMON_WARRANTY_TERMS)
        add_chunk(
            product_code=pcode,
            topic_slug="warranty",
            chunk_type="warranty",
            title=f"{pcode} — Warranty Details & Exclusions",
            content="\n".join(lines) + terms_text,
            printed_page=pr_p,
            physical_pdf_page=pdf_p,
        )

    # Service Centres
    sc_lines = []
    for row in data.SERVICE_CENTRES:
        region, city, name, addr, person, phone, email, st, pr_p, pdf_p = row
        db.add(
            ServiceCentre(
                document_id=doc.id,
                region=region,
                city=city,
                asc_name=name,
                address=addr,
                contact_person=person,
                phone=phone,
                email=email,
                state_code=st,
                printed_page=pr_p,
                physical_pdf_page=pdf_p,
            )
        )
        sc_lines.append(f"{city} ({region}): {name} — {addr} | Contact: {person}, {phone}")
    add_chunk(
        product_code="GENERAL",
        topic_slug="service_centres",
        chunk_type="service",
        title="JAI Authorised Service Centres (PAN India)",
        content="\n".join(sc_lines),
        printed_page="33 to 38",
        physical_pdf_page=34,
    )

    # Customer Care & General Metadata chunk
    support_line = f" Support Contact: {data.DOCUMENT_META['customer_care']}." if data.DOCUMENT_META.get("customer_care") else ""
    website_line = f" Website: {data.DOCUMENT_META['website']}." if data.DOCUMENT_META.get("website") else ""
    add_chunk(
        product_code="GENERAL",
        topic_slug="general",
        chunk_type="text",
        title="Technical Handbook Overview & Support",
        content=(
            f"{data.DOCUMENT_META['title']} ({data.DOCUMENT_META['doc_code']}). "
            f"Products: 1. Trailer Mechanical Suspension (TMS), 2. Trailer Air Suspension (TAS), 3. Trailer Axle (TA)."
            f"{support_line}{website_line}"
        ),
        printed_page="2",
        physical_pdf_page=2,
    )

    # Assessment Questions
    if db.query(AssessmentQuestion).count() == 0:
        for q in data.ASSESSMENT_QUESTIONS:
            (
                pcode, tslug, diff, qtext, qhi, qtype, ans, acc, rej, exp, exphi, pr_p, pdf_p
            ) = q
            db.add(
                AssessmentQuestion(
                    product_code=pcode,
                    topic_slug=tslug,
                    difficulty=diff,
                    question_text=qtext,
                    question_hindi=qhi,
                    question_type=qtype,
                    expected_answer=ans,
                    accepted_keywords=acc,
                    rejected_keywords=rej,
                    explanation=exp,
                    explanation_hindi=exphi,
                    printed_page=pr_p,
                    physical_pdf_page=pdf_p,
                )
            )

    db.commit()
    return {
        "status": "seeded",
        "document_id": doc.id,
        "products": db.query(Product).count(),
        "topics": db.query(Topic).count(),
        "instructions": db.query(TechnicalInstruction).count(),
        "torque_specs": db.query(TorqueSpecification).count(),
        "maintenance_intervals": db.query(MaintenanceInterval).count(),
        "parts": db.query(PartDescription).count(),
        "warranties": db.query(WarrantyCondition).count(),
        "service_centres": db.query(ServiceCentre).count(),
        "chunks": db.query(KnowledgeChunk).count(),
        "assessment_questions": db.query(AssessmentQuestion).count(),
    }
