from __future__ import annotations

import logging
import os
import threading
import time
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

import httpx
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from app.core.config import get_effective_config, get_settings

logger = logging.getLogger(__name__)

# Fallback vectorizer ONLY when local sentence-transformers is unavailable.
# Never presented as genuine transformer semantic embeddings.
_HASH_DIM = 384
_HASH_MODEL_NAME = "fallback-hashing-lexical-384"
_hasher = HashingVectorizer(
    n_features=_HASH_DIM,
    alternate_sign=True,
    ngram_range=(1, 2),
    norm="l2",
)

_lock = threading.Lock()
_st_model = None
_st_load_attempted = False
_st_model_name = ""
_st_error = ""

# Lightweight bounded query embedding cache (LRU, 256 entries)
_query_cache: "OrderedDict[Tuple[str, str], np.ndarray]" = OrderedDict()
_QUERY_CACHE_MAX = 256

# Real API usage counter for embedding diagnostics
_gemini_embed_calls = 0
_gemini_embed_texts = 0
_gemini_embed_retries = 0


class EmbeddingAPIError(RuntimeError):
    """Raised when the configured remote embedding API fails or hits quota limits."""


def _active_provider() -> str:
    return (os.environ.get("EMBEDDING_PROVIDER") or get_settings().EMBEDDING_PROVIDER or "local").lower().strip()


def _try_load_sentence_transformer():
    global _st_model, _st_load_attempted, _st_model_name, _st_error
    cfg = get_effective_config()
    if not cfg.get("use_sentence_transformers", True):
        _st_error = "Transformer embeddings disabled in settings."
        return None
    if _st_load_attempted:
        return _st_model
    with _lock:
        if _st_load_attempted:
            return _st_model
        _st_load_attempted = True
        try:
            from sentence_transformers import SentenceTransformer

            model_name = get_settings().EMBEDDING_MODEL
            logger.info("Loading SentenceTransformer model on CPU: %s", model_name)
            _st_model = SentenceTransformer(model_name, device="cpu")
            _st_model_name = model_name
            _st_error = ""
            return _st_model
        except Exception as exc:
            _st_error = f"Could not load sentence-transformers ({exc}). Using lexical fallback."
            logger.warning(_st_error)
            _st_model = None
            return None


def reset_embedding_cache() -> None:
    """Clear cached query embeddings (e.g. after model/config change)."""
    with _lock:
        _query_cache.clear()


def get_embedding_usage_stats() -> Dict[str, int]:
    return {
        "gemini_embed_api_calls": _gemini_embed_calls,
        "gemini_embed_texts_count": _gemini_embed_texts,
        "gemini_embed_retries": _gemini_embed_retries,
    }


def reset_embedding_usage_stats() -> None:
    global _gemini_embed_calls, _gemini_embed_texts, _gemini_embed_retries
    _gemini_embed_calls = 0
    _gemini_embed_texts = 0
    _gemini_embed_retries = 0


def get_embedding_status() -> Dict[str, object]:
    """Return honest status of the active embedding backend (local MiniLM vs Gemini API)."""
    provider = _active_provider()
    s = get_settings()

    if provider == "gemini":
        api_key = (os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY or "").strip()
        model_name = s.GEMINI_EMBEDDING_MODEL or "gemini-embedding-001"
        dim = int(s.GEMINI_EMBEDDING_DIM or 768)
        if api_key:
            return {
                "provider": "gemini",
                "model_name": f"gemini/{model_name}-{dim}",
                "version": "1.0",
                "dimension": dim,
                "is_semantic": True,
                "fallback_active": False,
                "reason": "",
                "device": "api",
            }
        return {
            "provider": "gemini",
            "model_name": _HASH_MODEL_NAME,
            "version": "1.0",
            "dimension": _HASH_DIM,
            "is_semantic": False,
            "fallback_active": True,
            "reason": "GEMINI_API_KEY is missing for Gemini embeddings.",
            "device": "cpu",
        }

    # Default: local sentence-transformers (all-MiniLM-L6-v2)
    model = _try_load_sentence_transformer()
    if model is not None:
        dim_fn = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
        return {
            "provider": "local",
            "model_name": f"sentence-transformers/{_st_model_name}",
            "version": "1.0",
            "dimension": int(dim_fn()),
            "is_semantic": True,
            "fallback_active": False,
            "reason": "",
            "device": "cpu",
        }
    return {
        "provider": "local",
        "model_name": _HASH_MODEL_NAME,
        "version": "1.0",
        "dimension": _HASH_DIM,
        "is_semantic": False,
        "fallback_active": True,
        "reason": _st_error or "SentenceTransformer model is not installed or unavailable.",
        "device": "cpu",
    }


def get_active_embedding_model_name() -> str:
    return str(get_embedding_status()["model_name"])


def is_semantic_model_available() -> bool:
    return bool(get_embedding_status()["is_semantic"])


