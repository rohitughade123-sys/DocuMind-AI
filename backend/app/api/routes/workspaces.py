from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.db_models import Collection, Document, Workspace
from app.schemas.api_schemas import CollectionCreate, WorkspaceCreate
from app.services.session_service import resolve_session_workspace

router = APIRouter(prefix="/api", tags=["workspaces"])


@router.get("/workspaces")
def list_workspaces(
    x_session_token: Optional[str] = Header(default=None, alias="X-Session-Token"),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if settings.PUBLIC_SESSION_MODE or x_session_token:
        ws = resolve_session_workspace(db, x_session_token, touch=True)
        if not ws:
            if settings.PUBLIC_SESSION_MODE:
                raise HTTPException(status_code=401, detail="Valid anonymous session required.")
            workspaces = db.query(Workspace).filter(Workspace.is_anonymous.is_(False)).order_by(Workspace.id).all()
        else:
            workspaces = [ws]
    else:
        workspaces = db.query(Workspace).filter(Workspace.is_anonymous.is_(False)).order_by(Workspace.id).all()

    return [
        {
            "id": w.id,
            "name": w.name,
            "description": w.description,
            "is_anonymous": bool(w.is_anonymous),
            "created_at": w.created_at,
            "document_count": db.query(Document).filter(Document.workspace_id == w.id).count(),
        }
        for w in workspaces
    ]


@router.post("/workspaces")
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db)):
    ws = Workspace(name=payload.name.strip(), description=payload.description.strip())
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return {
        "id": ws.id,
        "name": ws.name,
        "description": ws.description,
        "created_at": ws.created_at,
        "document_count": 0,
    }


@router.get("/collections")
def list_collections(workspace_id: int, db: Session = Depends(get_db)):
    cols = db.query(Collection).filter(Collection.workspace_id == workspace_id).order_by(Collection.name).all()
    return [
        {
            "id": c.id,
            "workspace_id": c.workspace_id,
            "name": c.name,
            "description": c.description,
            "color": c.color,
            "created_at": c.created_at,
            "document_count": db.query(Document).filter(Document.collection_id == c.id).count(),
        }
        for c in cols
    ]


@router.post("/collections")
def create_collection(payload: CollectionCreate, db: Session = Depends(get_db)):
    ws = db.query(Workspace).filter(Workspace.id == payload.workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    col = Collection(
        workspace_id=payload.workspace_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        color=payload.color,
    )
    db.add(col)
    db.commit()
    db.refresh(col)
    return {
        "id": col.id,
        "workspace_id": col.workspace_id,
        "name": col.name,
        "description": col.description,
        "color": col.color,
        "created_at": col.created_at,
        "document_count": 0,
    }


@router.delete("/collections/{collection_id}")
def delete_collection(collection_id: int, db: Session = Depends(get_db)):
    col = db.query(Collection).filter(Collection.id == collection_id).first()
    if not col:
        raise HTTPException(status_code=404, detail="Collection not found.")
    db.delete(col)
    db.commit()
    return {"deleted": True}
