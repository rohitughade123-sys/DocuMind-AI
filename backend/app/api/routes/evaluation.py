from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.db_models import EvaluationRun
from app.schemas.api_schemas import EvaluationRunRequest
from app.services.evaluation import load_eval_dataset, run_retrieval_evaluation

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/dataset")
def get_dataset():
    return load_eval_dataset()


@router.get("/runs")
def list_runs(workspace_id: int, db: Session = Depends(get_db)):
    rows = db.query(EvaluationRun).filter(EvaluationRun.workspace_id == workspace_id).order_by(EvaluationRun.created_at.desc()).limit(20).all()
    return [
        {
            "id": r.id,
            "dataset_name": r.dataset_name,
            "top_k": r.top_k,
            "mode": r.mode,
            "metrics": r.metrics or {},
            "details": r.details or [],
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/run")
def run_eval(payload: EvaluationRunRequest, db: Session = Depends(get_db)):
    try:
        run = run_retrieval_evaluation(
            db=db,
            workspace_id=payload.workspace_id,
            top_k=payload.top_k,
            mode=payload.mode,
            dataset_name=payload.dataset_name,
        )
        return {
            "id": run.id,
            "dataset_name": run.dataset_name,
            "top_k": run.top_k,
            "mode": run.mode,
            "metrics": run.metrics,
            "details": run.details,
            "created_at": run.created_at,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
