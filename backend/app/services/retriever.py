from __future__ import annotations

import math
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from app.models.db_models import Chunk, Document
from app.services.embeddings import (
    embed_query,
    embed_texts,
    get_embedding_status,
    rerank_pairs,
)
from app.services.vector_store import WorkspaceVectorStore

_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")

# Compact English stopword set so conversational queries ("what is the...", "how are...")
# don't inflate BM25 scores on generic filler words.
_STOPWORDS: Set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from",
    "has", "have", "how", "in", "into", "is", "it", "its", "of", "on", "or", "that",
    "the", "their", "them", "then", "there", "these", "this", "those", "to", "was",
    "were", "what", "when", "where", "which", "who", "why", "will", "with", "would",
    "can", "could", "should", "about", "between", "explain", "describe", "define",
    "tell", "give", "used", "using", "use", "does", "did",
}


def _tokenize(text: str, remove_stopwords: bool = True) -> List[str]:
    tokens = _TOKEN_RE.findall((text or "").lower())
    if remove_stopwords:
        filtered = [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]
        return filtered if filtered else [t for t in tokens if len(t) > 1]
    return tokens


def _query_wants_references(query: str) -> bool:
    low = query.lower()
    return any(k in low for k in ("reference", "bibliography", "citation", "table of contents", "appendix", "paper cited"))


def _bm25_calibrated_score(raw_score: float, k: float = 2.5) -> float:
    """Smooth saturation mapping raw BM25 score into (0, 1) without max-normalizing weak matches to 1.0."""
    if raw_score <= 0:
        return 0.0
    return float(raw_score / (raw_score + k))


def _token_jaccard(a_tokens: Set[str], b_tokens: Set[str]) -> float:
    if not a_tokens or not b_tokens:
        return 0.0
    inter = len(a_tokens & b_tokens)
    union = len(a_tokens | b_tokens)
    return inter / union if union else 0.0


def _relevance_label(score: float, mode: str, is_true_semantic: bool) -> str:
    if mode == "semantic" and is_true_semantic:
        if score >= 0.55:
            return "High"
        if score >= 0.35:
            return "Good"
        return "Moderate"
    if mode == "keyword":
        if score >= 0.60:
            return "High"
        if score >= 0.35:
            return "Good"
        return "Moderate"
    # Hybrid RRF (normalized relative to max possible fusion score or calibrated signal)
    if score >= 0.65:
        return "High"
    if score >= 0.40:
        return "Good"
    return "Moderate"


def _highlight_snippet(text: str, query: str, max_len: int = 340) -> str:
    terms = _tokenize(query, remove_stopwords=True)
    clean = " ".join((text or "").split())
    if len(clean) <= max_len:
        return clean
    lower = clean.lower()
    best_pos = -1
    best_hits = -1
    # Find the window with the highest query-term density
    for t in terms:
        start_search = 0
        while True:
            idx = lower.find(t, start_search)
            if idx == -1:
                break
            w_start = max(0, idx - 80)
            w_end = min(len(clean), w_start + max_len)
            window_low = lower[w_start:w_end]
            hits = sum(1 for qt in terms if qt in window_low)
            if hits > best_hits:
                best_hits = hits
                best_pos = w_start
            start_search = idx + len(t)
    if best_pos == -1:
        # Snap to sentence boundary if possible
        cut = clean.rfind(". ", 0, max_len)
        end = cut + 1 if cut > max_len // 2 else max_len
        return clean[:end].strip() + ("..." if end < len(clean) else "")
    # Snap start to word boundary
    if best_pos > 0:
        sp = clean.find(" ", best_pos)
        if sp != -1 and sp < best_pos + 30:
            best_pos = sp + 1
    end = min(len(clean), best_pos + max_len)
    if end < len(clean):
        sp = clean.rfind(" ", best_pos, end)
        if sp > best_pos + max_len // 2:
            end = sp
    return ("..." if best_pos > 0 else "") + clean[best_pos:end].strip() + ("..." if end < len(clean) else "")


