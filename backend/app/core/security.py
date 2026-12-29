from __future__ import annotations

import hashlib
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, status

from app.core.config import get_settings

# Characters unsafe for filenames across Windows/POSIX
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._\-\s]+")

# Patterns indicative of prompt injection inside untrusted documents
_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|system)\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an)\s+", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
    re.compile(r"reveal\s+(your|the)\s+(api\s*key|system\s*prompt|secrets?)", re.IGNORECASE),
]


def sanitize_filename(filename: str) -> str:
    """Sanitize uploaded filename to prevent path traversal and invalid OS characters."""
    if not filename:
        return "document.txt"
    # Strip any directory components
    base = Path(filename).name.replace("\\", "/").split("/")[-1]
    base = _UNSAFE_FILENAME_RE.sub("_", base).strip(" ._")
    if not base:
        base = "document"
    # Ensure length is bounded
    if len(base) > 160:
        stem = Path(base).stem[:140]
        suffix = Path(base).suffix[:16]
        base = f"{stem}{suffix}"
    return base


def validate_file_upload(filename: str, size_bytes: int) -> Tuple[str, str]:
    """Validate file extension and size. Returns (sanitized_name, extension)."""
    settings = get_settings()
    clean_name = sanitize_filename(filename)
    ext = Path(clean_name).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(settings.ALLOWED_EXTENSIONS)}",
        )
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if size_bytes <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if size_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )
    return clean_name, ext


def safe_resolve_path(base_dir: Path, target_path: Path) -> Path:
    """Ensure target_path resolves inside base_dir (prevents path traversal)."""
    base_resolved = base_dir.resolve()
    target_resolved = target_path.resolve()
    try:
        target_resolved.relative_to(base_resolved)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: invalid file path.",
        )
    return target_resolved


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_prompt_injection(text: str) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in _PROMPT_INJECTION_PATTERNS)


def neutralize_untrusted_text(text: str) -> str:
    """Neutralize delimiter-breaking tags in document chunks before placing in LLM prompt."""
    if not text:
        return ""
    cleaned = re.sub(r"<\s*/?\s*(system|assistant|user|instructions?|context)\s*>", "[tag]", text, flags=re.IGNORECASE)
    return cleaned


class SlidingWindowRateLimiter:
    """Simple in-memory sliding-window rate limiter per client key."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit_per_minute: int | None = None) -> None:
        limit = limit_per_minute or get_settings().LLM_RATE_LIMIT_PER_MINUTE
        now = time.monotonic()
        window = 60.0
        q = self._hits[key]
        while q and (now - q[0]) > window:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded ({limit} requests/minute). Please wait briefly.",
            )
        q.append(now)


rate_limiter = SlidingWindowRateLimiter()
