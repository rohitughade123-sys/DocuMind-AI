from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.core.config import get_settings

logger = logging.getLogger(__name__)

VECTOR_SCHEMA_VERSION = 2

# Optional FAISS support
try:
    import faiss  # type: ignore

    _FAISS_AVAILABLE = True
except Exception:
    _FAISS_AVAILABLE = False


class WorkspaceVectorStore:
    """Incremental per-document vector storage isolated by workspace_id.

    Stores L2-normalized embeddings per document under `indexes/ws_{ws_id}/doc_{doc_id}.npz`
    alongside model & version metadata in `doc_{doc_id}.json`.
    """

    def __init__(self, workspace_id: int) -> None:
        self.workspace_id = workspace_id
        self.dir: Path = get_settings().index_path / f"ws_{workspace_id}"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _doc_vec_path(self, document_id: int) -> Path:
        return self.dir / f"doc_{document_id}.npz"

    def _doc_meta_path(self, document_id: int) -> Path:
        return self.dir / f"doc_{document_id}.json"

    def get_document_meta(self, document_id: int) -> Optional[Dict]:
        mp = self._doc_meta_path(document_id)
        if not mp.exists():
            return None
        try:
            return json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            return None

    def needs_reindex(self, document_id: int, active_model_name: str) -> bool:
        """Return True if the document's vectors are missing or built with a different model."""
        if not self._doc_vec_path(document_id).exists():
            return True
        meta = self.get_document_meta(document_id)
        if not meta:
            return True
        return meta.get("model_name") != active_model_name

    def save_document_vectors(
        self,
        document_id: int,
        chunk_ids: List[int],
        vectors: np.ndarray,
        model_name: str,
    ) -> None:
        arr = np.asarray(vectors, dtype=np.float32)
        if arr.ndim == 2 and arr.shape[0] > 0:
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            arr = arr / norms
        np.savez_compressed(
            self._doc_vec_path(document_id),
            vectors=arr,
            chunk_ids=np.asarray(chunk_ids, dtype=np.int64),
        )
        self._doc_meta_path(document_id).write_text(
            json.dumps(
                {
                    "document_id": document_id,
                    "model_name": model_name,
                    "dimension": int(arr.shape[1]) if arr.ndim == 2 else 0,
                    "count": len(chunk_ids),
                    "schema_version": VECTOR_SCHEMA_VERSION,
                }
            ),
            encoding="utf-8",
        )

    def delete_document_vectors(self, document_id: int) -> None:
        for p in (self._doc_vec_path(document_id), self._doc_meta_path(document_id)):
            if p.exists():
                try:
                    p.unlink()
                except Exception as exc:
                    logger.warning("Failed to remove vector file %s: %s", p, exc)

    def search(
        self,
        query_vector: np.ndarray,
        document_ids: Optional[List[int]] = None,
        top_k: int = 10,
        expected_model_name: Optional[str] = None,
    ) -> Tuple[List[Tuple[int, float]], List[int]]:
        """Return (hits, mismatched_doc_ids) where hits is [(chunk_id, cosine_score), ...]."""
        all_vecs: List[np.ndarray] = []
        all_ids: List[np.ndarray] = []
        mismatched_docs: List[int] = []

        if document_ids is not None:
            candidate_ids = document_ids
        else:
            candidate_ids = []
            for fp in sorted(self.dir.glob("doc_*.npz")):
                try:
                    did = int(fp.stem.replace("doc_", ""))
                    candidate_ids.append(did)
                except ValueError:
                    continue

        for did in candidate_ids:
            fp = self._doc_vec_path(did)
            if not fp.exists():
                mismatched_docs.append(did)
                continue
            if expected_model_name:
                meta = self.get_document_meta(did)
                if not meta or meta.get("model_name") != expected_model_name:
                    mismatched_docs.append(did)
                    continue
            try:
                data = np.load(fp)
                vecs = data["vectors"]
                cids = data["chunk_ids"]
                if vecs.size == 0 or len(cids) == 0:
                    continue
                if vecs.shape[1] != query_vector.shape[0]:
                    mismatched_docs.append(did)
                    continue
                all_vecs.append(vecs)
                all_ids.append(cids)
            except Exception as exc:
                logger.warning("Skipping unreadable vector file %s: %s", fp, exc)
                mismatched_docs.append(did)

        if not all_vecs:
            return [], mismatched_docs

        matrix = np.vstack(all_vecs).astype(np.float32)
        chunk_ids = np.concatenate(all_ids)
        qv = query_vector.astype(np.float32).reshape(1, -1)
        q_norm = float(np.linalg.norm(qv))
        if q_norm > 0:
            qv = qv / q_norm

        if _FAISS_AVAILABLE and matrix.shape[0] >= 50:
            index = faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            k = min(top_k, matrix.shape[0])
            scores, idxs = index.search(qv, k)
            hits = [(int(chunk_ids[i]), float(np.clip(s, -1.0, 1.0))) for s, i in zip(scores[0], idxs[0]) if i >= 0]
            return hits, mismatched_docs

        scores = np.clip((matrix @ qv.T).ravel(), -1.0, 1.0)
        k = min(top_k, len(scores))
        if k <= 0:
            return [], mismatched_docs
        top_idx = np.argpartition(scores, -k)[-k:]
        top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]
        hits = [(int(chunk_ids[i]), float(scores[i])) for i in top_idx]
        return hits, mismatched_docs

    def get_backend_name(self) -> str:
        return "faiss-flat-ip" if _FAISS_AVAILABLE else "numpy-cosine-incremental"
