from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_effective_config, get_settings
from app.core.security import compute_sha256, safe_resolve_path, validate_file_upload
from app.models.db_models import ActivityLog, Chunk, Document, DocumentPage
from app.services.chunker import chunk_pages
from app.services.embeddings import embed_texts, get_active_embedding_model_name
from app.services.parser import _strip_nul, parse_document
from app.services.storage_service import upload_bytes_to_object_storage
from app.services.vector_store import WorkspaceVectorStore

logger = logging.getLogger(__name__)

_MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}


def _clean_json(val):
    if isinstance(val, str):
        return val.replace("\x00", "")
    if isinstance(val, list):
        return [_clean_json(x) for x in val]
    if isinstance(val, dict):
        return {str(k).replace("\x00", ""): _clean_json(v) for k, v in val.items()}
    return val


def log_activity(db: Session, workspace_id: int, action: str, description: str, metadata: Optional[dict] = None) -> None:
    try:
        db.add(
            ActivityLog(
                workspace_id=workspace_id,
                action=action,
                description=description[:490],
                metadata_json=metadata or {},
            )
        )
        db.commit()
    except Exception:
        db.rollback()


def create_document_record(
    db: Session,
    workspace_id: int,
    original_filename: str,
    file_bytes: bytes,
    collection_id: Optional[int] = None,
    allow_duplicate: bool = False,
) -> tuple[Document, bool]:
    """Validate, persist raw file, detect duplicates, and create DB row. Returns (doc, is_duplicate)."""
    clean_name, ext = validate_file_upload(original_filename, len(file_bytes))
    file_hash = compute_sha256(file_bytes)

    existing = (
        db.query(Document)
        .filter(Document.workspace_id == workspace_id, Document.file_hash == file_hash)
        .first()
    )
    if existing and not allow_duplicate:
        return existing, True

    settings = get_settings()
    ws_upload_dir = settings.upload_path / f"ws_{workspace_id}"
    ws_upload_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S%f")
    stored_name = f"{ts}_{clean_name}"
    target = safe_resolve_path(ws_upload_dir, ws_upload_dir / stored_name)
    target.write_bytes(file_bytes)
    # Persist original file in Supabase Storage with accurate MIME type (matches bucket allowed_mime_types)
    mime = _MIME_MAP.get(ext.lower(), "application/octet-stream")
    upload_bytes_to_object_storage(f"ws_{workspace_id}/{stored_name}", file_bytes, content_type=mime)

    doc = Document(
        workspace_id=workspace_id,
        collection_id=collection_id,
        filename=stored_name,
        original_filename=clean_name,
        stored_path=str(target),
        file_type=ext.lstrip("."),
        file_size=len(file_bytes),
        file_hash=file_hash,
        title=Path(clean_name).stem.replace("_", " ").replace("-", " ").title(),
        status="pending",
        progress=5,
        status_message="Queued for processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc, False


def process_document(db: Session, document_id: int) -> Document:
    """Parse, chunk, embed, and incrementally index a single document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise ValueError(f"Document {document_id} not found")

    try:
        doc.status = "processing"
        doc.progress = 15
        doc.status_message = "Parsing document and extracting text/tables..."
        doc.error_message = ""
        db.commit()

        file_path = Path(doc.stored_path)
        if not file_path.exists():
            raise FileNotFoundError(f"Stored file missing: {doc.original_filename}")

        parsed = parse_document(file_path, doc.file_type)

        # Clear prior pages/chunks if reprocessing
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
        db.commit()

        doc.progress = 45
        doc.status_message = f"Extracted {len(parsed.pages)} pages. Storing page-level content..."
        doc.title = _strip_nul(parsed.title or doc.title)[:300]
        doc.author = _strip_nul(parsed.author)[:200]
        doc.category = _strip_nul(parsed.category)[:80]
        doc.language = _strip_nul(parsed.language)[:20]
        doc.doc_metadata = _clean_json(parsed.metadata)
        doc.page_count = len(parsed.pages)
        doc.word_count = parsed.total_words
        doc.table_count = parsed.table_count
        doc.is_scanned = parsed.is_scanned
        doc.ocr_used = parsed.ocr_used
        doc.ocr_confidence = parsed.ocr_confidence
        doc.failed_pages = _clean_json(parsed.failed_pages)

        for p in parsed.pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=p.page_number,
                    text=_strip_nul(p.text),
                    tables=_clean_json(p.tables),
                    word_count=p.word_count,
                    used_ocr=p.used_ocr,
                    ocr_error=_strip_nul(p.ocr_error),
                    extraction_status=p.extraction_status,
                    heading=_strip_nul(p.heading)[:300],
                )
            )
        db.commit()

        cfg = get_effective_config()
        doc.progress = 65
        doc.status_message = "Chunking text with page provenance..."
        db.commit()

        chunks = chunk_pages(
            parsed.pages,
            chunk_size=cfg["chunk_size"],
            chunk_overlap=cfg["chunk_overlap"],
        )

        db_chunks = []
        for ch in chunks:
            row = Chunk(
                workspace_id=doc.workspace_id,
                document_id=doc.id,
                page_number=ch.page_number,
                chunk_index=ch.chunk_index,
                content=_strip_nul(ch.content),
                token_count=ch.token_count,
                char_start=ch.char_start,
                char_end=ch.char_end,
                section_heading=_strip_nul(ch.section_heading)[:300],
                content_type=ch.content_type,
                prompt_injection_flagged=ch.prompt_injection_flagged,
            )
            db.add(row)
            db_chunks.append(row)
        db.commit()
        for row in db_chunks:
            db.refresh(row)

        doc.progress = 85
        doc.status_message = f"Generating embeddings for {len(db_chunks)} chunks..."
        db.commit()

        vs = WorkspaceVectorStore(doc.workspace_id)
        model_name = get_active_embedding_model_name()
        if db_chunks:
            vectors = embed_texts([c.content for c in db_chunks])
            # Persist embeddings directly inside the database so they survive ephemeral disk restarts
            for row, vec in zip(db_chunks, vectors):
                row.embedding_blob = vec.astype("float32").tobytes()
                row.embedding_model_name = model_name
                db.add(row)
            db.commit()
            vs.save_document_vectors(
                document_id=doc.id,
                chunk_ids=[c.id for c in db_chunks],
                vectors=vectors,
                model_name=model_name,
            )
        else:
            vs.delete_document_vectors(doc.id)

        doc.chunk_count = len(db_chunks)
        doc.embedding_model = model_name
        doc.status = "ready"
        doc.progress = 100
        doc.indexed_at = dt.datetime.now(dt.timezone.utc)
        if parsed.failed_pages:
            doc.status_message = f"Indexed with {len(parsed.failed_pages)} page warning(s)."
        else:
            doc.status_message = f"Indexed {len(parsed.pages)} pages ({len(db_chunks)} chunks)."
        db.commit()
        db.refresh(doc)

        log_activity(
            db,
            doc.workspace_id,
            "document_indexed",
            f"Indexed '{doc.original_filename}' ({doc.page_count} pages, {doc.chunk_count} chunks)",
            {"document_id": doc.id, "file_type": doc.file_type},
        )
        return doc
    except Exception as exc:
        logger.exception("Document ingestion failed for id=%s", document_id)
        db.rollback()
        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc:
            doc.status = "error"
            doc.progress = 0
            doc.error_message = str(exc)
            doc.status_message = "Processing failed"
            db.commit()
            db.refresh(doc)
        return doc
