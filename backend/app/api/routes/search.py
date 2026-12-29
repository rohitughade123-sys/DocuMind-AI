from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import SavedSearch
from app.schemas.api_schemas import SearchRequest
from app.services.embeddings import EmbeddingAPIError
from app.services.ingestion import log_activity
from app.services.retriever import retrieve_chunks

router = APIRouter(prefix="/api/search", tags=["search"])


@router.post("")
def search_documents(payload: SearchRequest, db: Session = Depends(get_db)):
    try:
        res = retrieve_chunks(
            db=db,
            workspace_id=payload.workspace_id,
            query=payload.query,
            top_k=payload.top_k,
            mode=payload.mode,
            document_ids=payload.document_ids,
            collection_id=payload.collection_id,
            file_types=payload.file_types,
            page_number=payload.page_number,
            category=payload.category,
            date_from=payload.date_from,
            date_to=payload.date_to,
        )
    except EmbeddingAPIError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    if payload.save_search:
        db.add(
            SavedSearch(
                workspace_id=payload.workspace_id,
                query=payload.query,
                mode=payload.mode,
                filters={
                    "document_ids": payload.document_ids,
                    "collection_id": payload.collection_id,
                    "file_types": payload.file_types,
                    "page_number": payload.page_number,
                    "category": payload.category,
                },
                result_count=len(res["results"]),
            )
        )
        db.commit()
    log_activity(db, payload.workspace_id, "search", f"Searched ({payload.mode}): {payload.query[:80]}")
    return res


@router.get("/saved")
def list_saved_searches(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(SavedSearch).filter(SavedSearch.workspace_id == workspace_id).order_by(SavedSearch.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "query": r.query,
            "mode": r.mode,
            "filters": r.filters or {},
            "result_count": r.result_count,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.delete("/saved/{search_id}")
def delete_saved_search(search_id: int, db: Session = Depends(get_db)):
    row = db.query(SavedSearch).filter(SavedSearch.id == search_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Saved search not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True}
