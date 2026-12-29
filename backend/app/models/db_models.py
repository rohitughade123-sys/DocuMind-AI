from __future__ import annotations

import datetime as dt
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False, default="Default Workspace")
    description = Column(Text, default="")
    session_token_hash = Column(String(64), nullable=True, unique=True, index=True)
    is_anonymous = Column(Boolean, default=False, index=True)
    ai_calls_used = Column(Integer, default=0)
    last_active_at = Column(DateTime(timezone=True), default=_utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    collections = relationship("Collection", back_populates="workspace", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="workspace", cascade="all, delete-orphan")
    conversations = relationship("Conversation", back_populates="workspace", cascade="all, delete-orphan")


class Collection(Base):
    __tablename__ = "collections"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, default="")
    color = Column(String(20), default="#6366f1")
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    workspace = relationship("Workspace", back_populates="collections")
    documents = relationship("Document", back_populates="collection")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    collection_id = Column(Integer, ForeignKey("collections.id", ondelete="SET NULL"), nullable=True, index=True)

    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(512), nullable=False)
    file_type = Column(String(20), nullable=False, index=True)  # pdf, docx, pptx, xlsx, txt
    file_size = Column(Integer, nullable=False, default=0)
    file_hash = Column(String(64), nullable=False, index=True)

    title = Column(String(300), default="")
    author = Column(String(200), default="")
    category = Column(String(80), default="General")  # Research Paper, Textbook, Report, Spreadsheet, Presentation, Notes, General
    language = Column(String(20), default="en")
    doc_metadata = Column(JSON, default=dict)

    status = Column(String(40), default="pending", index=True)  # pending, processing, ready, error
    progress = Column(Integer, default=0)
    status_message = Column(String(500), default="")
    error_message = Column(Text, default="")

    page_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    word_count = Column(Integer, default=0)
    table_count = Column(Integer, default=0)
    is_scanned = Column(Boolean, default=False)
    ocr_used = Column(Boolean, default=False)
    ocr_confidence = Column(Float, nullable=True)
    failed_pages = Column(JSON, default=list)

    embedding_model = Column(String(120), default="")
    indexed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    workspace = relationship("Workspace", back_populates="documents")
    collection = relationship("Collection", back_populates="documents")
    pages = relationship("DocumentPage", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (UniqueConstraint("document_id", "page_number", name="uq_doc_page"),)

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    text = Column(Text, default="")
    tables = Column(JSON, default=list)  # list of list-of-rows
    word_count = Column(Integer, default=0)
    used_ocr = Column(Boolean, default=False)
    ocr_error = Column(Text, default="")
    extraction_status = Column(String(30), default="ok")  # ok, empty, ocr_fallback, error
    heading = Column(String(300), default="")

    document = relationship("Document", back_populates="pages")


class Chunk(Base):
    __tablename__ = "chunks"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    token_count = Column(Integer, default=0)
    char_start = Column(Integer, default=0)
    char_end = Column(Integer, default=0)
    section_heading = Column(String(300), default="")
    content_type = Column(String(30), default="text")  # text, table, reference, toc
    prompt_injection_flagged = Column(Boolean, default=False)
    embedding_blob = Column(LargeBinary, nullable=True)  # Persistent float32 vector bytes
    embedding_model_name = Column(String(120), nullable=True)

    document = relationship("Document", back_populates="chunks")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), default="New Conversation")
    document_ids = Column(JSON, default=list)  # empty list => all documents in workspace
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    workspace = relationship("Workspace", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    citations = Column(JSON, default=list)
    follow_ups = Column(JSON, default=list)
    retrieval_debug = Column(JSON, default=dict)
    grounded = Column(Boolean, default=True)
    model_used = Column(String(120), default="")
    latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class SavedAnswer(Base):
    __tablename__ = "saved_answers"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    message_id = Column(Integer, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), default="Saved Answer")
    question = Column(Text, default="")
    answer = Column(Text, nullable=False)
    citations = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    note_type = Column(String(50), default="personal")  # personal, chapter, topic, revision, formula, definition, summary
    page_range = Column(String(80), default="")
    content = Column(Text, nullable=False)
    citations = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    page_number = Column(Integer, nullable=False)
    label = Column(String(255), default="")
    excerpt = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    query = Column(String(500), nullable=False)
    mode = Column(String(30), default="hybrid")
    filters = Column(JSON, default=dict)
    result_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Quiz(Base):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    document_ids = Column(JSON, default=list)
    page_range = Column(String(80), default="")
    difficulty = Column(String(30), default="medium")
    question_types = Column(JSON, default=list)
    timed_minutes = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    questions = relationship("QuizQuestion", back_populates="quiz", cascade="all, delete-orphan")
    attempts = relationship("QuizAttempt", back_populates="quiz", cascade="all, delete-orphan")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    question_type = Column(String(40), nullable=False)  # mcq, true_false, fill_blank, short_answer, descriptive, conceptual, application
    topic = Column(String(120), default="General")
    difficulty = Column(String(30), default="medium")
    question_text = Column(Text, nullable=False)
    options = Column(JSON, default=list)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, default="")
    document_id = Column(Integer, nullable=True)
    document_name = Column(String(255), default="")
    page_number = Column(Integer, nullable=True)
    source_excerpt = Column(Text, default="")

    quiz = relationship("Quiz", back_populates="questions")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    answers = Column(JSON, default=dict)  # question_id -> user_answer
    results = Column(JSON, default=list)  # per-question graded details
    score = Column(Float, default=0.0)
    max_score = Column(Float, default=0.0)
    percentage = Column(Float, default=0.0)
    topic_breakdown = Column(JSON, default=dict)
    duration_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    quiz = relationship("Quiz", back_populates="attempts")


