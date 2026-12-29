from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def is_supabase_storage_configured() -> bool:
    s = get_settings()
    return bool(s.SUPABASE_URL.strip() and s.SUPABASE_SERVICE_KEY.strip() and s.SUPABASE_STORAGE_BUCKET.strip())


def upload_bytes_to_object_storage(object_key: str, data: bytes, content_type: str = "application/octet-stream") -> bool:
    """Upload raw file bytes to Supabase Storage if configured. Returns True on success."""
    if not is_supabase_storage_configured():
        return False
    s = get_settings()
    url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/{s.SUPABASE_STORAGE_BUCKET}/{object_key.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {s.SUPABASE_SERVICE_KEY}",
        "apikey": s.SUPABASE_SERVICE_KEY,
        "Content-Type": content_type,
        "x-upsert": "true",
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(url, headers=headers, content=data)
        if resp.status_code in (200, 201):
            return True
        logger.warning("Supabase Storage upload failed (%s): %s", resp.status_code, resp.text[:200])
        return False
    except Exception as exc:
        logger.warning("Supabase Storage upload error: %s", exc)
        return False


def download_bytes_from_object_storage(object_key: str) -> Optional[bytes]:
    """Download file bytes from Supabase Storage if configured."""
    if not is_supabase_storage_configured():
        return None
    s = get_settings()
    url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{s.SUPABASE_STORAGE_BUCKET}/{object_key.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {s.SUPABASE_SERVICE_KEY}",
        "apikey": s.SUPABASE_SERVICE_KEY,
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url, headers=headers)
        if resp.status_code == 200:
            return resp.content
        return None
    except Exception as exc:
        logger.warning("Supabase Storage download error: %s", exc)
        return None


def delete_object_from_storage(object_key: str) -> bool:
    if not is_supabase_storage_configured():
        return False
    s = get_settings()
    url = f"{s.SUPABASE_URL.rstrip('/')}/storage/v1/object/{s.SUPABASE_STORAGE_BUCKET}/{object_key.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {s.SUPABASE_SERVICE_KEY}",
        "apikey": s.SUPABASE_SERVICE_KEY,
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.delete(url, headers=headers)
        return resp.status_code in (200, 204, 404)
    except Exception as exc:
        logger.warning("Supabase Storage delete error: %s", exc)
        return False


def delete_workspace_objects(workspace_id: int, filenames: list[str]) -> int:
    """Delete all uploaded files belonging to a workspace from Supabase Storage."""
    if not is_supabase_storage_configured():
        return 0
    deleted = 0
    for fn in filenames:
        if delete_object_from_storage(f"ws_{workspace_id}/{fn}"):
            deleted += 1
    return deleted


def get_storage_backend_info() -> dict:
    if is_supabase_storage_configured():
        return {"backend": "supabase-storage", "persistent": True, "bucket": get_settings().SUPABASE_STORAGE_BUCKET}
    return {"backend": "local-filesystem", "persistent": False, "note": "Configure SUPABASE_URL & SUPABASE_SERVICE_KEY for ephemeral hosts."}
