from fastapi import APIRouter

from app.core.config import get_settings
from app.services.embeddings import get_embedding_status
from app.services.llm_provider import get_llm_status
from app.services.parser import _tesseract_configured
from app.services.storage_service import get_storage_backend_info

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health_check():
    settings = get_settings()
    llm = get_llm_status()
    emb = get_embedding_status()
    ocr_ok, ocr_msg = _tesseract_configured()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "public_session_mode": settings.PUBLIC_SESSION_MODE,
        "session_timeout_minutes": settings.SESSION_TIMEOUT_MINUTES,
        "llm": llm,
        "embedding_model": emb["model_name"],
        "embedding": emb,
        "storage": get_storage_backend_info(),
        "ocr_available": ocr_ok,
        "ocr_message": ocr_msg or "Tesseract OCR ready",
    }
