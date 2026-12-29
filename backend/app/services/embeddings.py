from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer

from app.core.config import get_effective_config, get_settings

logger = logging.getLogger(__name__)

# Fallback vectorizer ONLY when sentence-transformers is unavailable.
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


def get_embedding_status() -> Dict[str, object]:
    """Return honest status of the active embedding backend."""
    model = _try_load_sentence_transformer()
    if model is not None:
        return {
            "model_name": f"sentence-transformers/{_st_model_name}",
            "version": "1.0",
            "dimension": int(model.get_sentence_embedding_dimension()),
            "is_semantic": True,
            "fallback_active": False,
            "reason": "",
            "device": "cpu",
        }
    return {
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


def embed_texts(texts: List[str], batch_size: int = 32) -> np.ndarray:
    """Embed a list of texts into L2-normalized float32 vectors of shape (n, dim)."""
    if not texts:
        dim = int(get_embedding_status()["dimension"])
        return np.zeros((0, dim), dtype=np.float32)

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
    vec = vecs[0] if len(vecs) > 0 else np.zeros((_HASH_DIM,), dtype=np.float32)

    with _lock:
        _query_cache[cache_key] = vec
        if len(_query_cache) > _QUERY_CACHE_MAX:
            _query_cache.popitem(last=False)
    return vec


def rerank_pairs(query: str, passages: List[str]) -> Optional[List[float]]:
    """Optional cross-encoder reranking when enabled and installed."""
    cfg = get_effective_config()
    if not cfg.get("use_cross_encoder", False) or not passages:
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
