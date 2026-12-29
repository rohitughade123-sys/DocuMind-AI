from fastapi import APIRouter

from app.core.config import get_effective_config, update_runtime_config
from app.schemas.api_schemas import SettingsUpdateRequest
from app.services.embeddings import get_embedding_status, reset_embedding_cache
from app.services.llm_provider import get_llm_status
from app.services.parser import _tesseract_configured

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def read_settings():
    cfg = get_effective_config()
    emb = get_embedding_status()
    ocr_ok, ocr_msg = _tesseract_configured()
    return {
        **cfg,
        "llm_status": get_llm_status(),
        "active_embedding_model": emb["model_name"],
        "embedding": emb,
        "ocr_available": ocr_ok,
        "ocr_message": ocr_msg or "Tesseract OCR ready",
    }


@router.patch("")
def save_settings(payload: SettingsUpdateRequest):
    updates = payload.model_dump(exclude_none=True)
    cfg = update_runtime_config(updates)
    reset_embedding_cache()
    emb = get_embedding_status()
    return {
        **cfg,
        "llm_status": get_llm_status(),
        "active_embedding_model": emb["model_name"],
        "embedding": emb,
    }
