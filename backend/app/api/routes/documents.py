from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.security import rate_limiter
from app.models.db_models import Document, DocumentPage, Workspace
from app.services.ingestion import create_document_record, log_activity, process_document
from app.services.session_service import resolve_session_workspace
from app.services.storage_service import download_bytes_from_object_storage
from app.services.vector_store import WorkspaceVectorStore

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _bg_process(document_id: int):
    db = SessionLocal()
    try:
        process_document(db, document_id)
    finally:
        db.close()


def _serialize_doc(d: Document) -> dict:
    return {
        "id": d.id,
        "workspace_id": d.workspace_id,
        "collection_id": d.collection_id,
        "filename": d.filename,
        "original_filename": d.original_filename,
        "file_type": d.file_type,
        "file_size": d.file_size,
        "file_hash": d.file_hash,
        "title": d.title,
        "author": d.author,
        "category": d.category,
        "language": d.language,
        "doc_metadata": d.doc_metadata or {},
        "status": d.status,
        "progress": d.progress,
        "status_message": d.status_message,
        "error_message": d.error_message,
        "page_count": d.page_count,
        "chunk_count": d.chunk_count,
        "word_count": d.word_count,
        "table_count": d.table_count,
        "is_scanned": d.is_scanned,
        "ocr_used": d.ocr_used,
        "ocr_confidence": d.ocr_confidence,
        "failed_pages": d.failed_pages or [],
        "embedding_model": d.embedding_model,
        "indexed_at": d.indexed_at,
        "created_at": d.created_at,
    }


@router.get("")
def list_documents(
    workspace_id: int,
    collection_id: Optional[int] = None,
    file_type: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Document).filter(Document.workspace_id == workspace_id)
    if collection_id is not None:
        q = q.filter(Document.collection_id == collection_id)
    if file_type:
        q = q.filter(Document.file_type == file_type.lower().lstrip("."))
    if category:
        q = q.filter(Document.category == category)
    if status:
        q = q.filter(Document.status == status)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter((Document.original_filename.ilike(like)) | (Document.title.ilike(like)))
    docs = q.order_by(Document.created_at.desc()).all()
    return [_serialize_doc(d) for d in docs]


@router.post("/upload")
async def upload_documents(
    request: Request,
    background_tasks: BackgroundTasks,
    workspace_id: int = Form(...),
    collection_id: Optional[int] = Form(None),
    process_sync: bool = Form(True),
    allow_duplicate: bool = Form(False),
    files: List[UploadFile] = File(...),
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = request.client.host if request.client else "local"
    rate_limiter.check(f"upload:{client_ip}", limit_per_minute=settings.UPLOAD_RATE_LIMIT_PER_MINUTE)

    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    if ws.is_anonymous or settings.PUBLIC_SESSION_MODE:
        session_ws = resolve_session_workspace(db, x_session_token, touch=True)
        if not session_ws or session_ws.id != ws.id:
            raise HTTPException(status_code=403, detail="Unauthorized access to workspace.")

    existing_docs = db.query(Document).filter(Document.workspace_id == ws.id).all()
    existing_count = len(existing_docs)
    existing_bytes = sum((d.file_size or 0) for d in existing_docs)

    results = []
    for f in files:
        if ws.is_anonymous and existing_count >= settings.MAX_DOCS_PER_SESSION:
            raise HTTPException(
                status_code=400,
                detail=f"Temporary workspace limit reached ({settings.MAX_DOCS_PER_SESSION} documents max).",
            )
        content = await f.read()
        if ws.is_anonymous and (existing_bytes + len(content)) > settings.MAX_SESSION_STORAGE_MB * 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail=f"Temporary workspace storage limit exceeded ({settings.MAX_SESSION_STORAGE_MB} MB max).",
            )
        doc, is_dup = create_document_record(
            db=db,
            workspace_id=workspace_id,
            original_filename=f.filename or "upload.txt",
            file_bytes=content,
            collection_id=collection_id,
            allow_duplicate=allow_duplicate,
        )
        if is_dup:
            results.append({"document": _serialize_doc(doc), "duplicate": True, "message": "Duplicate document detected (same SHA-256 hash)."})
            continue

        existing_count += 1
        existing_bytes += len(content)
        if process_sync:
            # Run CPU-heavy parsing/embedding in a worker thread so the asyncio event loop
            # stays responsive to Render's /api/health checks during uploads.
            await run_in_threadpool(_bg_process, doc.id)
            db.refresh(doc)
        else:
            background_tasks.add_task(_bg_process, doc.id)
        results.append({"document": _serialize_doc(doc), "duplicate": False, "message": doc.status_message})

    return {"uploaded": len(results), "results": results}


@router.get("/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _serialize_doc(doc)


@router.get("/{document_id}/pages")
def get_document_pages(
    document_id: int,
    page: Optional[int] = Query(None, ge=1),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    pq = db.query(DocumentPage).filter(DocumentPage.document_id == doc.id)
    if page is not None:
        pq = pq.filter(DocumentPage.page_number == page)
    pages = pq.order_by(DocumentPage.page_number).all()
    return {
        "document": _serialize_doc(doc),
        "pages": [
            {
                "page_number": p.page_number,
                "text": p.text,
                "tables": p.tables or [],
                "word_count": p.word_count,
                "used_ocr": p.used_ocr,
                "ocr_error": p.ocr_error,
                "extraction_status": p.extraction_status,
                "heading": p.heading,
            }
            for p in pages
        ],
    }


@router.get("/{document_id}/file")
def download_document_file(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(doc.stored_path)
    media_types = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "txt": "text/plain; charset=utf-8",
    }
    mt = media_types.get(doc.file_type, "application/octet-stream")
    if not path.exists():
        remote_bytes = download_bytes_from_object_storage(f"ws_{doc.workspace_id}/{doc.filename}")
        if remote_bytes is not None:
            return Response(
                content=remote_bytes,
                media_type=mt,
                headers={"Content-Disposition": f'inline; filename="{doc.original_filename}"'},
            )
        raise HTTPException(status_code=404, detail="Original file not found.")
    return FileResponse(
        path=str(path),
        filename=doc.original_filename,
        media_type=mt,
        headers={"Content-Disposition": f'inline; filename="{doc.original_filename}"'},
    )


@router.post("/{document_id}/reprocess")
def reprocess_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    updated = process_document(db, doc.id)
    return _serialize_doc(updated)


@router.patch("/{document_id}/collection")
def assign_collection(document_id: int, collection_id: Optional[int] = None, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.collection_id = collection_id
    db.commit()
    db.refresh(doc)
    return _serialize_doc(doc)


@router.delete("/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    ws_id = doc.workspace_id
    name = doc.original_filename
    stored = Path(doc.stored_path)
    WorkspaceVectorStore(ws_id).delete_document_vectors(doc.id)
    db.delete(doc)
    db.commit()
    if stored.exists():
        try:
            stored.unlink()
        except Exception:
            pass
    log_activity(db, ws_id, "document_deleted", f"Deleted '{name}'")
    return {"deleted": True}
