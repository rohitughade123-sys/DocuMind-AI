from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    analysis,
    analytics,
    chat,
    documents,
    evaluation,
    health,
    knowledge_graph,
    research,
    search,
    sessions,
    settings as settings_route,
    study,
    workspaces,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.services.session_service import cleanup_expired_sessions

logger = logging.getLogger(__name__)


async def _periodic_session_cleanup(interval_seconds: int):
    while True:
        await asyncio.sleep(max(30, interval_seconds))
        db = SessionLocal()
        try:
            removed = cleanup_expired_sessions(db)
            if removed:
                logger.info("Scheduled cleanup removed %s expired anonymous workspace(s).", removed)
        except Exception as exc:
            logger.warning("Periodic session cleanup error: %s", exc)
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_settings()
    init_db()
    # Run initial cleanup on startup
    db = SessionLocal()
    try:
        cleanup_expired_sessions(db)
    finally:
        db.close()

    cleanup_task = asyncio.create_task(_periodic_session_cleanup(cfg.SESSION_CLEANUP_INTERVAL_SECONDS))
    try:
        yield
    finally:
        cleanup_task.cancel()


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(
        title=cfg.APP_NAME,
        version=cfg.APP_VERSION,
        description="Advanced Document Intelligence, Research & Learning Platform (NLP, LLMs, Hybrid RAG).",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(sessions.router)
    app.include_router(workspaces.router)
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(search.router)
    app.include_router(study.router)
    app.include_router(research.router)
    app.include_router(analysis.router)
    app.include_router(knowledge_graph.router)
    app.include_router(analytics.router)
    app.include_router(evaluation.router)
    app.include_router(settings_route.router)

    @app.get("/")
    def root():
        return {"name": cfg.APP_NAME, "version": cfg.APP_VERSION, "docs": "/docs"}

    return app


app = create_app()