def _ensure_vectors_current(
    db: Session,
    vs: WorkspaceVectorStore,
    allowed_docs: List[Document],
    active_model_name: str,
) -> int:
    """Ensure local vector cache matches active model.

    Restart-safe recovery order:
      1. Restore vectors directly from persistent DB `Chunk.embedding_blob` (zero re-embedding).
      2. If DB blobs are missing or built with a different model, re-embed from `Chunk.content`
         and persist back to both DB and local cache.
    """
    reindexed = 0
    for doc in allowed_docs:
        if not vs.needs_reindex(doc.id, active_model_name):
            continue
        chunks = (
            db.query(Chunk)
            .filter(Chunk.workspace_id == doc.workspace_id, Chunk.document_id == doc.id)
            .order_by(Chunk.chunk_index)
            .all()
        )
        if not chunks:
            continue

        # Fast path: restore directly from persistent DB blobs after ephemeral disk restart
        all_have_matching_blob = all(
            c.embedding_blob is not None and c.embedding_model_name == active_model_name
            for c in chunks
        )
        if all_have_matching_blob:
            restored = np.vstack([np.frombuffer(c.embedding_blob, dtype=np.float32) for c in chunks])
            vs.save_document_vectors(
                document_id=doc.id,
                chunk_ids=[c.id for c in chunks],
                vectors=restored,
                model_name=active_model_name,
            )
            reindexed += 1
            continue

        # Slow path: re-embed and persist to both DB and local cache
        vectors = embed_texts([c.content for c in chunks])
        for c, vec in zip(chunks, vectors):
            c.embedding_blob = vec.astype(np.float32).tobytes()
            c.embedding_model_name = active_model_name
            db.add(c)
        vs.save_document_vectors(
            document_id=doc.id,
            chunk_ids=[c.id for c in chunks],
            vectors=vectors,
            model_name=active_model_name,
        )
        doc.embedding_model = active_model_name
        db.add(doc)
        reindexed += 1
    if reindexed:
        db.commit()
    return reindexed