def _l2_normalize(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr, dtype=np.float32)
    if arr.ndim == 1:
        n = float(np.linalg.norm(arr))
        return arr / n if n > 0 else arr
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms


def _embed_gemini_batch(texts: List[str], batch_size: int = 50, max_retries: int = 3) -> np.ndarray:
    """Embed texts using Gemini `batchEmbedContents` with retry/backoff and explicit quota errors."""
    global _gemini_embed_calls, _gemini_embed_texts, _gemini_embed_retries
    s = get_settings()
    api_key = (os.environ.get("GEMINI_API_KEY") or s.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise EmbeddingAPIError("GEMINI_API_KEY is missing. Cannot generate Gemini embeddings.")

    model = s.GEMINI_EMBEDDING_MODEL or "gemini-embedding-001"
    dim = int(s.GEMINI_EMBEDDING_DIM or 768)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    all_vectors: List[np.ndarray] = []
    with httpx.Client(timeout=45.0) as client:
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            payload = {
                "requests": [
                    {
                        "model": f"models/{model}",
                        "content": {"parts": [{"text": (t or " ")[:7500]}]},
                        "outputDimensionality": dim,
                    }
                    for t in batch
                ]
            }
            attempt = 0
            while True:
                attempt += 1
                try:
                    resp = client.post(url, headers=headers, json=payload)
                    _gemini_embed_calls += 1
                except Exception as exc:
                    if attempt <= max_retries:
                        _gemini_embed_retries += 1
                        time.sleep(0.8 * (2 ** (attempt - 1)))
                        continue
                    raise EmbeddingAPIError(f"Gemini embedding network error: {exc}") from exc

                if resp.status_code == 429 or resp.status_code >= 500:
                    if attempt <= max_retries:
                        _gemini_embed_retries += 1
                        time.sleep(1.0 * (2 ** (attempt - 1)))
                        continue
                    if resp.status_code == 429:
                        raise EmbeddingAPIError("Gemini embedding free-tier rate limit/quota exceeded. Please retry shortly.")
                    raise EmbeddingAPIError(f"Gemini embedding server error ({resp.status_code}): {resp.text[:200]}")

                if resp.status_code >= 400:
                    raise EmbeddingAPIError(f"Gemini embedding error ({resp.status_code}): {resp.text[:240]}")

                data = resp.json()
                embs = data.get("embeddings") or []
                if len(embs) != len(batch):
                    raise EmbeddingAPIError("Gemini embedding response count mismatch.")
                for item in embs:
                    vals = item.get("values") or []
                    all_vectors.append(np.asarray(vals, dtype=np.float32))
                _gemini_embed_texts += len(batch)
                break

    if not all_vectors:
        return np.zeros((0, dim), dtype=np.float32)
    return _l2_normalize(np.vstack(all_vectors))


def embed_texts(texts: List[str], batch_size: int = 32) -> np.ndarray:
    """Embed a list of texts into L2-normalized float32 vectors of shape (n, dim)."""
    if not texts:
        dim = int(get_embedding_status()["dimension"])
        return np.zeros((0, dim), dtype=np.float32)

    provider = _active_provider()
    if provider == "gemini":
        return _embed_gemini_batch(texts, batch_size=max(1, min(batch_size, 50)))

    model = _try_load_sentence_transformer()
    if model is not None:
        vecs = model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return _l2_normalize(vecs)

    mat = _hasher.transform(texts)
    return _l2_normalize(mat.toarray())


def embed_query(query: str) -> np.ndarray:
    """Embed a single search query with bounded LRU caching."""
    q = (query or "").strip()
    model_name = get_active_embedding_model_name()
    cache_key = (model_name, q.lower())

    with _lock:
        if cache_key in _query_cache:
            _query_cache.move_to_end(cache_key)
            return _query_cache[cache_key]

    vecs = embed_texts([q])
    dim = int(get_embedding_status()["dimension"])
    vec = vecs[0] if len(vecs) > 0 else np.zeros((dim,), dtype=np.float32)

    with _lock:
        _query_cache[cache_key] = vec
        if len(_query_cache) > _QUERY_CACHE_MAX:
            _query_cache.popitem(last=False)
    return vec


def rerank_pairs(query: str, passages: List[str]) -> Optional[List[float]]:
    """Optional cross-encoder reranking when enabled and installed (local mode only)."""
    cfg = get_effective_config()
    if _active_provider() != "local" or not cfg.get("use_cross_encoder", False) or not passages:
        return None
    try:
        from sentence_transformers import CrossEncoder

        ce_name = get_settings().CROSS_ENCODER_MODEL
        ce = CrossEncoder(ce_name, device="cpu")
        scores = ce.predict([(query, p) for p in passages])
        return [float(s) for s in scores]
    except Exception as exc:
        logger.debug("Cross-encoder reranking skipped: %s", exc)
        return None
