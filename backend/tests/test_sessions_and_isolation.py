import datetime as dt
from pathlib import Path

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.db_models import Workspace
from app.services.session_service import cleanup_expired_sessions

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_docs"


def test_anonymous_session_isolation_and_lifecycle(client):
    # Create two independent visitor sessions
    s1 = client.post("/api/sessions")
    s2 = client.post("/api/sessions")
    assert s1.status_code == 200 and s2.status_code == 200

    tok1 = s1.json()["session_token"]
    tok2 = s2.json()["session_token"]
    ws1 = s1.json()["workspace"]["id"]
    ws2 = s2.json()["workspace"]["id"]
    assert tok1 != tok2
    assert ws1 != ws2

    # Invalid token rejected
    bad = client.get("/api/sessions/me", headers={"X-Session-Token": "invalid-short-token"})
    assert bad.status_code == 401

    # Visitor 1 uploads a document
    txt_bytes = (SAMPLE_DIR / "research_notes_summary.txt").read_bytes()
    up1 = client.post(
        "/api/documents/upload",
        headers={"X-Session-Token": tok1},
        data={"workspace_id": str(ws1), "process_sync": "true"},
        files={"files": ("research_notes_summary.txt", txt_bytes, "text/plain")},
    )
    assert up1.status_code == 200
    assert up1.json()["results"][0]["document"]["status"] == "ready"

    # Visitor 2 CANNOT upload into Visitor 1's workspace
    cross = client.post(
        "/api/documents/upload",
        headers={"X-Session-Token": tok2},
        data={"workspace_id": str(ws1), "process_sync": "true"},
        files={"files": ("research_notes_summary.txt", txt_bytes, "text/plain")},
    )
    assert cross.status_code == 403

    # Visitor 2 search returns empty (cannot see Visitor 1's data)
    sr2 = client.post(
        "/api/search",
        json={"workspace_id": ws2, "query": "workspace isolation BM25", "mode": "hybrid"},
    )
    assert sr2.status_code == 200
    assert sr2.json()["results"] == []

    # Heartbeat works & extends session
    hb = client.post("/api/sessions/heartbeat", headers={"X-Session-Token": tok1})
    assert hb.status_code == 200
    assert hb.json()["ok"] is True

    # Immediate close deletes workspace + files + vectors (idempotent)
    settings = get_settings()
    cl1 = client.post("/api/sessions/close?immediate=true", headers={"X-Session-Token": tok1})
    assert cl1.status_code == 200
    assert cl1.json()["closed"] is True
    assert not (settings.upload_path / f"ws_{ws1}").exists()
    assert not (settings.index_path / f"ws_{ws1}").exists()

    # Second close is safely idempotent
    cl2 = client.post("/api/sessions/close?immediate=true", headers={"X-Session-Token": tok1})
    assert cl2.status_code == 200
    assert cl2.json()["already_gone"] is True

    # Verify session expiration cleanup removes expired anonymous workspace
    db = SessionLocal()
    try:
        w = db.query(Workspace).filter(Workspace.id == ws2).first()
        w.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
        db.commit()
        removed = cleanup_expired_sessions(db)
        assert removed >= 1
        assert db.query(Workspace).filter(Workspace.id == ws2).first() is None
    finally:
        db.close()
