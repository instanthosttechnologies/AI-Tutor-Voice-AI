"""Structured JAI Handbook Technical Knowledge Models (Step 06).

Every record preserves:
- physical_pdf_page (1-indexed page inside the PDF file)
- printed_page (printed page number shown on the handbook footer, e.g. 1..39)
- document_id & document_version for full source traceability & versioning
"""
from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.config import settings
from app.db.base import Base, TimestampMixin
from app.db.types import VectorType


class Document(Base, TimestampMixin):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_code: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="R1/Nov'26")
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    total_pdf_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    checksum: Mapped[str] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ingestion_notes: Mapped[str] = mapped_column(Text, nullable=True)


class Product(Base, TimestampMixin):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)  # TMS, TAS, TA
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    hindi_name: Mapped[str] = mapped_column(String(200), nullable=True)
    short_description: Mapped[str] = mapped_column(Text, nullable=True)
    variants: Mapped[dict] = mapped_column(JSON, nullable=True)  # e.g. ["Tandem", "Tridem"]
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    topics: Mapped[list["Topic"]] = relationship(back_populates="product")


class Topic(Base, TimestampMixin):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("product_id", "slug", name="uq_product_topic_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    hindi_name: Mapped[str] = mapped_column(String(200), nullable=True)
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    printed_page_range: Mapped[str] = mapped_column(String(40), nullable=True)
    physical_pdf_page_range: Mapped[str] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    product: Mapped["Product"] = relationship(back_populates="topics")
    subtopics: Mapped[list["Subtopic"]] = relationship(back_populates="topic")


class Subtopic(Base, TimestampMixin):
    __tablename__ = "subtopics"
    __table_args__ = (UniqueConstraint("topic_id", "slug", name="uq_topic_subtopic_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    topic: Mapped["Topic"] = relationship(back_populates="subtopics")


class Component(Base, TimestampMixin):
    __tablename__ = "components"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    variant: Mapped[str] = mapped_column(String(80), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    item_number: Mapped[str] = mapped_column(String(20), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=True)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=True)


class TechnicalInstruction(Base, TimestampMixin):
    __tablename__ = "technical_instructions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True)
    subtopic_id: Mapped[int] = mapped_column(ForeignKey("subtopics.id", ondelete="SET NULL"), nullable=True)
    instruction_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)  # do, dont, greasing, procedure, note, safety
    category: Mapped[str] = mapped_column(String(60), nullable=True)  # Safety, Installation, Maintenance, Servicing
    point_number: Mapped[int] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    hindi_summary: Mapped[str] = mapped_column(Text, nullable=True)
    is_safety_critical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    variant: Mapped[str] = mapped_column(String(80), nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_note: Mapped[str] = mapped_column(Text, nullable=True)


class MaintenanceSchedule(Base, TimestampMixin):
    __tablename__ = "maintenance_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    schedule_type: Mapped[str] = mapped_column(String(60), nullable=False)  # preventive_schedule | maintenance_check_points
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)

    intervals: Mapped[list["MaintenanceInterval"]] = relationship(back_populates="schedule", cascade="all, delete-orphan")


class MaintenanceInterval(Base, TimestampMixin):
    __tablename__ = "maintenance_intervals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("maintenance_schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    sr_no: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_label: Mapped[str] = mapped_column(String(80), nullable=False, index=True)  # e.g. "After first run of 500 kms"
    interval_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True)   # daily, first_500, first_5000, every_5000, ...
    interval_kind: Mapped[str] = mapped_column(String(20), nullable=False)               # daily | first_run | recurring
    km_value: Mapped[int] = mapped_column(Integer, nullable=True)
    time_value: Mapped[str] = mapped_column(String(40), nullable=True)
    activity: Mapped[str] = mapped_column(Text, nullable=False)
    action_code: Mapped[str] = mapped_column(String(20), nullable=True)  # I, A, G, R, I/A, I/G, I/R
    spec_value: Mapped[str] = mapped_column(String(100), nullable=True)  # e.g. "100 - 120 Nm"
    conditions: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)
    has_conflict_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    conflict_note: Mapped[str] = mapped_column(Text, nullable=True)

    schedule: Mapped["MaintenanceSchedule"] = relationship(back_populates="intervals")


class TorqueSpecification(Base, TimestampMixin):
    __tablename__ = "torque_specifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    sr_no: Mapped[int] = mapped_column(Integer, nullable=True)
    location_component: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    fastener_size: Mapped[str] = mapped_column(String(80), nullable=True)
    torque_text: Mapped[str] = mapped_column(String(100), nullable=False)  # Exact original text
    torque_min_nm: Mapped[float] = mapped_column(Float, nullable=True)
    torque_max_nm: Mapped[float] = mapped_column(Float, nullable=True)
    tolerance_text: Mapped[str] = mapped_column(String(40), nullable=True)
    stage: Mapped[str] = mapped_column(String(40), nullable=True)  # Initial | Final | Inspection
    variant: Mapped[str] = mapped_column(String(80), nullable=True)
    procedure_note: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)
    has_conflict_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    conflict_note: Mapped[str] = mapped_column(Text, nullable=True)


class PartDescription(Base, TimestampMixin):
    __tablename__ = "parts_descriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    variant: Mapped[str] = mapped_column(String(80), nullable=False, index=True)  # Tandem, Tridem, Lift Module, ABS Axle
    item_no: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=True)
    exploded_view_printed_page: Mapped[str] = mapped_column(String(20), nullable=True)
    exploded_view_pdf_page: Mapped[int] = mapped_column(Integer, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    review_note: Mapped[str] = mapped_column(Text, nullable=True)


class WarrantyCondition(Base, TimestampMixin):
    __tablename__ = "warranty_conditions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    group_name: Mapped[str] = mapped_column(String(100), nullable=True)  # e.g. "Axle & Axle End fittings", "Brakes"
    item_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    warranty_months: Mapped[int] = mapped_column(Integer, nullable=True)
    warranty_kms: Mapped[int] = mapped_column(Integer, nullable=True)
    is_covered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    condition_type: Mapped[str] = mapped_column(String(40), nullable=False, default="coverage")  # coverage | exclusion | term
    condition_text: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)


class ServiceCentre(Base, TimestampMixin):
    __tablename__ = "service_centres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    region: Mapped[str] = mapped_column(String(40), nullable=True, index=True)  # North, East, West, South, Central
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    asc_name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    contact_person: Mapped[str] = mapped_column(String(160), nullable=True)
    phone: Mapped[str] = mapped_column(String(100), nullable=True)
    email: Mapped[str] = mapped_column(String(160), nullable=True)
    state_code: Mapped[str] = mapped_column(String(20), nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)


class KnowledgeChunk(Base, TimestampMixin):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("ix_chunks_product_topic", "product_code", "topic_slug"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    document_version: Mapped[str] = mapped_column(String(64), nullable=False)
    product_code: Mapped[str] = mapped_column(String(20), nullable=True, index=True)  # TMS, TAS, TA, GENERAL
    topic_slug: Mapped[str] = mapped_column(String(80), nullable=True, index=True)
    subtopic_slug: Mapped[str] = mapped_column(String(80), nullable=True)
    component_name: Mapped[str] = mapped_column(String(160), nullable=True)
    chunk_type: Mapped[str] = mapped_column(String(40), nullable=False, default="text")  # text | table | checklist | torque | warranty | parts | service
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    numeric_values: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(120), nullable=False, default="local_hybrid_384")
    embedding: Mapped[list] = mapped_column(VectorType(settings.EMBEDDING_DIM), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=True)
