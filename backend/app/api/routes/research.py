from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import ResearchReport
from app.schemas.api_schemas import MultiPaperRequest, ResearchPaperRequest
from app.services.ingestion import log_activity
from app.services.llm_provider import LLMAPIError, LLMConfigurationError
from app.services.research import analyze_research_paper, compare_papers, generate_literature_review

router = APIRouter(prefix="/api/research", tags=["research"])


def _serialize(r: ResearchReport) -> dict:
    return {
        "id": r.id,
        "workspace_id": r.workspace_id,
        "report_type": r.report_type,
        "title": r.title,
        "document_ids": r.document_ids or [],
        "content": r.content or {},
        "created_at": r.created_at,
    }


@router.get("/reports")
def list_reports(workspace_id: int, report_type: str | None = None, db: Session = Depends(get_db)):
    q = db.query(ResearchReport).filter(ResearchReport.workspace_id == workspace_id)
    if report_type:
        q = q.filter(ResearchReport.report_type == report_type)
    return [_serialize(r) for r in q.order_by(ResearchReport.created_at.desc()).all()]


@router.post("/analyze-paper")
def analyze_paper(payload: ResearchPaperRequest, db: Session = Depends(get_db)):
    try:
        r = analyze_research_paper(db, payload.workspace_id, payload.document_id)
        log_activity(db, payload.workspace_id, "paper_analyzed", r.title)
        return _serialize(r)
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/compare-papers")
def compare_papers_endpoint(payload: MultiPaperRequest, db: Session = Depends(get_db)):
    try:
        r = compare_papers(db, payload.workspace_id, payload.document_ids, payload.title)
        log_activity(db, payload.workspace_id, "papers_compared", r.title)
        return _serialize(r)
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/literature-review")
def literature_review_endpoint(payload: MultiPaperRequest, db: Session = Depends(get_db)):
    try:
        r = generate_literature_review(db, payload.workspace_id, payload.document_ids, payload.title)
        log_activity(db, payload.workspace_id, "literature_review", r.title)
        return _serialize(r)
    except (LLMConfigurationError, LLMAPIError) as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/reports/{report_id}/export")
def export_report(report_id: int, fmt: str = "csv", db: Session = Depends(get_db)):
    r = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")
    content = r.content or {}
    columns = content.get("columns", ["Dimension", "Value"])
    rows = content.get("rows", [])

    if fmt.lower() == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Research Matrix"
        ws.append(columns)
        for row in rows:
            vals = row.get("values", {})
            ws.append([row.get("dimension", "")] + [vals.get(c, "") for c in columns[1:]])
        bio = io.BytesIO()
        wb.save(bio)
        bio.seek(0)
        return StreamingResponse(
            bio,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="research_matrix_{r.id}.xlsx"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(columns)
    for row in rows:
        vals = row.get("values", {})
        writer.writerow([row.get("dimension", "")] + [vals.get(c, "") for c in columns[1:]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="research_matrix_{r.id}.csv"'},
    )


@router.delete("/reports/{report_id}")
def delete_report(report_id: int, db: Session = Depends(get_db)):
    r = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")
    db.delete(r)
    db.commit()
    return {"deleted": True}
