from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import DocumentComparison, ExtractionRecord
from app.schemas.api_schemas import CompareDocumentsRequest, ExtractionRequest
from app.services.analysis import compare_documents, extract_entities_local, extract_structured_llm
from app.services.llm_provider import LLMAPIError, LLMConfigurationError

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


@router.get("/comparisons")
def list_comparisons(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(DocumentComparison).filter(DocumentComparison.workspace_id == workspace_id).order_by(DocumentComparison.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "document_ids": r.document_ids or [],
            "dimensions": r.dimensions or [],
            "content": r.content or {},
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/compare")
def run_comparison(payload: CompareDocumentsRequest, db: Session = Depends(get_db)):
    try:
        r = compare_documents(db, payload.workspace_id, payload.document_ids, payload.dimensions, payload.title)
        return {
            "id": r.id,
            "title": r.title,
            "document_ids": r.document_ids,
            "dimensions": r.dimensions,
            "content": r.content,
            "created_at": r.created_at,
        }
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/comparisons/{comparison_id}")
def delete_comparison(comparison_id: int, db: Session = Depends(get_db)):
    r = db.query(DocumentComparison).filter(DocumentComparison.id == comparison_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Comparison not found.")
    db.delete(r)
    db.commit()
    return {"deleted": True}


@router.get("/extractions")
def list_extractions(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(ExtractionRecord).filter(ExtractionRecord.workspace_id == workspace_id).order_by(ExtractionRecord.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "document_id": r.document_id,
            "extraction_type": r.extraction_type,
            "instructions": r.instructions,
            "result": r.result or {},
            "valid_json": r.valid_json,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/extract")
def run_extraction(payload: ExtractionRequest, use_llm: bool = False, db: Session = Depends(get_db)):
    try:
        if not use_llm and payload.extraction_type == "entities":
            r = extract_entities_local(db, payload.workspace_id, payload.document_id)
        else:
            r = extract_structured_llm(
                db, payload.workspace_id, payload.document_id, payload.extraction_type, payload.instructions
            )
        # Validate JSON serialization before returning
        json.dumps(r.result)
        return {
            "id": r.id,
            "document_id": r.document_id,
            "extraction_type": r.extraction_type,
            "result": r.result,
            "valid_json": True,
            "created_at": r.created_at,
        }
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/extractions/{extraction_id}/export")
def export_extraction(extraction_id: int, fmt: str = "json", db: Session = Depends(get_db)):
    r = db.query(ExtractionRecord).filter(ExtractionRecord.id == extraction_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Extraction record not found.")
    data = r.result or {}

    if fmt.lower() == "json":
        text = json.dumps(data, indent=2)
        return StreamingResponse(
            iter([text]),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="extraction_{r.id}.json"'},
        )

    rows = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict):
                        rows.append([k, str(item.get("value", item)), str(item.get("page", ""))])
                    else:
                        rows.append([k, str(item), ""])
            elif k not in ("document_name", "method", "tables"):
                rows.append([k, str(v), ""])

    if fmt.lower() == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Extracted Data"
        ws.append(["Category", "Value", "Page"])
        for row in rows:
            ws.append(row)
        bio = io.BytesIO()
        wb.save(bio)
        bio.seek(0)
        return StreamingResponse(
            bio,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="extraction_{r.id}.xlsx"'},
        )

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Category", "Value", "Page"])
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="extraction_{r.id}.csv"'},
    )
