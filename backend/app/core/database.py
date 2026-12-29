from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import get_settings

settings = get_settings()

is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_recycle=300,
    future=True,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from sqlalchemy import inspect, text
    from app.models import db_models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # Safe additive migration for existing SQLite databases created before anonymous session columns
    try:
        insp = inspect(engine)
        if "workspaces" in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns("workspaces")}
            migrations = []
            if "session_token_hash" not in cols:
                migrations.append("ALTER TABLE workspaces ADD COLUMN session_token_hash VARCHAR(64)")
            if "is_anonymous" not in cols:
                migrations.append("ALTER TABLE workspaces ADD COLUMN is_anonymous BOOLEAN DEFAULT 0")
            if "ai_calls_used" not in cols:
                migrations.append("ALTER TABLE workspaces ADD COLUMN ai_calls_used INTEGER DEFAULT 0")
            if "last_active_at" not in cols:
                migrations.append("ALTER TABLE workspaces ADD COLUMN last_active_at DATETIME")
            if "expires_at" not in cols:
                migrations.append("ALTER TABLE workspaces ADD COLUMN expires_at DATETIME")
            if migrations:
                with engine.begin() as conn:
                    for stmt in migrations:
                        conn.execute(text(stmt))
        if "chunks" in insp.get_table_names():
            ccols = {c["name"] for c in insp.get_columns("chunks")}
            cmigrations = []
            if "embedding_blob" not in ccols:
                blob_type = "BYTEA" if not is_sqlite else "BLOB"
                cmigrations.append(f"ALTER TABLE chunks ADD COLUMN embedding_blob {blob_type}")
            if "embedding_model_name" not in ccols:
                cmigrations.append("ALTER TABLE chunks ADD COLUMN embedding_model_name VARCHAR(120)")
            if cmigrations:
                with engine.begin() as conn:
                    for stmt in cmigrations:
                        conn.execute(text(stmt))
    except Exception:
        pass

    # Seed default workspace only in local (non-public-session) mode if none exists
    db = SessionLocal()
    try:
        existing = db.query(db_models.Workspace).filter(db_models.Workspace.is_anonymous.is_(False)).first()
        if not existing and not settings.PUBLIC_SESSION_MODE:
            ws = db_models.Workspace(
                name="Default Workspace",
                description="Primary document intelligence, research, and learning workspace.",
                is_anonymous=False,
            )
            db.add(ws)
            db.commit()
    finally:
        db.close()
