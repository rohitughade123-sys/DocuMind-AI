from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.knowledge_graph import get_knowledge_graph, rebuild_knowledge_graph

router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge_graph"])


@router.get("")
def read_graph(workspace_id: int, document_id: Optional[int] = None, db: Session = Depends(get_db)):
    return get_knowledge_graph(db, workspace_id, document_id=document_id)


@router.post("/rebuild")
def rebuild_graph(workspace_id: int, document_id: Optional[int] = None, db: Session = Depends(get_db)):
    doc_ids = [document_id] if document_id else None
    return rebuild_knowledge_graph(db, workspace_id, document_ids=doc_ids)
