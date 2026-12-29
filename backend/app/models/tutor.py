"""Conversation Memory, Training Session, Assessment & Learning Progress Models (Step 06, 14, 15)."""
from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    learner_name: Mapped[str] = mapped_column(String(120), nullable=True)
    language: Mapped[str] = mapped_column(String(20), nullable=False, default="en-IN")
    mode: Mapped[str] = mapped_column(String(40), nullable=False, default="guided")  # guided | quick_qa | assessment
    selected_product_code: Mapped[str] = mapped_column(String(20), nullable=True)
    selected_topic_slug: Mapped[str] = mapped_column(String(80), nullable=True)
    selected_subtopic_slug: Mapped[str] = mapped_column(String(80), nullable=True)
    selected_component: Mapped[str] = mapped_column(String(160), nullable=True)
    selected_interval_code: Mapped[str] = mapped_column(String(40), nullable=True)
    preferred_style: Mapped[str] = mapped_column(String(40), nullable=False, default="balanced")  # balanced | simple | brief | detailed | step_by_step
    current_point_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_explained_items: Mapped[list] = mapped_column(JSON, nullable=True)
    last_answer_text: Mapped[str] = mapped_column(Text, nullable=True)
    last_sources: Mapped[list] = mapped_column(JSON, nullable=True)
    pending_clarification: Mapped[dict] = mapped_column(JSON, nullable=True)
    active_question_id: Mapped[int] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    messages: Mapped[list["ConversationMessage"]] = relationship(back_populates="conversation", cascade="all, delete-orphan")


class ConversationMessage(Base, TimestampMixin):
    __tablename__ = "conversation_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str] = mapped_column(String(60), nullable=True)
    teaching_style: Mapped[str] = mapped_column(String(40), nullable=True)
    sources_json: Mapped[list] = mapped_column(JSON, nullable=True)
    tools_used_json: Mapped[list] = mapped_column(JSON, nullable=True)
    validation_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class TrainingSession(Base, TimestampMixin):
    __tablename__ = "training_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    product_code: Mapped[str] = mapped_column(String(20), nullable=False)
    topic_slug: Mapped[str] = mapped_column(String(80), nullable=True)
    mode: Mapped[str] = mapped_column(String(40), nullable=False, default="guided")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")  # active | completed
    points_covered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    questions_asked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    questions_correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AssessmentQuestion(Base, TimestampMixin):
    __tablename__ = "assessment_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    topic_slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    question_hindi: Mapped[str] = mapped_column(Text, nullable=True)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False, default="yes_no")  # yes_no | short_answer | numeric
    expected_answer: Mapped[str] = mapped_column(String(200), nullable=False)
    accepted_keywords: Mapped[list] = mapped_column(JSON, nullable=True)
    rejected_keywords: Mapped[list] = mapped_column(JSON, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    explanation_hindi: Mapped[str] = mapped_column(Text, nullable=True)
    printed_page: Mapped[str] = mapped_column(String(20), nullable=False)
    physical_pdf_page: Mapped[int] = mapped_column(Integer, nullable=False)


class AssessmentResponse(Base, TimestampMixin):
    __tablename__ = "assessment_responses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class LearningProgress(Base, TimestampMixin):
    __tablename__ = "learning_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    product_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    topic_slug: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="in_progress")  # in_progress | completed
    mastery_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    interactions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quiz_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quiz_correct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
