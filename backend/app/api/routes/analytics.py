from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import (
    APIUsageLog,
    ActivityLog,
    Conversation,
    Document,
    Message,
    QuizAttempt,
    SavedSearch,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("")
def get_analytics(workspace_id: int, db: Session = Depends(get_db)):
    docs = db.query(Document).filter(Document.workspace_id == workspace_id).all()
    total_docs = len(docs)
    ready_docs = sum(1 for d in docs if d.status == "ready")
    error_docs = sum(1 for d in docs if d.status == "error")
    total_pages = sum(d.page_count or 0 for d in docs)
    total_chunks = sum(d.chunk_count or 0 for d in docs)
    total_words = sum(d.word_count or 0 for d in docs)

    file_type_counts = Counter(d.file_type.upper() for d in docs)
    category_counts = Counter(d.category for d in docs)

    total_conversations = db.query(Conversation).filter(Conversation.workspace_id == workspace_id).count()
    total_questions = (
        db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Conversation.workspace_id == workspace_id, Message.role == "user")
        .count()
    )
    attempts = db.query(QuizAttempt).filter(QuizAttempt.workspace_id == workspace_id).all()
    total_quizzes_completed = len(attempts)
    avg_quiz_score = round(sum(a.percentage for a in attempts) / len(attempts), 1) if attempts else 0.0

    # Retrieval latency stats from real assistant messages
    latencies = [
        m.latency_ms
        for m in db.query(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(Conversation.workspace_id == workspace_id, Message.role == "assistant", Message.latency_ms.isnot(None))
        .all()
    ]
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    # API usage logs (real only)
    usage_rows = db.query(APIUsageLog).filter(APIUsageLog.workspace_id == workspace_id).all()
    total_api_calls = len(usage_rows)
    total_prompt_tokens = sum(u.prompt_tokens or 0 for u in usage_rows)
    total_completion_tokens = sum(u.completion_tokens or 0 for u in usage_rows)
    total_cost_usd = round(sum(u.estimated_cost_usd or 0.0 for u in usage_rows), 5)

    # Top searched terms from real saved searches
    searches = db.query(SavedSearch).filter(SavedSearch.workspace_id == workspace_id).order_by(SavedSearch.created_at.desc()).limit(100).all()
    top_searches = [{"topic": q, "count": c} for q, c in Counter(s.query for s in searches).most_common(8)]

    activities = (
        db.query(ActivityLog)
        .filter(ActivityLog.workspace_id == workspace_id)
        .order_by(ActivityLog.created_at.desc())
        .limit(12)
        .all()
    )

    return {
        "total_documents": total_docs,
        "ready_documents": ready_docs,
        "error_documents": error_docs,
        "total_pages": total_pages,
        "total_chunks": total_chunks,
        "total_words": total_words,
        "total_conversations": total_conversations,
        "total_questions_answered": total_questions,
        "total_quizzes_completed": total_quizzes_completed,
        "avg_quiz_performance": avg_quiz_score,
        "avg_response_latency_ms": avg_latency_ms,
        "file_type_distribution": [{"name": k, "value": v} for k, v in file_type_counts.items()],
        "category_distribution": [{"name": k, "value": v} for k, v in category_counts.items()],
        "top_searched_topics": top_searches,
        "quiz_history": [
            {"date": a.created_at.isoformat()[:10], "score": a.percentage}
            for a in attempts[-12:]
        ],
        "api_usage": {
            "total_calls": total_api_calls,
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "estimated_cost_usd": total_cost_usd,
        },
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "description": a.description,
                "created_at": a.created_at,
            }
            for a in activities
        ],
    }
