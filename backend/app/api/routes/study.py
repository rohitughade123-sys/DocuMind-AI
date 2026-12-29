from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import (
    Bookmark,
    Flashcard,
    FlashcardDeck,
    Note,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyPlan,
)
from app.schemas.api_schemas import (
    BookmarkCreateRequest,
    ExplainConceptRequest,
    FlashcardGenerateRequest,
    FlashcardUpdateRequest,
    NoteCreateRequest,
    NoteGenerateRequest,
    QuizGenerateRequest,
    QuizSubmitRequest,
    StudyPlanRequest,
)
from app.services.ingestion import log_activity
from app.services.llm_provider import LLMAPIError, LLMConfigurationError
from app.services.study import (
    explain_concept,
    generate_flashcards,
    generate_quiz,
    generate_study_notes,
    generate_study_plan,
    grade_quiz_attempt,
)

router = APIRouter(prefix="/api/study", tags=["study"])


# ---- Notes ----
@router.get("/notes")
def list_notes(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(Note).filter(Note.workspace_id == workspace_id).order_by(Note.updated_at.desc()).all()
    return [
        {
            "id": n.id,
            "workspace_id": n.workspace_id,
            "document_id": n.document_id,
            "title": n.title,
            "note_type": n.note_type,
            "page_range": n.page_range,
            "content": n.content,
            "citations": n.citations or [],
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/notes")
def create_note(payload: NoteCreateRequest, db: Session = Depends(get_db)):
    n = Note(
        workspace_id=payload.workspace_id,
        document_id=payload.document_id,
        title=payload.title,
        note_type=payload.note_type,
        page_range=payload.page_range,
        content=payload.content,
    )
    db.add(n)
    db.commit()
    db.refresh(n)
    return {"id": n.id, "title": n.title, "note_type": n.note_type, "content": n.content, "created_at": n.created_at}


@router.post("/notes/generate")
def generate_note_endpoint(payload: NoteGenerateRequest, db: Session = Depends(get_db)):
    try:
        n = generate_study_notes(
            db=db,
            workspace_id=payload.workspace_id,
            document_ids=payload.document_ids,
            note_type=payload.note_type,
            page_range=payload.page_range,
            topic_focus=payload.topic_focus,
        )
        log_activity(db, payload.workspace_id, "notes_generated", f"Generated {payload.note_type} notes")
        return {
            "id": n.id,
            "title": n.title,
            "note_type": n.note_type,
            "page_range": n.page_range,
            "content": n.content,
            "citations": n.citations or [],
            "created_at": n.created_at,
        }
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db)):
    n = db.query(Note).filter(Note.id == note_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Note not found.")
    db.delete(n)
    db.commit()
    return {"deleted": True}


# ---- Bookmarks ----
@router.get("/bookmarks")
def list_bookmarks(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(Bookmark).filter(Bookmark.workspace_id == workspace_id).order_by(Bookmark.created_at.desc()).all()
    return [
        {
            "id": b.id,
            "document_id": b.document_id,
            "page_number": b.page_number,
            "label": b.label,
            "excerpt": b.excerpt,
            "created_at": b.created_at,
        }
        for b in rows
    ]


@router.post("/bookmarks")
def create_bookmark(payload: BookmarkCreateRequest, db: Session = Depends(get_db)):
    b = Bookmark(**payload.model_dump())
    db.add(b)
    db.commit()
    db.refresh(b)
    return {"id": b.id, "document_id": b.document_id, "page_number": b.page_number, "label": b.label}


@router.delete("/bookmarks/{bookmark_id}")
def delete_bookmark(bookmark_id: int, db: Session = Depends(get_db)):
    b = db.query(Bookmark).filter(Bookmark.id == bookmark_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Bookmark not found.")
    db.delete(b)
    db.commit()
    return {"deleted": True}


# ---- Quizzes ----
def _serialize_quiz(q: Quiz, db: Session) -> dict:
    questions = db.query(QuizQuestion).filter(QuizQuestion.quiz_id == q.id).order_by(QuizQuestion.id).all()
    attempts = db.query(QuizAttempt).filter(QuizAttempt.quiz_id == q.id).order_by(QuizAttempt.created_at.desc()).all()
    return {
        "id": q.id,
        "workspace_id": q.workspace_id,
        "title": q.title,
        "document_ids": q.document_ids or [],
        "page_range": q.page_range,
        "difficulty": q.difficulty,
        "question_types": q.question_types or [],
        "timed_minutes": q.timed_minutes,
        "question_count": len(questions),
        "attempt_count": len(attempts),
        "best_percentage": max((a.percentage for a in attempts), default=None),
        "created_at": q.created_at,
        "questions": [
            {
                "id": qq.id,
                "question_type": qq.question_type,
                "topic": qq.topic,
                "difficulty": qq.difficulty,
                "question_text": qq.question_text,
                "options": qq.options or [],
                "document_id": qq.document_id,
                "document_name": qq.document_name,
                "page_number": qq.page_number,
                "source_excerpt": qq.source_excerpt,
            }
            for qq in questions
        ],
    }


@router.get("/quizzes")
def list_quizzes(workspace_id: int, db: Session = Depends(get_db)):
    quizzes = db.query(Quiz).filter(Quiz.workspace_id == workspace_id).order_by(Quiz.created_at.desc()).all()
    return [_serialize_quiz(q, db) for q in quizzes]


@router.post("/quizzes/generate")
def generate_quiz_endpoint(payload: QuizGenerateRequest, db: Session = Depends(get_db)):
    try:
        q = generate_quiz(
            db=db,
            workspace_id=payload.workspace_id,
            document_ids=payload.document_ids,
            title=payload.title,
            page_range=payload.page_range,
            num_questions=payload.num_questions,
            difficulty=payload.difficulty,
            question_types=payload.question_types,
            timed_minutes=payload.timed_minutes,
        )
        log_activity(db, payload.workspace_id, "quiz_generated", f"Generated quiz '{q.title}'")
        return _serialize_quiz(q, db)
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/quizzes/{quiz_id}")
def get_quiz(quiz_id: int, db: Session = Depends(get_db)):
    q = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return _serialize_quiz(q, db)


@router.post("/quizzes/{quiz_id}/submit")
def submit_quiz(quiz_id: int, payload: QuizSubmitRequest, db: Session = Depends(get_db)):
    q = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    attempt = grade_quiz_attempt(db, q, payload.answers, payload.duration_seconds)
    log_activity(db, q.workspace_id, "quiz_completed", f"Completed '{q.title}' — {attempt.percentage}%")
    return {
        "id": attempt.id,
        "quiz_id": attempt.quiz_id,
        "score": attempt.score,
        "max_score": attempt.max_score,
        "percentage": attempt.percentage,
        "topic_breakdown": attempt.topic_breakdown,
        "results": attempt.results,
        "duration_seconds": attempt.duration_seconds,
        "created_at": attempt.created_at,
    }


@router.get("/quiz-attempts")
def list_quiz_attempts(workspace_id: int, db: Session = Depends(get_db)):
    attempts = db.query(QuizAttempt).filter(QuizAttempt.workspace_id == workspace_id).order_by(QuizAttempt.created_at.desc()).all()
    out = []
    for a in attempts:
        qz = db.query(Quiz).filter(Quiz.id == a.quiz_id).first()
        out.append(
            {
                "id": a.id,
                "quiz_id": a.quiz_id,
                "quiz_title": qz.title if qz else "Quiz",
                "score": a.score,
                "max_score": a.max_score,
                "percentage": a.percentage,
                "topic_breakdown": a.topic_breakdown,
                "duration_seconds": a.duration_seconds,
                "created_at": a.created_at,
            }
        )
    return out


@router.delete("/quizzes/{quiz_id}")
def delete_quiz(quiz_id: int, db: Session = Depends(get_db)):
    q = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    db.delete(q)
    db.commit()
    return {"deleted": True}


# ---- Flashcards ----
def _serialize_deck(deck: FlashcardDeck, db: Session) -> dict:
    cards = db.query(Flashcard).filter(Flashcard.deck_id == deck.id).order_by(Flashcard.id).all()
    return {
        "id": deck.id,
        "workspace_id": deck.workspace_id,
        "title": deck.title,
        "topic": deck.topic,
        "document_ids": deck.document_ids or [],
        "created_at": deck.created_at,
        "cards": [
            {
                "id": c.id,
                "front": c.front,
                "back": c.back,
                "difficulty": c.difficulty,
                "review_count": c.review_count,
                "document_name": c.document_name,
                "page_number": c.page_number,
                "saved": c.saved,
            }
            for c in cards
        ],
    }


@router.get("/flashcards")
def list_decks(workspace_id: int, db: Session = Depends(get_db)):
    decks = db.query(FlashcardDeck).filter(FlashcardDeck.workspace_id == workspace_id).order_by(FlashcardDeck.created_at.desc()).all()
    return [_serialize_deck(d, db) for d in decks]


@router.post("/flashcards/generate")
def generate_deck(payload: FlashcardGenerateRequest, db: Session = Depends(get_db)):
    try:
        deck = generate_flashcards(
            db=db,
            workspace_id=payload.workspace_id,
            document_ids=payload.document_ids,
            title=payload.title,
            topic=payload.topic,
            count=payload.count,
            page_range=payload.page_range,
        )
        log_activity(db, payload.workspace_id, "flashcards_generated", f"Generated flashcard deck '{deck.title}'")
        return _serialize_deck(deck, db)
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/flashcards/cards/{card_id}")
def update_card(card_id: int, payload: FlashcardUpdateRequest, db: Session = Depends(get_db)):
    c = db.query(Flashcard).filter(Flashcard.id == card_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    if payload.difficulty:
        c.difficulty = payload.difficulty
    if payload.saved is not None:
        c.saved = payload.saved
    if payload.increment_review:
        c.review_count = (c.review_count or 0) + 1
    db.commit()
    return {"id": c.id, "difficulty": c.difficulty, "review_count": c.review_count, "saved": c.saved}


@router.get("/flashcards/{deck_id}/export")
def export_deck_csv(deck_id: int, db: Session = Depends(get_db)):
    deck = db.query(FlashcardDeck).filter(FlashcardDeck.id == deck_id).first()
    if not deck:
        raise HTTPException(status_code=404, detail="Deck not found.")
    cards = db.query(Flashcard).filter(Flashcard.deck_id == deck.id).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Front", "Back", "Difficulty", "Document", "Page"])
    for c in cards:
        writer.writerow([c.front, c.back, c.difficulty, c.document_name, c.page_number or ""])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="flashcards_{deck.id}.csv"'},
    )


@router.delete("/flashcards/{deck_id}")
def delete_deck(deck_id: int, db: Session = Depends(get_db)):
    deck = db.query(FlashcardDeck).filter(FlashcardDeck.id == deck_id).first()
    if not deck:
        raise HTTPException(status_code=404, detail="Deck not found.")
    db.delete(deck)
    db.commit()
    return {"deleted": True}


# ---- Study Plans ----
@router.get("/plans")
def list_plans(workspace_id: int, db: Session = Depends(get_db)):
    plans = db.query(StudyPlan).filter(StudyPlan.workspace_id == workspace_id).order_by(StudyPlan.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "title": p.title,
            "document_ids": p.document_ids or [],
            "items": p.items or [],
            "created_at": p.created_at,
        }
        for p in plans
    ]


@router.post("/plans/generate")
def generate_plan_endpoint(payload: StudyPlanRequest, db: Session = Depends(get_db)):
    try:
        p = generate_study_plan(db, payload.workspace_id, payload.document_ids, payload.title, payload.days)
        return {"id": p.id, "title": p.title, "items": p.items, "created_at": p.created_at}
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class PlanItemsUpdate(BaseModel):
    items: list


@router.patch("/plans/{plan_id}")
def update_plan_items(plan_id: int, payload: PlanItemsUpdate, db: Session = Depends(get_db)):
    p = db.query(StudyPlan).filter(StudyPlan.id == plan_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Study plan not found.")
    p.items = payload.items
    db.commit()
    return {"id": p.id, "items": p.items}


# ---- Explain Concept ----
@router.post("/explain")
def explain_endpoint(payload: ExplainConceptRequest, db: Session = Depends(get_db)):
    try:
        return explain_concept(
            db=db,
            workspace_id=payload.workspace_id,
            selected_text=payload.selected_text,
            mode=payload.mode,
            compare_with=payload.compare_with,
        )
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
