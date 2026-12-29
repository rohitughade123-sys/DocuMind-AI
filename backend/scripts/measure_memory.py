import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

TMP = BACKEND_DIR / "tests" / "_mem_bench_tmp"
if TMP.exists():
    shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True, exist_ok=True)
db_posix = (TMP / "m.db").as_posix()
os.environ["DATABASE_URL"] = f"sqlite:///{db_posix}"
os.environ["UPLOAD_DIR"] = str(TMP / "uploads")
os.environ["INDEX_DIR"] = str(TMP / "indexes")


def mem_mb() -> float:
    out = subprocess.check_output(
        ["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {os.getpid()}).WorkingSet64 / 1MB"]
    ).decode().strip()
    return round(float(out), 1)


def main():
    use_st = os.environ.get("USE_SENTENCE_TRANSFORMERS", "true").lower() == "true"
    print(f"MODE: USE_SENTENCE_TRANSFORMERS={use_st}")
    print("1. START_MB:", mem_mb())
    from app.core.database import SessionLocal, engine, init_db
    from app.models.db_models import Workspace
    from app.services.ingestion import create_document_record, process_document
    from app.services.retriever import retrieve_chunks

    init_db()
    print("2. FASTAPI_IMPORTED_MB:", mem_mb())

    db = SessionLocal()
    try:
        ws = db.query(Workspace).first()
        upload_dir = BACKEND_DIR / "data" / "uploads" / "ws_1"
        pdfs = list(upload_dir.glob("*.pdf")) if upload_dir.exists() else []
        target = pdfs[0] if pdfs else (BACKEND_DIR / "sample_docs" / "hybrid_rag_architecture_paper.pdf")
        doc, _ = create_document_record(db, ws.id, target.name, target.read_bytes())
        print("3. BEFORE_INDEX_MB:", mem_mb(), "file=", target.name)
        doc = process_document(db, doc.id)
        print("4. AFTER_UPLOAD_PARSE_CHUNK_EMBED_INDEX_MB:", mem_mb(), "pages=", doc.page_count, "chunks=", doc.chunk_count)
        res = retrieve_chunks(db, ws.id, "What is the difference between perceptrons and sigmoid neurons?", top_k=5, mode="hybrid")
        print("5. AFTER_HYBRID_SEARCH_MB:", mem_mb(), "hits=", len(res["results"]), "model=", res["embedding_model"])
    finally:
        db.close()
        engine.dispose()
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
