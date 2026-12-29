from __future__ import annotations

import datetime as dt

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import rate_limiter
from app.models.db_models import Conversation, Message, SavedAnswer, Workspace
from app.schemas.api_schemas import ChatRequest, ConversationCreate, ConversationUpdate
from app.services.ingestion import log_activity
from app.services.rag import answer_question
from app.services.session_service import resolve_session_workspace

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _serialize_conv(c: Conversation, db: Session) -> dict:
    msg_count = db.query(Message).filter(Message.conversation_id == c.id).count()
    return {
        "id": c.id,
        "workspace_id": c.workspace_id,
        "title": c.title,
        "document_ids": c.document_ids or [],
        "message_count": msg_count,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


def _serialize_msg(m: Message) -> dict:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations or [],
        "follow_ups": m.follow_ups or [],
        "retrieval_debug": m.retrieval_debug or {},
        "grounded": m.grounded,
        "model_used": m.model_used,
        "latency_ms": m.latency_ms,
        "created_at": m.created_at,
    }


@router.get("/conversations")
def list_conversations(workspace_id: int, db: Session = Depends(get_db)):
    convs = (
        db.query(Conversation)
        .filter(Conversation.workspace_id == workspace_id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [_serialize_conv(c, db) for c in convs]


@router.post("/conversations")
def create_conversation(payload: ConversationCreate, db: Session = Depends(get_db)):
    conv = Conversation(
        workspace_id=payload.workspace_id,
        title=payload.title.strip() or "New Conversation",
        document_ids=payload.document_ids,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conv(conv, db)


@router.patch("/conversations/{conversation_id}")
def update_conversation(conversation_id: int, payload: ConversationUpdate, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if payload.title is not None:
        conv.title = payload.title.strip() or conv.title
    if payload.document_ids is not None:
        conv.document_ids = payload.document_ids
    db.commit()
    db.refresh(conv)
    return _serialize_conv(conv, db)


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"deleted": True}


@router.post("/conversations/{conversation_id}/clear")
def clear_conversation_messages(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    db.query(Message).filter(Message.conversation_id == conv.id).delete()
    db.commit()
    return {"cleared": True}


@router.get("/conversations/{conversation_id}/messages")
def get_messages(conversation_id: int, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = db.query(Message).filter(Message.conversation_id == conv.id).order_by(Message.id).all()
    return [_serialize_msg(m) for m in msgs]


@router.post("/conversations/{conversation_id}/ask")
def ask_in_conversation(
    conversation_id: int,
    payload: ChatRequest,
    request: Request,
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "local"
    rate_limiter.check(f"chat:{client_ip}")

    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    ws = db.query(Workspace).filter(Workspace.id == conv.workspace_id).first()
    if ws and (ws.is_anonymous or settings.PUBLIC_SESSION_MODE):
        session_ws = resolve_session_workspace(db, x_session_token, touch=True)
        if not session_ws or session_ws.id != ws.id:
            raise HTTPException(status_code=403, detail="Unauthorized access to conversation.")
        if (ws.ai_calls_used or 0) >= settings.MAX_AI_CALLS_PER_SESSION:
            raise HTTPException(
                status_code=429,
                detail=f"Temporary session AI limit reached ({settings.MAX_AI_CALLS_PER_SESSION} questions per session).",
            )
        ws.ai_calls_used = (ws.ai_calls_used or 0) + 1
        db.commit()

    history = db.query(Message).filter(Message.conversation_id == conv.id).order_by(Message.id).all()
    target_doc_ids = payload.document_ids if payload.document_ids is not None else (conv.document_ids or None)

    user_msg = Message(conversation_id=conv.id, role="user", content=payload.question.strip())
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    # Auto-title new conversations from the first question
    if not history and conv.title == "New Conversation":
        conv.title = payload.question.strip()[:60]

    result = answer_question(
        db=db,
        workspace_id=conv.workspace_id,
        question=payload.question.strip(),
        conversation_history=history,
        document_ids=target_doc_ids,
        top_k=payload.top_k,
        retrieval_mode=payload.retrieval_mode,
        style=payload.style,
    )

    if result.get("error"):
        # Return honest error along with retrieved evidence passages; do not fake an answer
        assistant_content = (
            f"**AI Generation Unavailable:** {result['error']}\n\n"
            "Below are the real source passages retrieved locally from your documents so you can inspect the evidence directly."
        )
    else:
        assistant_content = result["answer"]

    asst_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=assistant_content,
        citations=result["citations"],
        follow_ups=result["follow_ups"],
        retrieval_debug=result["retrieval_debug"] if payload.include_debug else {},
        grounded=result["grounded"],
        model_used=result["model_used"],
        latency_ms=result["latency_ms"],
    )
    conv.updated_at = dt.datetime.now(dt.timezone.utc)
    db.add(asst_msg)
    db.commit()
    db.refresh(asst_msg)

    log_activity(db, conv.workspace_id, "chat_question", f"Asked: {payload.question.strip()[:80]}")

    return {
        "user_message": _serialize_msg(user_msg),
        "assistant_message": _serialize_msg(asst_msg),
        "error": result.get("error"),
    }


class SaveAnswerRequest(BaseModel):
    workspace_id: int
    message_id: int | None = None
    title: str = "Saved Answer"
    question: str = ""
    answer: str
    citations: list = []


@router.get("/saved-answers")
def list_saved_answers(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(SavedAnswer).filter(SavedAnswer.workspace_id == workspace_id).order_by(SavedAnswer.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "message_id": r.message_id,
            "title": r.title,
            "question": r.question,
            "answer": r.answer,
            "citations": r.citations or [],
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/saved-answers")
def save_answer(payload: SaveAnswerRequest, db: Session = Depends(get_db)):
    row = SavedAnswer(
        workspace_id=payload.workspace_id,
        message_id=payload.message_id,
        title=payload.title[:255],
        question=payload.question,
        answer=payload.answer,
        citations=payload.citations,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "title": row.title, "created_at": row.created_at}


@router.delete("/saved-answers/{saved_id}")
def delete_saved_answer(saved_id: int, db: Session = Depends(get_db)):
    row = db.query(SavedAnswer).filter(SavedAnswer.id == saved_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved answer not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True}
