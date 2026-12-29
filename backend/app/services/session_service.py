from __future__ import annotations

import datetime as dt
import hashlib
import logging
import secrets
import shutil
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.storage_service import delete_workspace_objects
from app.models.db_models import (
    APIUsageLog,
    ActivityLog,
    Bookmark,
    Chunk,
    Document,
    DocumentComparison,
    EvaluationRun,
    ExtractionRecord,
    FlashcardDeck,
    KnowledgeEdge,
    KnowledgeNode,
    Note,
    Quiz,
    QuizAttempt,
    ResearchReport,
    SavedAnswer,
    SavedSearch,
    StudyPlan,
    Workspace,
)

logger = logging.getLogger(__name__)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_anonymous_session(db: Session) -> Tuple[Workspace, str]:
    """Create a cryptographically secure, isolated temporary workspace for a visitor."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw_token)
    now = _utcnow()
    expires_at = now + dt.timedelta(minutes=settings.SESSION_TIMEOUT_MINUTES)

    ws = Workspace(
        name="My Workspace",
        description="Temporary isolated workspace. Automatically deleted when your session ends or expires.",
        session_token_hash=token_hash,
        is_anonymous=True,
        ai_calls_used=0,
        last_active_at=now,
        expires_at=expires_at,
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return ws, raw_token


def resolve_session_workspace(db: Session, raw_token: Optional[str], touch: bool = True) -> Optional[Workspace]:
    """Validate an anonymous session token and return its workspace if active and unexpired."""
    if not raw_token or len(raw_token.strip()) < 20:
        return None
    token_hash = hash_session_token(raw_token.strip())
    ws = (
        db.query(Workspace)
        .filter(Workspace.session_token_hash == token_hash, Workspace.is_anonymous.is_(True))
        .first()
    )
    if not ws:
        return None

    now = _utcnow()
    if ws.expires_at is not None:
        exp = ws.expires_at if ws.expires_at.tzinfo else ws.expires_at.replace(tzinfo=dt.timezone.utc)
        if exp <= now:
            delete_workspace_completely(db, ws.id)
            return None

    if touch:
        settings = get_settings()
        ws.last_active_at = now
        ws.expires_at = now + dt.timedelta(minutes=settings.SESSION_TIMEOUT_MINUTES)
        db.commit()
    return ws


def schedule_workspace_close(db: Session, ws: Workspace, grace_seconds: int = 12) -> None:
    """Shorten expiration briefly on browser pagehide so refreshes can cancel via heartbeat."""
    now = _utcnow()
    target = now + dt.timedelta(seconds=max(1, grace_seconds))
    if ws.expires_at is None or target < (ws.expires_at if ws.expires_at.tzinfo else ws.expires_at.replace(tzinfo=dt.timezone.utc)):
        ws.expires_at = target
        db.commit()


def delete_workspace_completely(db: Session, workspace_id: int) -> bool:
    """Idempotently delete a workspace plus all DB rows, uploaded files, and vector indexes."""
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        return False

    settings = get_settings()
    ws_upload_dir = settings.upload_path / f"ws_{workspace_id}"
    ws_index_dir = settings.index_path / f"ws_{workspace_id}"

    # Capture uploaded filenames before deleting DB rows so object storage can be cleaned up
    stored_filenames = [
        d.filename
        for d in db.query(Document.filename).filter(Document.workspace_id == workspace_id).all()
        if d.filename
    ]

    # Remove related non-cascaded workspace records explicitly
    for model in (
        APIUsageLog,
        ActivityLog,
        EvaluationRun,
        KnowledgeEdge,
        KnowledgeNode,
        ExtractionRecord,
        DocumentComparison,
        ResearchReport,
        StudyPlan,
        FlashcardDeck,
        QuizAttempt,
        Quiz,
        SavedSearch,
        Bookmark,
        Note,
        SavedAnswer,
        Chunk,
    ):
        try:
            db.query(model).filter(model.workspace_id == workspace_id).delete(synchronize_session=False)
        except Exception:
            pass

    db.delete(ws)
    db.commit()

    # Delete uploaded objects from persistent object storage (Supabase Storage) if configured
    if stored_filenames:
        delete_workspace_objects(workspace_id, stored_filenames)

    # Delete local files and vector cache directories
    for target in (ws_upload_dir, ws_index_dir):
        if target.exists():
            try:
                shutil.rmtree(target, ignore_errors=True)
            except Exception as exc:
                logger.warning("Failed to remove workspace directory %s: %s", target, exc)

    logger.info("Deleted anonymous workspace id=%s and all associated artifacts.", workspace_id)
    return True


def cleanup_expired_sessions(db: Session) -> int:
    """Delete all expired anonymous workspaces. Safe, repeatable, and idempotent."""
    now = _utcnow()
    expired_ids = [
        ws.id
        for ws in db.query(Workspace)
        .filter(Workspace.is_anonymous.is_(True), Workspace.expires_at.isnot(None))
        .all()
        if (ws.expires_at if ws.expires_at.tzinfo else ws.expires_at.replace(tzinfo=dt.timezone.utc)) <= now
    ]
    deleted = 0
    for wid in expired_ids:
        if delete_workspace_completely(db, wid):
            deleted += 1
    return deleted
