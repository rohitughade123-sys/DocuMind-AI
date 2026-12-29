import datetime as dt
import shutil
from pathlib import Path

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.db_models import Chunk, Document, Workspace
from app.services.session_service import cleanup_expired_sessions

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_docs"


def test_vector_persistence_survives_ephemeral_disk_wipe_and_cleans_up(client):
    # 1. Create active anonymous session
    s = client.post("/api/sessions")
    assert s.status_code == 200
    tok = s.json()["session_token"]
    ws_id = s.json()["workspace"]["id"]

    # 2. Upload & index PDF
    pdf_bytes = (SAMPLE_DIR / "hybrid_rag_architecture_paper.pdf").read_bytes()
    up = client.post(
        "/api/documents/upload",
        headers={"X-Session-Token": tok},
        data={"workspace_id": str(ws_id), "process_sync": "true"},
        files={"files": ("hybrid_rag_architecture_paper.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 200
    assert up.json()["results"][0]["document"]["status"] == "ready"

    # Confirm embeddings are persisted in database
    db = SessionLocal()
    try:
        chunks = db.query(Chunk).filter(Chunk.workspace_id == ws_id).all()
        assert len(chunks) >= 3
        assert all(c.embedding_blob is not None and len(c.embedding_blob) > 0 for c in chunks)
    finally:
        db.close()

    # 3. Search before simulated restart
    q = "Reciprocal Rank Fusion semantic BM25"
    r_before = client.post("/api/search", json={"workspace_id": ws_id, "query": q, "mode": "hybrid", "top_k": 3})
    assert r_before.status_code == 200
    assert len(r_before.json()["results"]) >= 1
    top_before = r_before.json()["results"][0]

    # 4. Simulate ephemeral container restart: wipe local index directory!
    settings = get_settings()
    ws_index_dir = settings.index_path / f"ws_{ws_id}"
    assert ws_index_dir.exists()
    shutil.rmtree(ws_index_dir)
    assert not ws_index_dir.exists()

    # 5. Search again with SAME active session -> must auto-restore from DB & match identically!
    r_after = client.post("/api/search", json={"workspace_id": ws_id, "query": q, "mode": "hybrid", "top_k": 3})
    assert r_after.status_code == 200
    body_after = r_after.json()
    assert body_after["reindexed_docs"] == 1
    assert len(body_after["results"]) >= 1
    top_after = body_after["results"][0]
    assert top_after["document_name"] == top_before["document_name"]
    assert top_after["page_number"] == top_before["page_number"]
    assert abs(top_after["score"] - top_before["score"]) < 1e-4
    assert ws_index_dir.exists()

    # 6. Expire session & run cleanup -> verifies DB rows, embeddings, files & vector cache all deleted
    db = SessionLocal()
    try:
        w = db.query(Workspace).filter(Workspace.id == ws_id).first()
        w.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)
        db.commit()
        removed = cleanup_expired_sessions(db)
        assert removed >= 1
        assert db.query(Workspace).filter(Workspace.id == ws_id).first() is None
        assert db.query(Document).filter(Document.workspace_id == ws_id).count() == 0
        assert db.query(Chunk).filter(Chunk.workspace_id == ws_id).count() == 0
    finally:
        db.close()

    assert not (settings.upload_path / f"ws_{ws_id}").exists()
    assert not ws_index_dir.exists()