def retrieve_chunks(
    db: Session,
    workspace_id: int,
    query: str,
    top_k: int = 8,
    mode: str = "hybrid",  # semantic | keyword | hybrid
    document_ids: Optional[List[int]] = None,
    collection_id: Optional[int] = None,
    file_types: Optional[List[str]] = None,
    page_number: Optional[int] = None,
    category: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    semantic_weight: float = 0.65,
    keyword_weight: float = 0.35,
    min_semantic_score: Optional[float] = None,
    auto_reindex: bool = True,
) -> Dict[str, Any]:
    """Retrieve workspace-isolated chunks with genuine semantic embeddings, BM25, and calibrated RRF."""
    t0 = time.perf_counter()
    emb_status = get_embedding_status()
    active_model = str(emb_status["model_name"])
    is_true_semantic = bool(emb_status["is_semantic"])
    vs = WorkspaceVectorStore(workspace_id)

    # Strict workspace isolation
    doc_q = db.query(Document).filter(Document.workspace_id == workspace_id, Document.status == "ready")
    if document_ids:
        doc_q = doc_q.filter(Document.id.in_(document_ids))
    if collection_id is not None:
        doc_q = doc_q.filter(Document.collection_id == collection_id)
    if file_types:
        fts = [f.lower().lstrip(".") for f in file_types]
        doc_q = doc_q.filter(Document.file_type.in_(fts))
    if category:
        doc_q = doc_q.filter(Document.category == category)
    if date_from:
        doc_q = doc_q.filter(Document.created_at >= date_from)
    if date_to:
        doc_q = doc_q.filter(Document.created_at <= date_to)

    allowed_docs = doc_q.all()
    if not allowed_docs:
        return {
            "results": [],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "mode": mode,
            "candidates_evaluated": 0,
            "vector_backend": vs.get_backend_name(),
            "embedding_model": active_model,
            "is_true_semantic": is_true_semantic,
            "fallback_active": bool(emb_status["fallback_active"]),
            "fallback_reason": str(emb_status["reason"]),
            "reindexed_docs": 0,
        }

    reindexed_docs = 0
    if mode in ("semantic", "hybrid") and auto_reindex:
        reindexed_docs = _ensure_vectors_current(db, vs, allowed_docs, active_model)

    doc_map: Dict[int, Document] = {d.id: d for d in allowed_docs}
    allowed_doc_ids = list(doc_map.keys())

    chunk_q = db.query(Chunk).filter(
        Chunk.workspace_id == workspace_id,
        Chunk.document_id.in_(allowed_doc_ids),
    )
    if page_number is not None:
        chunk_q = chunk_q.filter(Chunk.page_number == page_number)
    all_chunks = chunk_q.all()
    if not all_chunks:
        return {
            "results": [],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "mode": mode,
            "candidates_evaluated": 0,
            "vector_backend": vs.get_backend_name(),
            "embedding_model": active_model,
            "is_true_semantic": is_true_semantic,
            "fallback_active": bool(emb_status["fallback_active"]),
            "fallback_reason": str(emb_status["reason"]),
            "reindexed_docs": reindexed_docs,
        }

    chunk_map: Dict[int, Chunk] = {c.id: c for c in all_chunks}
    pool_k = min(max(top_k * 4, 24), len(all_chunks))
    wants_refs = _query_wants_references(query)

    # Calibrated relevance thresholds per embedding model family
    # (gemini-embedding-001 has a higher baseline cosine floor than MiniLM on unrelated text)
    if min_semantic_score is not None:
        sem_threshold = min_semantic_score
    elif not is_true_semantic:
        sem_threshold = 0.08
    elif active_model.startswith("gemini/"):
        sem_threshold = 0.56
    else:
        sem_threshold = 0.22
    kw_raw_threshold = 0.25

    semantic_scores: Dict[int, float] = {}
    keyword_scores: Dict[int, float] = {}
    keyword_raw_scores: Dict[int, float] = {}

    if mode in ("semantic", "hybrid"):
        qv = embed_query(query)
        sem_hits, _mismatched = vs.search(
            qv,
            document_ids=allowed_doc_ids,
            top_k=pool_k,
            expected_model_name=active_model,
        )
        for cid, sc in sem_hits:
            if cid in chunk_map and sc >= sem_threshold:
                semantic_scores[cid] = float(sc)

    if mode in ("keyword", "hybrid"):
        tokenized_corpus = [_tokenize(c.content, remove_stopwords=True) for c in all_chunks]
        query_tokens = _tokenize(query, remove_stopwords=True)
        if query_tokens:
            bm25 = BM25Okapi(tokenized_corpus)
            raw_scores = bm25.get_scores(query_tokens)
            for c, s in zip(all_chunks, raw_scores):
                fs = float(s)
                if fs >= kw_raw_threshold:
                    keyword_raw_scores[c.id] = fs
                    keyword_scores[c.id] = _bm25_calibrated_score(fs)

    # Apply mild penalty to reference/TOC chunks for conceptual queries
    def _type_factor(cid: int) -> float:
        if wants_refs:
            return 1.0
        ct = (chunk_map[cid].content_type or "text").lower()
        if ct == "reference":
            return 0.45
        if ct == "toc":
            return 0.50
        return 1.0

    # Score fusion
    rrf_scores: Dict[int, float] = {}
    fused: List[Tuple[int, float]] = []

    if mode == "semantic":
        scored = [(cid, sc * _type_factor(cid)) for cid, sc in semantic_scores.items()]
        fused = sorted(scored, key=lambda x: x[1], reverse=True)
    elif mode == "keyword":
        scored = [(cid, sc * _type_factor(cid)) for cid, sc in keyword_scores.items()]
        fused = sorted(scored, key=lambda x: x[1], reverse=True)
    else:
        rrf_k = 60.0
        sem_ranked = sorted(semantic_scores.items(), key=lambda x: x[1] * _type_factor(x[0]), reverse=True)
        kw_ranked = sorted(keyword_scores.items(), key=lambda x: x[1] * _type_factor(x[0]), reverse=True)
        sem_ranks = {cid: r for r, (cid, _) in enumerate(sem_ranked, start=1)}
        kw_ranks = {cid: r for r, (cid, _) in enumerate(kw_ranked, start=1)}
        all_cids = set(sem_ranks.keys()) | set(kw_ranks.keys())

        w_sem = semantic_weight if is_true_semantic else 0.25
        w_kw = keyword_weight if is_true_semantic else 0.75
        max_possible = (w_sem + w_kw) / (rrf_k + 1.0)

        for cid in all_cids:
            rrf = 0.0
            if cid in sem_ranks:
                rrf += w_sem / (rrf_k + sem_ranks[cid])
            if cid in kw_ranks:
                rrf += w_kw / (rrf_k + kw_ranks[cid])
            rrf *= _type_factor(cid)
            rrf_scores[cid] = rrf

        # Combine RRF rank signal with actual cosine/BM25 quality floor so weak single hits rank accurately
        scored_items: List[Tuple[int, float]] = []
        for cid, rrf in rrf_scores.items():
            norm_rrf = rrf / max_possible if max_possible > 0 else 0.0
            # Drop ultra-weak noise if only weak lexical OR weak semantic match
            sem_s = semantic_scores.get(cid, 0.0)
            kw_s = keyword_scores.get(cid, 0.0)
            if is_true_semantic and sem_s < sem_threshold and kw_s < 0.30:
                continue
            scored_items.append((cid, float(norm_rrf)))
        fused = sorted(scored_items, key=lambda x: x[1], reverse=True)

    # Optional cross-encoder reranking (only when explicitly enabled & installed)
    reranked_used = False
    if mode == "hybrid" and fused:
        passages = [chunk_map[cid].content for cid, _ in fused[: min(len(fused), 15)]]
        ce_scores = rerank_pairs(query, passages)
        if ce_scores is not None:
            reranked_used = True
            fused = sorted(
                [(fused[i][0], float(1.0 / (1.0 + math.exp(-ce_scores[i])))) for i in range(len(ce_scores))],
                key=lambda x: x[1],
                reverse=True,
            )

    # Deduplicate overlapping / near-identical chunks on the same page
    selected: List[Tuple[int, float]] = []
    selected_token_sets: List[Tuple[int, int, Set[str]]] = []  # (doc_id, page, tokens)
    for cid, score in fused:
        ch = chunk_map[cid]
        toks = set(_tokenize(ch.content, remove_stopwords=True))
        is_dup = False
        for d_id, pg, existing_toks in selected_token_sets:
            if d_id == ch.document_id and abs(pg - ch.page_number) <= 1:
                if _token_jaccard(toks, existing_toks) > 0.72:
                    is_dup = True
                    break
        if is_dup:
            continue
        selected.append((cid, score))
        selected_token_sets.append((ch.document_id, ch.page_number, toks))
        if len(selected) >= top_k:
            break

    results: List[Dict[str, Any]] = []
    for cid, score in selected:
        ch = chunk_map[cid]
        doc = doc_map[ch.document_id]
        sem_val = semantic_scores.get(cid, 0.0)
        kw_val = keyword_scores.get(cid, 0.0)
        results.append(
            {
                "chunk_id": ch.id,
                "document_id": doc.id,
                "document_name": doc.original_filename,
                "document_title": doc.title or doc.original_filename,
                "file_type": doc.file_type,
                "category": doc.category,
                "page_number": ch.page_number,
                "chunk_index": ch.chunk_index,
                "section_heading": ch.section_heading,
                "content_type": ch.content_type,
                "content": ch.content,
                "snippet": _highlight_snippet(ch.content, query),
                "score": round(float(score), 4),
                "relevance_label": _relevance_label(score, mode, is_true_semantic),
                "semantic_score": round(float(sem_val), 4) if (mode in ("semantic", "hybrid") and is_true_semantic) else None,
                "keyword_score": round(float(kw_val), 4) if mode in ("keyword", "hybrid") else None,
                "bm25_raw_score": round(float(keyword_raw_scores.get(cid, 0.0)), 4) if mode in ("keyword", "hybrid") else None,
                "rrf_score": round(float(rrf_scores.get(cid, 0.0)), 5) if mode == "hybrid" else None,
                "prompt_injection_flagged": bool(ch.prompt_injection_flagged),
            }
        )

    return {
        "results": results,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "mode": mode,
        "candidates_evaluated": len(all_chunks),
        "vector_backend": vs.get_backend_name(),
        "embedding_model": active_model,
        "is_true_semantic": is_true_semantic,
        "fallback_active": bool(emb_status["fallback_active"]),
        "fallback_reason": str(emb_status["reason"]),
        "reranked": reranked_used,
        "reindexed_docs": reindexed_docs,
    }
