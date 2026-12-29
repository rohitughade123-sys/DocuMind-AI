from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.db_models import Document
from app.services.session_service import (
    create_anonymous_session,
    delete_workspace_completely,
    resolve_session_workspace,
    schedule_workspace_close,
)

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def _session_payload(ws, db: Session, raw_token: Optional[str] = None) -> dict:
    s = get_settings()
    docs = db.query(Document).filter(Document.workspace_id == ws.id).all()
    storage_mb = round(sum((d.file_size or 0) for d in docs) / (1024 * 1024), 2)
    payload = {
        "workspace": {
            "id": ws.id,
            "name": ws.name,
            "description": ws.description,
            "is_anonymous": ws.is_anonymous,
            "document_count": len(docs),
            "created_at": ws.created_at,
            "expires_at": ws.expires_at,
        },
        "limits": {
            "session_timeout_minutes": s.SESSION_TIMEOUT_MINUTES,
            "max_docs_per_session": s.MAX_DOCS_PER_SESSION,
            "max_file_size_mb": s.MAX_UPLOAD_SIZE_MB,
            "max_session_storage_mb": s.MAX_SESSION_STORAGE_MB,
            "max_ai_calls_per_session": s.MAX_AI_CALLS_PER_SESSION,
            "used_docs": len(docs),
            "used_storage_mb": storage_mb,
            "ai_calls_used": ws.ai_calls_used or 0,
        },
    }
    if raw_token:
        payload["session_token"] = raw_token
    return payload


@router.post("")
def create_session(db: Session = Depends(get_db)):
    ws, raw_token = create_anonymous_session(db)
    return _session_payload(ws, db, raw_token=raw_token)


@router.get("/me")
def get_current_session(
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
):
    ws = resolve_session_workspace(db, x_session_token, touch=True)
    if not ws:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return _session_payload(ws, db)


@router.post("/heartbeat")
def heartbeat(
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
):
    ws = resolve_session_workspace(db, x_session_token, touch=True)
    if not ws:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")
    return {"ok": True, "workspace_id": ws.id, "expires_at": ws.expires_at}


@router.post("/close")
async def close_session(
    request: Request,
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    immediate: bool = False,
    db: Session = Depends(get_db),
):
    token = x_session_token
    if not token:
        try:
            raw = await request.body()
            if raw:
                body = json.loads(raw.decode("utf-8", errors="ignore"))
                token = body.get("session_token")
                if body.get("immediate"):
                    immediate = True
        except Exception:
            pass
    ws = resolve_session_workspace(db, token, touch=False)
    if not ws:
        # Idempotent: already deleted or expired
        return {"closed": True, "already_gone": True}
    if immediate:
        delete_workspace_completely(db, ws.id)
        return {"closed": True, "deleted": True}
    schedule_workspace_close(db, ws, grace_seconds=12)
    return {"closed": True, "grace_seconds": 12}
