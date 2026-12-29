from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.db_models import Document, EvaluationRun
from app.services.retriever import retrieve_chunks

DEFAULT_EVAL_PATH = Path(__file__).resolve().parents[2] / "evaluation_data" / "sample_eval_dataset.json"


def load_eval_dataset() -> List[Dict[str, Any]]:
    if DEFAULT_EVAL_PATH.exists():
        return json.loads(DEFAULT_EVAL_PATH.read_text(encoding="utf-8"))
    return []


def _keyword_match(text: str, expected_keywords: List[str]) -> bool:
    low = text.lower()
    if not expected_keywords:
        return False
    hits = sum(1 for k in expected_keywords if k.lower() in low)
    return hits >= max(1, len(expected_keywords) // 2)


def run_retrieval_evaluation(
    db: Session,
    workspace_id: int,
    top_k: int = 5,
    mode: str = "hybrid",
    dataset_name: str = "default",
) -> EvaluationRun:
    """Measure real retrieval metrics (Precision@K, Recall@K, MRR, latency, OCR quality) on indexed docs."""
    dataset = load_eval_dataset()
    ready_docs = db.query(Document).filter(Document.workspace_id == workspace_id, Document.status == "ready").all()
    if not ready_docs:
        raise ValueError("Upload and index at least one document before running evaluation.")

    # OCR quality summary from real indexed documents
    ocr_confs = [d.ocr_confidence for d in ready_docs if d.ocr_confidence is not None]
    avg_ocr = round(sum(ocr_confs) / len(ocr_confs), 2) if ocr_confs else None

    if not dataset:
        raise ValueError("Evaluation dataset file not found.")

    precisions, recalls, rrs, latencies, context_relevances = [], [], [], [], []
    details: List[Dict[str, Any]] = []

    for item in dataset:
        q = item["question"]
        expected_kw = item.get("expected_keywords", [])
        expected_doc = item.get("expected_doc_hint", "").lower()

        res = retrieve_chunks(db=db, workspace_id=workspace_id, query=q, top_k=top_k, mode=mode)
        hits = res["results"]
        latencies.append(res["latency_ms"])

        relevant_flags = []
        first_rank = 0
        for rank, h in enumerate(hits, start=1):
            doc_ok = (not expected_doc) or (expected_doc in h["document_name"].lower())
            kw_ok = _keyword_match(h["content"], expected_kw)
            is_rel = bool(doc_ok and kw_ok)
            relevant_flags.append(is_rel)
            if is_rel and first_rank == 0:
                first_rank = rank

        rel_count = sum(relevant_flags)
        p_at_k = rel_count / top_k if top_k else 0.0
        r_at_k = 1.0 if rel_count > 0 else 0.0
        rr = (1.0 / first_rank) if first_rank > 0 else 0.0
        ctx_rel = (sum(h["score"] for h in hits) / len(hits)) if hits else 0.0

        precisions.append(p_at_k)
        recalls.append(r_at_k)
        rrs.append(rr)
        context_relevances.append(ctx_rel)

        details.append(
            {
                "question": q,
                "mode": mode,
                "precision_at_k": round(p_at_k, 3),
                "recall_at_k": round(r_at_k, 3),
                "reciprocal_rank": round(rr, 3),
                "latency_ms": res["latency_ms"],
                "top_hit": (
                    f"{hits[0]['document_name']} (p. {hits[0]['page_number']})" if hits else "None"
                ),
                "hit_count": len(hits),
                "relevant_hits": rel_count,
            }
        )

    metrics = {
        "precision_at_k": round(sum(precisions) / len(precisions), 3) if precisions else 0.0,
        "recall_at_k": round(sum(recalls) / len(recalls), 3) if recalls else 0.0,
        "mrr": round(sum(rrs) / len(rrs), 3) if rrs else 0.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        "avg_context_relevance": round(sum(context_relevances) / len(context_relevances), 3) if context_relevances else 0.0,
        "ocr_avg_confidence": avg_ocr,
        "questions_evaluated": len(dataset),
        "documents_indexed": len(ready_docs),
    }

    run = EvaluationRun(
        workspace_id=workspace_id,
        dataset_name=dataset_name,
        top_k=top_k,
        mode=mode,
        metrics=metrics,
        details=details,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
