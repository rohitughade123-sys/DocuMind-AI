from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Add backend directory to sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Isolate test DB and storage inside temp folder
os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'tests' / '_test_documind.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(BACKEND_DIR / "tests" / "_test_uploads")
os.environ["INDEX_DIR"] = str(BACKEND_DIR / "tests" / "_test_indexes")
os.environ["LLM_PROVIDER"] = "gemini"
os.environ["GEMINI_API_KEY"] = ""

from app.core.database import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_DIR = BACKEND_DIR / "sample_docs"


@pytest.fixture(scope="session", autouse=True)
def setup_test_env():
    Base.metadata.drop_all(bind=engine)
    init_db()
    yield
    engine.dispose()
    # Clean up test artifacts
    import shutil
    for p in (
        BACKEND_DIR / "tests" / "_test_documind.db",
        BACKEND_DIR / "tests" / "_test_uploads",
        BACKEND_DIR / "tests" / "_test_indexes",
    ):
        if p.is_file():
            try:
                p.unlink()
            except Exception:
                pass
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