class FlashcardDeck(Base):
    __tablename__ = "flashcard_decks"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    topic = Column(String(120), default="General")
    document_ids = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    cards = relationship("Flashcard", back_populates="deck", cascade="all, delete-orphan")


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    deck_id = Column(Integer, ForeignKey("flashcard_decks.id", ondelete="CASCADE"), nullable=False, index=True)
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    difficulty = Column(String(20), default="medium")  # easy, medium, difficult
    review_count = Column(Integer, default=0)
    document_name = Column(String(255), default="")
    page_number = Column(Integer, nullable=True)
    saved = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    deck = relationship("FlashcardDeck", back_populates="cards")


class StudyPlan(Base):
    __tablename__ = "study_plans"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    document_ids = Column(JSON, default=list)
    items = Column(JSON, default=list)  # list of {id, topic, priority, summary, checklist, completed}
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type = Column(String(50), nullable=False)  # paper_analysis, comparison_matrix, literature_review
    title = Column(String(255), nullable=False)
    document_ids = Column(JSON, default=list)
    content = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class DocumentComparison(Base):
    __tablename__ = "document_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    document_ids = Column(JSON, default=list)
    dimensions = Column(JSON, default=list)
    content = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ExtractionRecord(Base):
    __tablename__ = "extractions"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    extraction_type = Column(String(60), default="entities")  # entities, custom_json, tables, key_values
    instructions = Column(Text, default="")
    result = Column(JSON, default=dict)
    valid_json = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class KnowledgeNode(Base):
    __tablename__ = "knowledge_nodes"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(200), nullable=False, index=True)
    node_type = Column(String(50), default="concept")  # concept, person, organization, method, metric, dataset, term, date
    document_ids = Column(JSON, default=list)
    evidence = Column(JSON, default=list)  # list of {document_id, document_name, page_number, snippet}
    mention_count = Column(Integer, default=1)


class KnowledgeEdge(Base):
    __tablename__ = "knowledge_edges"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    source_node_id = Column(Integer, ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False)
    target_node_id = Column(Integer, ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False)
    relation = Column(String(120), default="co_occurs_with")
    weight = Column(Float, default=1.0)
    document_id = Column(Integer, nullable=True)
    page_number = Column(Integer, nullable=True)
    evidence_snippet = Column(Text, default="")


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_name = Column(String(200), default="default")
    top_k = Column(Integer, default=5)
    mode = Column(String(30), default="hybrid")
    metrics = Column(JSON, default=dict)
    details = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(80), nullable=False)
    description = Column(String(500), default="")
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class APIUsageLog(Base):
    __tablename__ = "api_usage_logs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, nullable=True, index=True)
    provider = Column(String(40), nullable=False)
    model = Column(String(120), nullable=False)
    feature = Column(String(80), default="chat")
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    latency_ms = Column(Float, default=0.0)
    success = Column(Boolean, default=True)
    error_message = Column(String(400), default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow)
