from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""


class WorkspaceOut(BaseModel):
    id: int
    name: str
    description: str
    created_at: dt.datetime
    document_count: int = 0

    model_config = {"from_attributes": True}


class CollectionCreate(BaseModel):
    workspace_id: int
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    color: str = "#6366f1"


class CollectionOut(BaseModel):
    id: int
    workspace_id: int
    name: str
    description: str
    color: str
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: int
    workspace_id: int
    collection_id: Optional[int] = None
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    file_hash: str
    title: str
    author: str
    category: str
    language: str
    doc_metadata: Dict[str, Any] = Field(default_factory=dict)
    status: str
    progress: int
    status_message: str
    error_message: str
    page_count: int
    chunk_count: int
    word_count: int
    table_count: int
    is_scanned: bool
    ocr_used: bool
    ocr_confidence: Optional[float] = None
    failed_pages: List[Any] = Field(default_factory=list)
    embedding_model: str
    indexed_at: Optional[dt.datetime] = None
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class ConversationCreate(BaseModel):
    workspace_id: int
    title: str = "New Conversation"
    document_ids: List[int] = Field(default_factory=list)


class ConversationUpdate(BaseModel):
    title: Optional[str] = None
    document_ids: Optional[List[int]] = None


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    document_ids: Optional[List[int]] = None
    top_k: int = Field(default=6, ge=1, le=20)
    retrieval_mode: str = Field(default="hybrid")  # hybrid | semantic | keyword
    style: str = Field(default="balanced")  # balanced | simple | technical | step_by_step | concise | table | bullets
    include_debug: bool = True


class SearchRequest(BaseModel):
    workspace_id: int
    query: str = Field(..., min_length=1, max_length=1000)
    mode: str = "hybrid"  # semantic | keyword | hybrid
    top_k: int = Field(default=10, ge=1, le=50)
    document_ids: Optional[List[int]] = None
    collection_id: Optional[int] = None
    file_types: Optional[List[str]] = None
    page_number: Optional[int] = None
    category: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    save_search: bool = False


class NoteGenerateRequest(BaseModel):
    workspace_id: int
    document_ids: List[int]
    note_type: str = "chapter"  # chapter | topic | revision | detailed | definitions | formulas | concepts | cheatsheet
    page_range: str = ""
    topic_focus: str = ""


class NoteCreateRequest(BaseModel):
    workspace_id: int
    document_id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=255)
    note_type: str = "personal"
    page_range: str = ""
    content: str = Field(..., min_length=1)


class BookmarkCreateRequest(BaseModel):
    workspace_id: int
    document_id: int
    page_number: int = Field(..., ge=1)
    label: str = ""
    excerpt: str = ""


class QuizGenerateRequest(BaseModel):
    workspace_id: int
    document_ids: List[int]
    title: str = ""
    page_range: str = ""
    num_questions: int = Field(default=5, ge=1, le=25)
    difficulty: str = "medium"  # easy | medium | hard | mixed
    question_types: List[str] = Field(default_factory=lambda: ["mcq", "true_false", "short_answer"])
    timed_minutes: Optional[int] = None


class QuizSubmitRequest(BaseModel):
    answers: Dict[str, str]
    duration_seconds: Optional[int] = None


class FlashcardGenerateRequest(BaseModel):
    workspace_id: int
    document_ids: List[int]
    title: str = ""
    topic: str = "General"
    count: int = Field(default=8, ge=1, le=30)
    page_range: str = ""


class FlashcardUpdateRequest(BaseModel):
    difficulty: Optional[str] = None
    saved: Optional[bool] = None
    increment_review: bool = False


class StudyPlanRequest(BaseModel):
    workspace_id: int
    document_ids: List[int]
    title: str = ""
    days: int = Field(default=7, ge=1, le=60)


class ExplainConceptRequest(BaseModel):
    workspace_id: int
    document_id: Optional[int] = None
    selected_text: str = Field(..., min_length=1, max_length=4000)
    mode: str = "simple"  # simple | technical | example | step_by_step | compare | practice
    compare_with: str = ""


class ResearchPaperRequest(BaseModel):
    workspace_id: int
    document_id: int


class MultiPaperRequest(BaseModel):
    workspace_id: int
    document_ids: List[int] = Field(..., min_length=2)
    title: str = ""


class CompareDocumentsRequest(BaseModel):
    workspace_id: int
    document_ids: List[int] = Field(..., min_length=2)
    dimensions: List[str] = Field(
        default_factory=lambda: ["Key Themes", "Differences", "Contradictions", "Overlapping Content", "Data & Tables"]
    )
    title: str = ""


class ExtractionRequest(BaseModel):
    workspace_id: int
    document_id: int
    extraction_type: str = "entities"  # entities | custom_json | tables | key_values
    instructions: str = ""


class SettingsUpdateRequest(BaseModel):
    llm_provider: Optional[str] = None
    gemini_model: Optional[str] = None
    openai_model: Optional[str] = None
    openai_base_url: Optional[str] = None
    chunk_size: Optional[int] = Field(default=None, ge=200, le=2400)
    chunk_overlap: Optional[int] = Field(default=None, ge=0, le=600)
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    use_sentence_transformers: Optional[bool] = None
    use_cross_encoder: Optional[bool] = None


class EvaluationRunRequest(BaseModel):
    workspace_id: int
    top_k: int = Field(default=5, ge=1, le=20)
    mode: str = "hybrid"
    dataset_name: str = "default"
